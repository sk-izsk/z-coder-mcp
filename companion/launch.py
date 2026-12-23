"""Start and stop chats for a phone, only in folders approved on this Mac."""
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading
import time

from companion.health import claude_binary
from companion.risk import describe
from companion.scope import interaction_blocked

EFFORTS=['low','medium','high','xhigh','max']
# Aliases always mean the newest model of that name.
CLAUDE=[{'id':name.lower(),'name':name,'efforts':EFFORTS} for name in ('Opus','Sonnet','Haiku','Fable')]
# A login agent has a minimal environment; the user's own shell profile finds their tools.
SHELL=['/bin/zsh','-lc','exec "$0" "$@"'] if Path('/bin/zsh').exists() else []


class LaunchError(ValueError):pass
class OpenElsewhere(LaunchError):pass


def approved(config):
    """Folders the user approved that still exist and are not protected."""
    return [p for p in config.get('approvedProjects',[]) if Path(p).is_dir() and not interaction_blocked(p,config.get('protectedWorkspaces',[]))]


def approve(directory,folder,remove=False):
    file=Path(directory)/'config.json';config=json.loads(file.read_text());path=Path(folder).expanduser().resolve()
    projects=[p for p in config.get('approvedProjects',[]) if p!=str(path)]
    if not remove:
        if not path.is_dir():raise LaunchError('That folder does not exist.')
        if path==Path.home().resolve() or path in Path.home().resolve().parents:raise LaunchError('Choose one project folder, not your whole home folder.')
        if interaction_blocked(str(path),config.get('protectedWorkspaces',[])):raise LaunchError('That project is protected.')
        projects.append(str(path))
    config['approvedProjects']=projects
    from companion.question_bridge import save
    save(file,config);return projects


def background(project,text,model,effort,*options):
    """Hand Claude one message in the background; returns the short ID it prints."""
    binary=claude_binary()
    if not binary:raise LaunchError('Claude Code is not installed on this computer.')
    # "--" keeps a message that starts with a dash from being read as an option. Manual mode asks before every change.
    result=subprocess.run([*SHELL,binary,'--bg',*options,'--permission-mode','manual',*(['--model',model] if model else []),*(['--effort',effort] if effort else []),'--',text],
        cwd=project,capture_output=True,text=True,timeout=40,stdin=subprocess.DEVNULL)
    if result.returncode:
        reason=(result.stderr or result.stdout).strip()
        raise LaunchError('Open this project in Claude Code on the Mac once and trust it, then try again.' if 'trust' in reason.lower() else 'Claude could not start: '+(reason.splitlines() or ['no reason given'])[-1][:200])
    short=re.search(r'\b[0-9a-f]{8}\b',result.stdout)
    if not short:raise OSError('Claude did not report the chat.')
    return short[0]


def title(text):return ' '.join(text.split())[:60]


def start_claude(project,text,model,effort):
    """Returns as soon as Claude names the chat. Its transcript can take a minute more, longer than a phone waits."""
    short=background(project,text,model,effort,'--name='+title(text))
    for _ in range(20):
        sid=next((r.get('sessionId') for r in agents() if r.get('id')==short),None)
        if sid:return 'claude:'+sid
        time.sleep(.5)
    raise LaunchError(f'Claude is waiting for a setup answer in this project. On the Mac, run: claude attach {short}')


def resume_claude(sid,project,text,model,effort):
    """Carry on one chat, in the same conversation, with the given model and effort."""
    rows=[r for r in agents() if r.get('sessionId')==sid]
    if any(r.get('kind')!='background' for r in rows):raise LaunchError('This chat is open on the Mac. Continue it there, or close it there first.')
    # Restarting it now would lose the message it is on.
    if any(r.get('pid') and r.get('state')!='done' for r in rows):raise LaunchError('Claude is still busy with the last message. Try again in a moment.')
    if rows:
        # A listed entry keeps its old model, and resuming beside it would make a copy. Removing it keeps the conversation.
        if any(r.get('pid') for r in rows):stop_claude(sid)
        if claude('rm',sid[:8]).returncode:raise LaunchError('Claude kept unfinished work for this chat. Continue it on the Mac.')
    if background(project,text,model,effort,'--resume',sid)!=sid[:8]:raise OSError('Claude continued this in another chat.')


def claude(*arguments):
    return subprocess.run([*SHELL,claude_binary() or 'claude',*arguments],capture_output=True,text=True,timeout=20,stdin=subprocess.DEVNULL)


def agents():
    try:return [r for r in json.loads(claude('agents','--json','--all').stdout) if isinstance(r,dict)]
    except ValueError:return []


def stop_claude(sid):
    if claude('stop',sid[:8]).returncode:raise LaunchError('Claude did not stop. Try again, or stop it on the Mac.')


def unwrap(command):
    """Codex runs everything as `zsh -lc '…'`; the user should see and judge the command itself."""
    try:parts=shlex.split(command)
    except ValueError:return command
    return parts[2] if len(parts)==3 and parts[0].split('/')[-1] in ('zsh','bash','sh') and parts[1] in ('-c','-lc') else command


