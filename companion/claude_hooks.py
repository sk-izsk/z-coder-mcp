"""Scoped Claude hook adapters. Only an explicit human choice grants one permission."""
import json
import os
from pathlib import Path
import sys
import time

if __package__ in (None,''):sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from companion.catalog import Catalog
from companion.paths import state_directory
from companion.scope import interaction_blocked
from companion.liveness import alive
from companion.presence import at_desk
from companion.risk import describe
from companion.question_bridge import QuestionBridge,save


def allowed(payload,directory):
    root=Path(directory);config=json.loads((root/'config.json').read_text());sid=payload.get('session_id');cwd=payload.get('cwd')
    if not isinstance(sid,str) or not isinstance(cwd,str):return False
    path=Path(cwd).resolve()
    if interaction_blocked(cwd,config.get('protectedWorkspaces',[]),config.get('protectedSessions',[]),'claude',sid):return False
    enrolled=any(s['provider']=='claude' and s['id']==sid and s['workspace']==cwd for s in config.get('sessions',[]))
    if enrolled:return True
    if not config.get('discoveryEnabled'):return False
    # A chat started from a phone can ask before it has been indexed.
    if str(path) in config.get('approvedProjects',[]):return True
    row=Catalog(root/'catalog.sqlite3',config['computer']['id']).session('claude',sid)
    return bool(row and Path(row['cwd']).resolve()==path)


def permission(payload,directory,timeout=540,released=lambda:False):
    if payload.get('hook_event_name')!='PermissionRequest' or not allowed(payload,directory):return {}
    tool=payload.get('tool_name');original=payload.get('tool_input')
    if not isinstance(tool,str) or not isinstance(original,dict):return {}
    preview=json.dumps(original,ensure_ascii=False,indent=2)
    if len(preview)>3000:return {} # Never ask the user to approve a truncated tool input.
    question=f'Allow this {tool} request once?\n\n{preview}'
    input={'questions':[{'question':question,'options':[{'label':'Allow once'},{'label':'Deny'}]}],
           'originalToolName':tool,'originalToolInput':original,'approval':{**describe(tool,original,payload['cwd']),'input':preview}}
    bridge=QuestionBridge(directory);request=bridge.create(payload['session_id'],input,payload.get('tool_use_id'),timeout=timeout,kind='approval')
    try:
        response=bridge.wait(request,released)
        if not response:return {}
        selection=response['hookSpecificOutput']['updatedInput']['answers'][question]
        decision={'behavior':'allow'} if selection=='Allow once' else {'behavior':'deny','message':'The user denied this request in Z Coder.'+(' They said: '+response['reason'] if response['reason'] else '')}
        # No input rewrite and no persistent permission-rule update.
        return {'hookSpecificOutput':{'hookEventName':'PermissionRequest','decision':decision}}
    except BaseException:bridge.finish(request,'cancelled');raise


def activity(payload,directory):
    if not allowed(payload,directory):return {}
    event=payload.get('hook_event_name')
    if event not in ('UserPromptSubmit','PreToolUse','PostToolUse','Stop','StopFailure','SessionEnd'):return {}
    root=Path(directory)/'activity';root.mkdir(exist_ok=True,mode=0o700)
    import uuid
    sid=str(uuid.UUID(payload['session_id']))
    save(root/(sid+'.json'),{'state':'idle' if event in ('Stop','StopFailure','SessionEnd') else 'working','updatedAt':time.time()})
    return {}

def question(payload, directory, released=lambda:False):
    if payload.get("hook_event_name") != "PreToolUse" or payload.get("tool_name") != "AskUserQuestion":
        return {}
    # Local diagnostics contain routing metadata only, never prompts or secrets.
    Path(directory, "hook-seen.json").write_text(json.dumps({
        key: payload.get(key) for key in ("session_id", "cwd", "hook_event_name", "tool_name")}))
    config = json.loads((Path(directory) / "config.json").read_text())
    selected = next((s for s in config["sessions"] if s["provider"] == "claude"
                     and s["id"] == payload.get("session_id") and s["workspace"] == payload.get("cwd")), None)
    if not selected:
        if not allowed(payload,directory):return {}
        selected={"id":payload["session_id"]}
    bridge = QuestionBridge(directory)
    request = bridge.create(selected["id"], payload["tool_input"], payload.get("tool_use_id"))
    response = bridge.wait(request,released)
    # Without an answer the desktop asks instead; never invent one.
    return {"hookSpecificOutput": response["hookSpecificOutput"]} if response else {}


if __name__=='__main__':
    try:
        payload=json.loads(sys.stdin.buffer.read(65537));directory=state_directory()
        event=payload.get('hook_event_name')
        waits=event=='PermissionRequest' or '--question' in sys.argv
        # With no companion, or someone at the desk, the desktop asks straight away.
        if waits and (not alive(directory) or at_desk(directory)):result={}
        elif event=='PermissionRequest':result=permission(payload,directory,released=lambda:not alive(directory) or at_desk(directory,waiting=True))
        elif '--question' in sys.argv:result=question(payload,directory,released=lambda:not alive(directory) or at_desk(directory,waiting=True))
        else:result=activity(payload,directory)
    except Exception:result={}
    print(json.dumps(result))
