"""Phase 5: chats a phone starts, steers and stops."""
import json
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch
import uuid

from companion import launch
from companion.app import App,Problem,load_config
from companion.question_bridge import QuestionBridge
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
    def test_claude_gets_the_message_as_text_and_one_chat_per_request(self):
        log=self.root/'args';binary=self.root/'claude';binary.write_text(f'#!{sys.executable}\nimport json,sys\nif "agents" in sys.argv:print(json.dumps([{{"id":"0a1b2c3d","sessionId":"full","state":"working"}}]))\nelse:open({str(log)!r},"a").write(json.dumps(sys.argv[1:])+"\\n");print("backgrounded · 0a1b2c3d · name")\n');binary.chmod(0o755)
        record=self.root/'home/.claude/projects/p/full.jsonl';record.parent.mkdir(parents=True);record.touch()
        launch.approve(self.root/'state',self.project);self.app.runtime=type('R',(),{'session':lambda *a:{'ok':1},'close':lambda s:None})()
        with patch('companion.launch.claude_binary',return_value=str(binary)),patch.object(Path,'home',return_value=self.root/'home'):
            body=self.body();first=self.app.launch(body);self.assertEqual(first['status'],'started');self.assertEqual(self.app.launch(body),first)
            with self.assertRaises(Problem):self.app.launch({**body,'text':'else'})
        args,=map(json.loads,log.read_text().splitlines());self.assertEqual(args[-2:],['--','--dangerously-skip-permissions']);self.assertIn('manual',args);self.assertEqual(first['sessionKey'],'claude:full')
    def test_a_desktop_chat_is_never_stopped_from_here(self):
        self.app.sessions['codex:x']={'provider':'codex','id':'x','workspace':self.project}
        with self.assertRaises(Problem) as error:self.app.stop('codex:x')
        self.assertEqual(error.exception.status,409)