class CodexThreads:
    """Codex chats started here. They run in this companion's own Codex process, so it can stop them and answer their requests.

    Codex lets one program at a time write to a chat, so the desktop app cannot continue one until `let_go`.
    """
    def __init__(self,binary,bridge):
        self.binary,self.bridge=binary,bridge
        self.process=None;self.lock=threading.RLock();self.write=threading.Lock();self.number=0
        self.waiting={};self.threads={};self.turns={};self.items={};self.listed=(0,[]);self.used=0

    def _ensure(self):
        with self.lock:
            self.used=time.time()
            if self.process and self.process.poll() is None:return
            if not self.binary:raise LaunchError('Codex is not installed on this computer.')
            self.threads.clear();self.turns.clear();self.items.clear()
            self.process=subprocess.Popen([*SHELL,self.binary,'app-server','--listen','stdio://'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,bufsize=1)
            self.reader=threading.Thread(target=self._read,args=(self.process,),daemon=True);self.reader.start()
            self.call('initialize',{'clientInfo':{'name':'zcoder','title':'Z Coder','version':'1.0'},'capabilities':{'experimentalApi':True}},ready=False)
            self._send({'method':'initialized','params':{}})

    def _send(self,message):
        with self.write:self.process.stdin.write(json.dumps(message)+'\n');self.process.stdin.flush()

    def call(self,method,params,timeout=30,ready=True):
        if ready:self._ensure()
        with self.lock:self.number+=1;number=self.number
        slot=self.waiting[number]={'done':threading.Event()}
        try:
            self._send({'id':number,'method':method,'params':params})
            if not slot['done'].wait(timeout):raise TimeoutError('Codex did not answer.')
        except (OSError,ValueError):raise LaunchError('Codex stopped. Try again.')
        finally:self.waiting.pop(number,None)
        if 'error' in slot:
            reason=str((slot['error'] or {}).get('message','request failed'))[:200]
            raise OpenElsewhere('This chat is open in the Codex app on the Mac.') if 'active writer' in reason else LaunchError('Codex: '+reason)
        return slot.get('result') or {}

    def _read(self,process):
        for line in process.stdout:
            try:message=json.loads(line)
            except ValueError:continue
            method,params=message.get('method'),message.get('params') or {}
            if method and 'id' in message:threading.Thread(target=self._answer,args=(message['id'],method,params),daemon=True).start()
            elif method=='turn/started':self.turns[params['threadId']]=params['turn']['id']
            elif method=='turn/completed':
                if self.turns.get(params['threadId'])==params['turn']['id']:self.turns.pop(params['threadId'])
            elif method=='item/started' and params.get('item',{}).get('type')=='fileChange':self.items[params['item']['id']]=params['item']
            elif method=='item/completed':self.items.pop(params.get('item',{}).get('id'),None)
            elif message.get('id') in self.waiting:
                slot=self.waiting[message['id']];slot.update({k:message[k] for k in ('result','error') if k in message});slot['done'].set()
        self.turns.clear()
        for slot in list(self.waiting.values()):slot['error']={'message':'Codex stopped.'};slot['done'].set()

    def _answer(self,number,method,params):
        thread=params.get('threadId')
        try:
            if method=='item/commandExecution/requestApproval' and isinstance(params.get('command'),str):
                command=unwrap(params['command']);result={'decision':self._approval(thread,'Bash',{'command':command,'description':params.get('reason') or ''},params.get('cwd'),command)}
            elif method=='item/fileChange/requestApproval':
                changes=self.items.get(params.get('itemId'),{}).get('changes') or []
                paths=[c.get('path','') for c in changes];preview='\n\n'.join(c.get('path','')+'\n'+str(c.get('diff','')) for c in changes)
                worst=max(paths,key=lambda p:['low','medium','high'].index(describe('Edit',{'file_path':p},self.threads.get(thread))['risk']),default='')
                result={'decision':self._approval(thread,'Edit',{'file_path':worst,'description':params.get('reason') or f'Changes {len(paths)} file'+('' if len(paths)==1 else 's')},None,preview)}
            elif method=='item/tool/requestUserInput':result={'answers':self._questions(thread,params.get('questions') or [])}
            else:return self._send({'id':number,'error':{'code':-32601,'message':'Not available in Z Coder.'}})
            self._send({'id':number,'result':result})
        except (OSError,ValueError):
            # Never leave Codex waiting, and never allow something by accident.
            try:self._send({'id':number,'result':{'answers':{}} if method.endswith('requestUserInput') else {'decision':'decline'}})
            except (OSError,ValueError):pass

    def _ask(self,thread,value,kind):
        request=self.bridge.create('codex:'+thread,value,timeout=12*3600,kind=kind)
        return self.bridge.wait(request,released=lambda:thread not in self.turns)

    def _approval(self,thread,tool,data,folder,preview):
        # The user must be able to read all of what they allow.
        if not preview or len(preview)>3000:return 'decline'
        question=f'Allow this {tool} request once?\n\n{preview}'
        response=self._ask(thread,{'questions':[{'question':question,'options':[{'label':'Allow once'},{'label':'Deny'}]}],'approval':{**describe(tool,data,folder or self.threads.get(thread)),'input':preview}},'approval')
        return 'accept' if response and response['hookSpecificOutput']['updatedInput']['answers'][question]=='Allow once' else 'decline'

    def _questions(self,thread,questions):
        # A secret must be typed on the Mac, not sent through a chat.
        if any(q.get('isSecret') for q in questions):return {}
        asked=[{'question':q['question'],'options':[{'label':o['label'],'description':o.get('description','')} for o in q.get('options') or []] or [{'label':'Decide for me'}]} for q in questions]
        response=self._ask(thread,{'questions':asked},'question')
        answers=response['hookSpecificOutput']['updatedInput']['answers'] if response else {}
        return {q['id']:{'answers':[answers[q['question']]]} for q in questions if q['question'] in answers}

    def models(self):
        at,rows=self.listed
        if not rows or time.time()-at>3600:
            rows=[{'id':m['model'],'name':m.get('displayName') or m['model'],'efforts':[e['reasoningEffort'] for e in m.get('supportedReasoningEfforts',[])]} for m in self.call('model/list',{}).get('data',[]) if not m.get('hidden')]
            self.listed=(time.time(),rows)
        return rows

    def start(self,project,text,model,effort):
        # The same rule as Claude's manual mode: work inside the project, ask for anything else.
        thread=self.call('thread/start',{'cwd':project,'approvalPolicy':'on-request','sandbox':'workspace-write',**({'model':model} if model else {})})['thread']['id']
        self.threads[thread]=project;self.send(thread,text,effort);return 'codex:'+thread

    def resume(self,thread,project,text,effort=None,model=None):
        """Carry on a chat that was let go. Raises OpenElsewhere while another program has it."""
        self.call('thread/resume',{'threadId':thread,'cwd':project,'approvalPolicy':'on-request','sandbox':'workspace-write','excludeTurns':True})
        self.threads[thread]=project;self.send(thread,text,effort,model)

    def let_go(self):
        """Free every finished chat for the desktop app. Only ending the process does; unsubscribing keeps them locked.

        shortcut: one running chat keeps the others, use a process for each chat if that gets in the way.
        """
        with self.lock:
            if self.threads and not self.turns and not self.waiting and time.time()-self.used>30:self.close()

    def live(self,thread):return bool(self.process and self.process.poll() is None and thread in self.threads)

    def send(self,thread,text,effort=None,model=None):
        content=[{'type':'text','text':text}];turn=self.turns.get(thread)
        if turn:return self.call('turn/steer',{'threadId':thread,'expectedTurnId':turn,'input':content})
        self.call('turn/start',{'threadId':thread,'input':content,**({'model':model} if model else {}),**({'effort':effort} if effort else {})})

    def stop(self,thread):
        turn=self.turns.get(thread)
        if turn:self.call('turn/interrupt',{'threadId':thread,'turnId':turn})

    def close(self):
        if not self.process:return
        self.process.terminate()
        try:self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
        # Its last act clears the running turns, which must not touch the next process.
        self.reader.join(timeout=3);self.process.stdin.close();self.process.stdout.close()
        self.threads.clear()


def choice(provider,model,effort,models):
    known=next((m for m in models if m['id']==model),None)
    if model and not known:raise LaunchError('Choose one of the listed models.')
    if effort and effort not in (known['efforts'] if known else EFFORTS if provider=='claude' else []):raise LaunchError('Choose one of the listed effort levels.')
    return model or None,effort or None


def check(config,body,models):
    """The validated (provider, project, text, model, effort) of a phone's request."""
    provider,project,text,model,effort=(body.get(k) for k in ('provider','project','text','model','effort'))
    if provider not in ('claude','codex'):raise LaunchError('Choose Claude or Codex.')
    if project not in approved(config):raise LaunchError('This project is not approved on the Mac.')
    if not isinstance(text,str) or not text.strip() or len(text)>8000:raise LaunchError('Enter a message of 1–8,000 characters.')
    return provider,project,text.strip(),*choice(provider,model,effort,models)


if __name__=='__main__':
    from companion.app import load_config
    from companion.paths import state_directory
    if len(sys.argv)!=3 or sys.argv[1] not in ('approve','remove'):raise SystemExit('usage: python3 -m companion.launch approve|remove <project folder>')
    try:
        load_config(state_directory());folder=str(Path(sys.argv[2]).expanduser().resolve())
        approve(state_directory(),folder,remove=sys.argv[1]=='remove')
        if sys.argv[1]=='approve':
            from tools.install_integrations import install_claude
            install_claude(folder);print('Approved. Phones can start chats in',folder)
        else:print('Removed. Phones can no longer start chats in',folder)
    except (OSError,ValueError) as error:raise SystemExit(str(error))
