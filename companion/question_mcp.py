"""Portable MCP choice tool: returns the human's selected answers to its real tool call.

This complements native desktop forms; it does not impersonate their owner callback.
The model must supply its original provider/session ID; unknown or protected chats
are rejected. No replacement coding process or thread is created.
"""
import argparse
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent))

from companion.catalog import Catalog
from companion.paths import state_directory
from companion.scope import interaction_blocked
from companion.question_bridge import QuestionBridge
from companion.liveness import alive
from companion.presence import at_desk

SCHEMA={'type':'object','properties':{
    'provider':{'type':'string','enum':['claude','codex']},
    'sessionId':{'type':'string','description':'Your existing original conversation UUID. Do not invent or create a new session.'},
    'questions':{'type':'array','minItems':1,'maxItems':4,'items':{'type':'object','properties':{
        'question':{'type':'string'},'multiSelect':{'type':'boolean'},
        'options':{'type':'array','minItems':1,'maxItems':20,'items':{'type':'object','properties':{'label':{'type':'string'},'description':{'type':'string'}},'required':['label']}}},'required':['question','options']}}
},'required':['provider','sessionId','questions'],'additionalProperties':False}


def ask(directory,args,timeout=540,released=lambda:False):
    config=json.loads((Path(directory)/'config.json').read_text())
    provider,sid=args.get('provider'),args.get('sessionId')
    if provider not in ('claude','codex') or not isinstance(sid,str):raise ValueError('Existing provider/session identity required')
    catalog=Catalog(Path(directory)/'catalog.sqlite3',config['computer']['id'])
    row=catalog.session(provider,sid)
    if not row:raise ValueError('Conversation not indexed. Start the companion and open the original chat first.')
    workspace=Path(row['cwd']).resolve()
    if interaction_blocked(row['cwd'],config.get('protectedWorkspaces',[]),config.get('protectedSessions',[]),provider,sid):
        raise ValueError('This workspace is protected from remote interaction')
    bridge=QuestionBridge(directory);key=provider+':'+sid
    request=bridge.create(key,{'questions':args.get('questions')},timeout=timeout)
    try:
        response=bridge.wait(request,released)
        if response:return {'requestId':request['id'],'answers':response['hookSpecificOutput']['updatedInput']['answers']}
        return {'status':'expired','message':'No human answer received. Ask in the desktop app; do not invent a choice.'}
    except BaseException:
        bridge.finish(request,'cancelled');raise


def serve(directory):
    for line in sys.stdin:
        try:
            if len(line)>65536:raise ValueError('Request too large')
            message=json.loads(line);identifier=message.get('id');method=message.get('method')
            if identifier is None:continue
            if method=='initialize':result={'protocolVersion':'2024-11-05','capabilities':{'tools':{}},'serverInfo':{'name':'zcoder-human-questions','version':'1.0'}}
            elif method=='ping':result={}
            elif method=='tools/list':result={'tools':[{'name':'ask_mobile_question','description':'Ask the human single or multiple choice questions in their paired Z Coder app. Wait for the actual tool result; never select an answer yourself.','inputSchema':SCHEMA}]}
            elif method=='tools/call' and message.get('params',{}).get('name')=='ask_mobile_question':
                try:
                    if not alive(directory):raise ValueError('Companion not running')
                    if at_desk(directory):raise ValueError('The user is at the desktop')
                    result={'content':[{'type':'text','text':json.dumps(ask(directory,message['params'].get('arguments',{}),released=lambda:not alive(directory) or at_desk(directory,waiting=True)))}]}
                except (ValueError,OSError,KeyError):result={'isError':True,'content':[{'type':'text','text':'Not asked on the phone: the user is at the desktop, or the chat or companion is unavailable. Ask in this chat instead.'}]}
            else:
                print(json.dumps({'jsonrpc':'2.0','id':identifier,'error':{'code':-32601,'message':'Method unavailable'}}),flush=True);continue
            print(json.dumps({'jsonrpc':'2.0','id':identifier,'result':result}),flush=True)
        except (ValueError,TypeError,KeyError):
            print(json.dumps({'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Invalid request'}}),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--directory',type=Path,default=state_directory());args=parser.parse_args();serve(args.directory)
