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
from prototype.question_bridge import QuestionBridge,save


def allowed(payload,directory):
    root=Path(directory);config=json.loads((root/'config.json').read_text());sid=payload.get('session_id');cwd=payload.get('cwd')
    if not isinstance(sid,str) or not isinstance(cwd,str):return False
    path=Path(cwd).resolve()
    if interaction_blocked(cwd,config.get('protectedWorkspaces',[]),config.get('protectedSessions',[]),'claude',sid):return False
    enrolled=any(s['provider']=='claude' and s['id']==sid and s['workspace']==cwd for s in config.get('sessions',[]))
    if enrolled:return True
    if not config.get('discoveryEnabled'):return False
    row=Catalog(root/'catalog.sqlite3',config['computer']['id']).session('claude',sid)
    return bool(row and Path(row['cwd']).resolve()==path)


def permission(payload,directory,timeout=540):
    if payload.get('hook_event_name')!='PermissionRequest' or not allowed(payload,directory):return {}
    tool=payload.get('tool_name');original=payload.get('tool_input')
    if not isinstance(tool,str) or not isinstance(original,dict):return {}
    preview=json.dumps(original,ensure_ascii=False,indent=2)
    if len(preview)>3000:return {} # Never ask the user to approve a truncated tool input.
    question=f'Allow this {tool} request once?\n\n{preview}'
    input={'questions':[{'question':question,'options':[{'label':'Allow once'},{'label':'Deny'}]}],
           'originalToolName':tool,'originalToolInput':original}
    bridge=QuestionBridge(directory);request=bridge.create(payload['session_id'],input,payload.get('tool_use_id'),timeout=timeout,kind='approval')
    try:
        while time.time()<request['expiresAt']:
            response=bridge.response(request)
            if response:
                selection=response['hookSpecificOutput']['updatedInput']['answers'][question]
                bridge.finish(request,'answer_submitted')
                decision={'behavior':'allow'} if selection=='Allow once' else {'behavior':'deny','message':'The user denied this request in Z Coder.'}
                # No input rewrite and no persistent permission-rule update.
                return {'hookSpecificOutput':{'hookEventName':'PermissionRequest','decision':decision}}
            time.sleep(.25)
        bridge.finish(request,'expired');return {}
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

if __name__=='__main__':
    try:
        payload=json.loads(sys.stdin.buffer.read(65537));directory=state_directory()
        result=permission(payload,directory) if payload.get('hook_event_name')=='PermissionRequest' else activity(payload,directory)
    except Exception:result={}
    print(json.dumps(result))
