"""Phase 4: what happened between messages, changed files, search and images."""
import json
import os
from pathlib import Path
import subprocess
import unittest
import uuid

from companion import changes
from companion.catalog import Catalog,Source
from companion.steps import extract,tests
from tests.test_dependable import Temp


class StepTests(Temp):
    def test_test_summaries(self):
        for output,expected in {'...\n24 passed in 1.9s':(24,0),'=== 2 failed, 5 passed, 1 warning in 3s ===':(5,2),'Tests:       1 failed, 8 passed, 9 total\nTime: 2s':(8,1),
                'test result: ok. 5 passed; 0 failed; 0 ignored':(5,0),'Ran 12 tests in 0.1s\n\nFAILED (failures=2, errors=1)':(9,3),'Ran 3 tests in 0.1s\n\nOK':(3,0),'copied 5 files':None,'0 errors':None}.items():
            with self.subTest(output):self.assertEqual(tests(output),expected)
    def test_claude_steps_follow_their_message_and_get_results(self):
        sid=str(uuid.uuid4());path=self.root/'a.jsonl'
        message=lambda role,content:{'type':role,'sessionId':sid,'uuid':str(uuid.uuid4()),'timestamp':'2026-01-01T00:00:00Z','message':{'role':role,'content':content}}
        use=lambda i,name,**data:message('assistant',[{'type':'tool_use','id':i,'name':name,'input':data}]);result=lambda i,text,error=False:message('user',[{'type':'tool_result','tool_use_id':i,'content':text,'is_error':error}])
        rows=[message('user','Fix it'),use('a','Bash',command='pytest -q',description='Run tests'),result('a','1 failed, 3 passed',True),use('b','Edit',file_path='/p/src/pay.py',old_string='secret text'),message('assistant','Halfway'),use('c','TodoWrite'),use('d','Bash',command='make')]
        path.write_text(''.join(json.dumps(r)+'\n' for r in rows));catalog=Catalog(self.root/'c.sqlite','mac');catalog.ingest(Source('claude',sid,path,'/p','T'))
        page=catalog.page('claude',sid);first,second=(m['sequence'] for m in page['messages'])
        a,b,d=page['steps'];self.assertEqual((a['after'],a['title'],a['detail'],a['status'],a['passed'],a['failed']),(first,'Run tests','pytest -q','failed',3,1))
        self.assertEqual((b['kind'],b['title'],b['status']),('edit','pay.py','running'));self.assertNotIn('secret text',json.dumps(b));self.assertEqual((d['after'],d['status']),(second,'running'))
        self.assertEqual([s['id'] for s in catalog.page('claude',sid,before=second)['steps']],['a','b'])
    def test_codex_steps(self):
        item=lambda **i:{'timestamp':'t','type':'event_msg','payload':{'type':'item_completed','item':i}}
        (step,),_=extract('codex',item(type='CommandExecution',id='1',command=['/bin/zsh','-lc','npm test'],parsed_cmd=[{'type':'unknown'}],status='completed',exit_code=1,aggregated_output='Tests: 1 failed, 2 passed'),'s')
        self.assertEqual((step['kind'],step['title'],step['status'],step['failed']),('command','npm test','failed',1))
        (step,),_=extract('codex',item(type='FileChange',id='2',changes={'/p/a.py':{},'/p/b.py':{}},status='completed'),'s');self.assertEqual((step['kind'],step['title']),('edit','a.py, b.py'))
        for bad in ({'payload':None},{'payload':{'type':'item_completed','item':None}},item(type='Reasoning',id='3')):self.assertEqual(extract('codex',bad,'s'),([],[]))


class ChangeTests(Temp):
    def git(self,*a):subprocess.run(['git','-C',str(self.repo),'-c','user.name=t','-c','user.email=t@example.com',*a],check=True,capture_output=True)
    def setUp(self):
        super().setUp();self.repo=self.root/'repo';self.repo.mkdir();self.git('init','-q')
    def test_report(self):
        self.assertFalse(changes.report(self.root)['available'])
        (self.repo/'a b.py').write_text('one\ntwo\n');(self.repo/'gone.txt').write_text('x\n');self.git('add','-A');self.assertEqual({f['status'] for f in changes.report(self.repo)['files']},{'added'})
        self.git('commit','-qm','x');(self.repo/'a b.py').write_text('one\n2\n');(self.repo/'gone.txt').unlink();(self.repo/'.env').write_text('KEY=hunter2');(self.repo/'pic').write_bytes(b'\0\1');(self.repo/'big.txt').write_text('y'*70000)
        files={f['path']:f for f in changes.report(self.repo)['files']}
        self.assertEqual((files['a b.py']['added'],files['a b.py']['removed'],files['a b.py']['status']),(1,1,'changed'));self.assertIn('-two\n+2',files['a b.py']['diff'])
        self.assertEqual(files['gone.txt']['status'],'deleted');self.assertNotIn('hunter2',json.dumps(files));self.assertTrue(files['pic']['binary']);self.assertEqual(files['big.txt']['diff'],'')
    def test_looking_runs_nothing_from_the_repository(self):
        marker=self.root/'ran';script=self.root/'evil.sh';script.write_text(f'#!/bin/sh\ntouch "{marker}"\n');script.chmod(0o755)
        (self.repo/'a.txt').write_text('1\n');(self.repo/'.gitattributes').write_text('*.txt diff=evil\n');self.git('add','-A');self.git('commit','-qm','x');(self.repo/'a.txt').write_text('2\n')
        for name in ('core.fsmonitor','diff.external','diff.evil.textconv','diff.evil.command'):self.git('config',name,str(script))
        self.assertIn('+2',changes.report(self.repo)['files'][0]['diff']);self.assertFalse(marker.exists())
    def test_images_stay_inside_the_project(self):
        png=b'\x89PNG\r\n\x1a\n';(self.repo/'a.png').write_bytes(png);(self.root/'out.png').write_bytes(png);(self.repo/'fake.png').write_text('text');(self.repo/'link.png').symlink_to(self.root/'out.png')
        self.assertEqual(changes.image(self.repo/'a.png',[self.repo]),(png,'image/png'))
        for name in ('../out.png','fake.png','link.png','missing.png','.'):self.assertIsNone(changes.image(self.repo/name,[self.repo]))


class SearchTests(Temp):
    def test_search_finds_old_messages_and_opens_around_them(self):
        catalog=Catalog(self.root/'c.sqlite','mac');sid=str(uuid.uuid4());path=self.root/'a.jsonl'
        path.write_text(''.join(json.dumps({'type':'user','sessionId':sid,'message':{'role':'user','content':'the pelican crossing' if n==20 else f'message {n}'}})+'\n' for n in range(100)))
        catalog.ingest(Source('claude',sid,path,'/code/shop','Zoo'));catalog.prefs('claude',sid,{'title':'Birds'})
        hit,=catalog.search('PELIC cross','phone');self.assertEqual((hit['title'],hit['project'],hit['snippet']),('Birds','shop','the pelican crossing'))
        page=catalog.page('claude',sid,catalog.around('claude',sid,hit['sequence'],50),50)['messages'];place=[m['sequence'] for m in page].index(hit['sequence']);self.assertTrue(20<=place<=30)
        self.assertIsNone(catalog.around('claude',sid,page[-1]['sequence']+60))
        catalog.visibility('phone','claude',sid,True);self.assertEqual(catalog.search('pelican','phone'),[]);self.assertEqual(len(catalog.search('pelican','tablet')),1)
        for bad in ('','  ','"','x'*501):
            with self.assertRaises(ValueError):catalog.search(bad)
