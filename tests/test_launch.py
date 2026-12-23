"""Phase 5: chats a phone starts, steers and stops."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
import uuid

from companion import launch
from companion.app import App,Problem,load_config
from companion.question_bridge import QuestionBridge
from companion.runtime import DiscoveryRuntime
from tests.test_dependable import Temp

# Speaks just enough of the Codex protocol to ask one thing per turn and log what it was told.
CODEX='''#!%s
import json,sys
log=open(%r,'a',buffering=1);say=lambda m:print(json.dumps(m),flush=True);turn=0
for line in sys.stdin:
    m=json.loads(line);log.write(line);n,method,p=m.get('id'),m.get('method'),m.get('params') or {}
    if method=='initialize':say({'id':n,'result':{}})
    elif method=='model/list':say({'id':n,'result':{'data':[{'model':'gpt-x','displayName':'GPT X','supportedReasoningEfforts':[{'reasoningEffort':'high'}]},{'model':'old','hidden':True}]}})
    elif method=='thread/start':say({'id':n,'result':{'thread':{'id':'t1'}}})
    elif method=='thread/resume':say({'id':n,'error':{'message':'thread t1 already has an active writer'}} if p['threadId']=='open' else {'id':n,'result':{'thread':{'id':p['threadId']}}})
    elif method=='turn/start':
        turn+=1;text=p['input'][0]['text'];say({'method':'turn/started','params':{'threadId':'t1','turn':{'id':str(turn)}}});say({'id':n,'result':{'turn':{'id':str(turn)}}})
        base={'threadId':'t1','turnId':str(turn),'itemId':'i','startedAtMs':0}
        if text=='run':say({'id':900,'method':'item/commandExecution/requestApproval','params':{**base,'command':"/bin/zsh -lc 'rm -rf build'",'cwd':'/p'}})
        if text=='long':say({'id':901,'method':'item/commandExecution/requestApproval','params':{**base,'command':'x'*4000}})
        if text=='edit':
            say({'method':'item/started','params':{'threadId':'t1','item':{'type':'fileChange','id':'i','changes':[{'path':'a.py','diff':'+1'},{'path':'/etc/hosts','diff':'+2'}]}}})
            say({'id':902,'method':'item/fileChange/requestApproval','params':base})
        if text=='ask':say({'id':903,'method':'item/tool/requestUserInput','params':{**base,'isBlocking':True,'questions':[{'id':'q','header':'h','question':'Which?','options':[{'label':'A','description':'a'}]}]}})
        if text=='other':say({'id':904,'method':'item/permissions/requestApproval','params':base})
    elif method in ('turn/steer','turn/interrupt'):
        say({'id':n,'result':{}})
        if method=='turn/interrupt':say({'method':'turn/completed','params':{'threadId':'t1','turn':{'id':p['turnId']}}})
'''


class CodexTests(Temp):
    def setUp(self):
        super().setUp();binary=self.root/'codex';self.log=self.root/'log';binary.write_text(CODEX%(sys.executable,str(self.log)));binary.chmod(0o755)
        self.bridge=QuestionBridge(self.root);self.codex=launch.CodexThreads(str(binary),self.bridge);self.addCleanup(self.codex.close)
    def until(self,check):
        for _ in range(100):
            value=check()
            if value:return value
            time.sleep(.05)
        self.fail('Nothing happened')
    def told(self,number):return self.until(lambda:next((m for m in map(json.loads,self.log.read_text().splitlines()) if m.get('id')==number and 'method' not in m),None))
    def begin(self,text):
        if not self.codex.live('t1'):self.codex.start('/p',text,None,None)
        else:self.codex.send('t1',text)
    def next_turn(self):self.codex.stop('t1');self.until(lambda:'t1' not in self.codex.turns)
    def test_requests_reach_the_phone_and_answers_reach_codex(self):
        self.begin('run');request,=self.until(lambda:self.bridge.pending('codex:t1'));self.assertEqual((request['kind'],request['approval']['risk'],request['approval']['command']),('approval','high','rm -rf build'))
        self.bridge.answer('codex:t1',request['id'],{request['questions'][0]['text']:['Allow once']});self.assertEqual(self.told(900)['result'],{'decision':'accept'})
        started=next(m for m in map(json.loads,self.log.read_text().splitlines()) if m.get('method')=='thread/start')['params'];self.assertEqual((started['approvalPolicy'],started['sandbox']),('on-request','workspace-write'))
        self.next_turn();self.begin('edit');request,=self.until(lambda:self.bridge.pending('codex:t1'));self.assertEqual((request['approval']['command'],request['approval']['risk']),('/etc/hosts','high'))
        self.bridge.answer('codex:t1',request['id'],{request['questions'][0]['text']:['Deny']});self.assertEqual(self.told(902)['result'],{'decision':'decline'})
        self.next_turn();self.begin('ask');request,=self.until(lambda:self.bridge.pending('codex:t1'));self.bridge.answer('codex:t1',request['id'],{},{'Which?':'Neither'});self.assertEqual(self.told(903)['result'],{'answers':{'q':{'answers':['Neither']}}})
        self.next_turn();self.begin('long');self.assertEqual(self.told(901)['result'],{'decision':'decline'})
        self.next_turn();self.begin('other');self.assertIn('error',self.told(904))
    def test_stopping_withdraws_an_open_request_and_denies_it(self):
        self.begin('run');self.until(lambda:self.bridge.pending('codex:t1'));self.codex.stop('t1');self.assertEqual(self.told(900)['result'],{'decision':'decline'});self.assertEqual(self.bridge.pending('codex:t1'),[])
    def test_a_message_during_a_turn_steers_it(self):
        self.begin('hi');self.until(lambda:'t1' in self.codex.turns);self.codex.send('t1','not that one')
        self.assertEqual([m['method'] for m in map(json.loads,self.log.read_text().splitlines()) if m.get('method','').startswith('turn/')],['turn/start','turn/steer'])
    def test_a_finished_chat_is_let_go_and_picked_up_again(self):
        self.begin('hi');self.until(lambda:'t1' in self.codex.turns);process=self.codex.process;self.codex.used=0;self.codex.let_go();self.assertTrue(self.codex.live('t1'))
        self.next_turn();self.codex.let_go();self.assertTrue(self.codex.live('t1'));self.codex.used=0;self.codex.let_go();self.assertFalse(self.codex.live('t1'));self.assertIsNotNone(process.poll())
        self.codex.resume('t1','/p','more','high','gpt-x');self.until(lambda:'t1' in self.codex.turns);self.assertTrue(self.codex.live('t1'))
        said=[m for m in map(json.loads,self.log.read_text().splitlines()) if m.get('method') in ('thread/resume','turn/start')];self.assertEqual((said[-2]['params']['approvalPolicy'],said[-2]['params']['sandbox'],said[-1]['params']['model'],said[-1]['params']['effort']),('on-request','workspace-write','gpt-x','high'))
        with self.assertRaises(launch.OpenElsewhere):self.codex.resume('open','/p','more')
    def test_models(self):self.assertEqual(self.codex.models(),[{'id':'gpt-x','name':'GPT X','efforts':['high']}])


class LaunchTests(Temp):
    def setUp(self):
        super().setUp();self.project=str((self.root/'project').resolve());Path(self.project).mkdir();self.app=App(load_config(self.root/'state'),self.root/'state');self.addCleanup(self.app.close)
    def body(self,**changes):return {'provider':'claude','project':self.project,'text':'--dangerously-skip-permissions','commandId':str(uuid.uuid4()),**changes}
    def test_only_folders_approved_on_the_mac(self):
        state=self.root/'state'
        for bad in (self.root/'missing',Path.home(),Path('/')):
            with self.assertRaises(launch.LaunchError):launch.approve(state,bad)
        launch.approve(state,self.project);self.assertEqual(launch.approved(load_config(state)),[self.project])
        ok=launch.check(load_config(state),self.body(model='opus',effort='max'),launch.CLAUDE);self.assertEqual(ok[3:],('opus','max'))
        for change in ({'provider':'x'},{'project':self.project+'/..'},{'project':self.project+'/sub'},{'project':None},{'text':' '},{'text':'x'*8001},{'model':'--x'},{'model':'opus','effort':'extreme'},{'effort':['a']}):
            with self.subTest(change),self.assertRaises(launch.LaunchError):launch.check(load_config(state),self.body(**change),launch.CLAUDE)
        config=load_config(state);config['protectedWorkspaces']=[str(self.root)];(state/'config.json').write_text(json.dumps(config));self.assertEqual(launch.approved(load_config(state)),[])
        launch.approve(state,self.project,remove=True);self.assertEqual(load_config(state)['approvedProjects'],[])
    def claude(self):
        """An approved project, a home folder and a stand-in for the claude command that logs what it was told."""
        self.sid='0a1b2c3d-1111-4222-8333-444455556666';self.home=self.root/'home';self.rows=self.root/'rows';self.log=self.root/'args';binary=self.root/'claude'
        self.say(state='working');self.log.touch()
        binary.write_text(f'#!{sys.executable}\nimport json,sys\nif "agents" in sys.argv:print(open({str(self.rows)!r}).read())\nelse:open({str(self.log)!r},"a").write(json.dumps(sys.argv[1:])+"\\n");print("backgrounded · 0a1b2c3d · name")\n');binary.chmod(0o755)
        launch.approve(self.root/'state',self.project);self.app.runtime=DiscoveryRuntime(self.root/'state','mac',[],home=self.home)
        for change in (patch('companion.launch.claude_binary',return_value=str(binary)),patch('companion.app.presence.idle_seconds',return_value=0)):change.start();self.addCleanup(change.stop)
    def say(self,**row):self.rows.write_text(json.dumps([{'id':'0a1b2c3d','sessionId':self.sid,'kind':'background',**row}]))
    def told(self):return [json.loads(line) for line in self.log.read_text().splitlines()]
    def transcript(self,*rows):
        file=self.home/'.claude/projects/p'/(self.sid+'.jsonl');file.parent.mkdir(parents=True,exist_ok=True)
        file.write_text(''.join(json.dumps({'type':role,'uuid':str(uuid.uuid4()),'sessionId':self.sid,'cwd':self.project,'timestamp':'2026-12-22T00:00:00Z','message':{'role':role,'content':text}})+'\n' for role,text in rows))
    def registry(self,status='idle',**changes):
        started=subprocess.run(['/bin/ps','-o','lstart=','-p',str(os.getpid())],capture_output=True,text=True,env={**os.environ,'TZ':'UTC'}).stdout
        file=self.home/'.claude/sessions/1.json';file.parent.mkdir(parents=True,exist_ok=True)
        file.write_text(json.dumps({'sessionId':self.sid,'cwd':self.project,'pid':os.getpid(),'procStart':' '.join(started.split()),'peerProtocol':1,'kind':'bg','status':status,**changes}));return file
    def test_a_started_chat_opens_before_claude_has_written_anything(self):
        self.claude();body=self.body(model='haiku',effort='low');first=self.app.launch(body);self.assertEqual((first['status'],first['sessionKey']),('started','claude:'+self.sid));self.assertEqual(self.app.launch(body),first)
        with self.assertRaises(Problem):self.app.launch({**body,'text':'else'})
        args,=self.told();self.assertEqual(args[-2:],['--','--dangerously-skip-permissions']);self.assertIn('manual',args)
        chat,=self.app.list_sessions()['sessions'];self.assertEqual((chat['effort'],chat['capabilities']['sendMessage'],chat['capabilities']['stop'],chat['capabilities']['changeModel']),('low',False,True,False));self.assertIn('claude attach 0a1b2c3d',chat['statusDetail'])
        shown=self.app.history(first['sessionKey']);self.assertEqual(([m['text'] for m in shown['messages']],shown['activity'],shown['streamId']),([body['text']],'working','starting'))
        self.transcript(('user',body['text']),('assistant','hi'));self.app.runtime.scan()
        shown=self.app.history(first['sessionKey']);self.assertEqual([m['text'] for m in shown['messages']],[body['text'],'hi']);self.assertNotEqual((shown['activity'],shown['streamId']),('working','starting'))
    def test_a_finished_chat_is_let_go_and_picked_up_again(self):
        self.claude();key=self.app.launch(self.body(model='haiku'))['sessionKey'];self.transcript(('user','a'),('assistant','b'));file=self.registry();self.app.runtime.scan()
        self.say(state='done',pid=1);self.app.hand_back();self.assertNotIn(['stop','0a1b2c3d'],self.told())
        self.app.launched[key]['at']-=60
        self.say(state='working',pid=1);self.app.hand_back();self.registry('busy');self.say(state='done',pid=1);self.app.hand_back();self.assertNotIn(['stop','0a1b2c3d'],self.told())
        self.registry()
        with patch('companion.app.presence.idle_seconds',return_value=999):self.app.hand_back()
        self.assertNotIn(['stop','0a1b2c3d'],self.told());self.app.hand_back();self.assertEqual(self.told()[-1],['stop','0a1b2c3d'])
        file.unlink();self.say(state='done');self.app.runtime.scan();send=lambda **c:self.app.send(key,{'text':'more','commandId':str(uuid.uuid4()),**c})
        self.assertEqual(send(model='opus',effort='high')['status'],'sent_to_inbox');remove,resume=self.told()[-2:]
        self.assertEqual((remove,resume[:3],resume[-6:]),(['rm','0a1b2c3d'],['--bg','--resume',self.sid],['--model','opus','--effort','high','--','more']))
        self.assertEqual((self.app.history(key)['activity'],send()['status']),('working','rejected'));self.app.launched[key]['at']-=60;self.say(state='working',pid=1);self.assertIn('still busy',send()['message']);self.app=App(load_config(self.root/'state'),self.root/'state');self.addCleanup(self.app.close);self.assertEqual(self.app.launched[key]['model'],'opus')
        self.app.runtime=DiscoveryRuntime(self.root/'state','mac',[],home=self.home);self.app.launched[key]['at']-=60;self.say(kind='interactive',pid=1);self.assertIn('open on the Mac',send()['message'])
        with self.assertRaises(Problem):send(model='nope')
        self.registry(kind='interactive',entrypoint='claude-desktop');self.app.runtime.scan()
        with self.assertRaises(Problem) as error:send(model='opus')
        self.assertEqual(error.exception.status,409);launch.approve(self.root/'state',self.project,remove=True);file.unlink();self.app.runtime.scan();self.assertFalse(self.app.session(key)['canSend'])
    def test_a_codex_chat_open_on_the_mac_gets_the_message_there(self):
        self.app.codex=type('C',(),{'live':lambda *a:False,'close':lambda s:None,'turns':{},'models':lambda s:[{'id':'gpt-x','efforts':[]}],'resume':lambda s,*a:told.append(a)})();told=[]
        sid=str(uuid.uuid4());key='codex:'+sid;home=self.root/'home';file=home/'.codex/sessions'/f'rollout-{sid}.jsonl';file.parent.mkdir(parents=True);file.write_text(json.dumps({'type':'session_meta','payload':{'id':sid,'cwd':self.project}})+'\n')
        launch.approve(self.root/'state',self.project);self.app.codex_binary='codex';self.app.runtime=DiscoveryRuntime(self.root/'state','mac',[],home=home);self.app.runtime.scan();self.assertEqual(self.app.session(key)['sendMode'],'queued')
        self.app.remember(key,project=self.project,model=None,effort=None,text='a',at=0,startedAt='');self.assertEqual(self.app.session(key)['sendMode'],'resume')
        send=lambda **c:self.app.send(key,{'text':'more','commandId':str(uuid.uuid4()),**c})
        self.assertEqual((send(model='gpt-x')['status'],told),('sent_to_inbox',[(sid,self.project,'more',None,'gpt-x')]))
        def busy(*a):raise launch.OpenElsewhere('open')
        type(self.app.codex).resume=busy
        with patch('companion.app.execute',return_value={'status':'queued'}) as queue:self.assertEqual((send()['status'],queue.call_count,send(model='gpt-x')['status']),('queued',1,'queued'))
        launch.approve(self.root/'state',self.project,remove=True);self.assertEqual(self.app.session(key)['sendMode'],'queued')
    def test_a_desktop_chat_is_never_stopped_from_here(self):
        self.app.sessions['codex:x']={'provider':'codex','id':'x','workspace':self.project}
        with self.assertRaises(Problem) as error:self.app.stop('codex:x')
        self.assertEqual(error.exception.status,409)
