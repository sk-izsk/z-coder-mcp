import hashlib
import tempfile
import unittest
import uuid
from pathlib import Path
from companion.attachments import AttachmentStore
from companion.pairing import PairingAuthority,PairingError
from companion.events import EventStore
from companion.account_usage import normalize_codex

class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def test_upload_restart_retry_conflict_and_checksum(self):
        store=AttachmentStore(self.root);identifier=str(uuid.uuid4());data=b'hello'*100
        row=store.create(identifier,'chat-a','../../photo.jpg',len(data),hashlib.sha256(data).hexdigest())
        self.assertNotIn('/',row['name']);store.chunk(identifier,'chat-a',0,data[:100])
        store=AttachmentStore(self.root)
        self.assertEqual(store.chunk(identifier,'chat-a',0,data[:100])['offset'],100)
        for offset,payload in ((0,b'wrong'),(101,b'gap')):
            with self.assertRaises(ValueError):store.chunk(identifier,'chat-a',offset,payload)
        with self.assertRaises(ValueError):store.get(identifier,'chat-b')
        with self.assertRaises(ValueError):store.finish(identifier,'chat-a')
        store.chunk(identifier,'chat-a',100,data[100:]);self.assertEqual(store.finish(identifier,'chat-a')['status'],'ready')
        self.assertEqual(len(store.references('chat-a',[identifier])),1)
        store.remove(identifier,'chat-a')
        with self.assertRaises(ValueError):store.references('chat-a',[identifier])
    def test_checksum_mismatch_never_becomes_ready(self):
        store=AttachmentStore(self.root);identifier=str(uuid.uuid4());store.create(identifier,'c','x',1,'0'*64);store.chunk(identifier,'c',0,b'x')
        with self.assertRaises(ValueError):store.finish(identifier,'c')
        with self.assertRaises(ValueError):store.references('c',[identifier])
    def test_pairing_expiry_one_use_device_binding_and_revoke(self):
        now=[1000];store=PairingAuthority(self.root,lambda:now[0]);invite=store.invite()
        self.assertEqual(len(invite['code']),6)
        enrolled=store.redeem(invite['code'].lower(),'phone')
        self.assertTrue(store.verify(enrolled['token'],'phone'));self.assertFalse(store.verify(enrolled['token'],'ipad'))
        with self.assertRaises(PairingError):store.redeem(invite['code'],'ipad')
        replacement=store.invite();now[0]+=301
        with self.assertRaises(PairingError):store.redeem(replacement['code'],'ipad')
        self.assertTrue(store.verify(enrolled['token'],'phone')) # Expired QR is not expired trust.
        store.revoke('phone');self.assertFalse(store.verify(enrolled['token'],'phone'))
    def test_code_guessing_global_limit_survives_restart(self):
        store=PairingAuthority(self.root);invite=store.invite()
        for _ in range(10):
            with self.assertRaises(PairingError):store.redeem('000000','phone')
        store=PairingAuthority(self.root)
        with self.assertRaisesRegex(PairingError,'Too many'):store.redeem(invite['code'],'phone')
    def test_event_dedup_cursors_and_observation_restart(self):
        store=EventStore(self.root);self.assertEqual(store.page()['cursor'],0)
        for n in range(5):store.append(str(n),'message',{'body':str(n)})
        store.append('0','message',{'body':'duplicate'})
        page=store.page(0,2);self.assertEqual(len(page['events']),2);self.assertTrue(page['hasMore'])
        page2=store.page(page['cursor']);self.assertEqual([e['body'] for e in page2['events']],['2','3','4'])
        self.assertIsNone(store.observe('a',{'n':1}));self.assertEqual(EventStore(self.root).observe('a',{'n':2}),{'n':1})
    def test_usage_clock_alone_does_not_claim_a_reset_and_stale_does_not_alert(self):
        store=EventStore(self.root)
        def snapshot(used,reset,stale=False):return {'accounts':[{'provider':'codex','label':'Codex','stale':stale,'windows':[{'id':'w','label':'Week','usedPercent':used,'resetsAt':reset}]}]}
        store.usage(snapshot(99,'2020-01-01T00:00:00Z'));store.usage(snapshot(99,'2027-01-01T00:00:00Z'))
        self.assertEqual([event['kind'] for event in store.page(0)['events']],['usage_window_updated'])
        store.usage(snapshot(0,'2027-01-01T00:00:00Z',True));self.assertEqual(len(store.page(0)['events']),1)
        store.usage(snapshot(0,'2027-01-01T00:00:00Z'));self.assertEqual(store.page(0)['events'][-1]['kind'],'usage_recovered')
    def test_reset_summary_unknown_is_not_zero_and_not_inferred_from_credits(self):
        unknown=normalize_codex({'rateLimits':{'credits':{'hasCredits':True}}},{},'mac')['accounts'][0]
        self.assertIsNone(unknown['resets']['availableCount'])
        reported=normalize_codex({'rateLimits':{},'rateLimitResetCredits':{'availableCount':2,'credits':None}},{},'mac')['accounts'][0]
        self.assertEqual(reported['resets']['availableCount'],2)

class PortableQuestionTests(unittest.TestCase):
    def test_tool_blocks_until_real_answer_mailbox_then_returns_choice(self):
        import concurrent.futures
        import json
        import time
        from companion.catalog import Catalog,Source
        from companion.question_mcp import ask
        from prototype.question_bridge import QuestionBridge
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);sid=str(uuid.uuid4());transcript=root/'chat.jsonl'
            (root/'config.json').write_text(json.dumps({'computer':{'id':'mac'},'protectedWorkspaces':[]}))
            transcript.write_text(json.dumps({'type':'session_meta','payload':{'id':sid}})+'\n')
            Catalog(root/'catalog.sqlite3','mac').ingest(Source('codex',sid,transcript,'/example','Test'))
            bridge=QuestionBridge(root)
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future=pool.submit(ask,root,{'provider':'codex','sessionId':sid,'questions':[{'question':'Color?','options':[{'label':'Blue'},{'label':'Green'}]}]},3)
                deadline=time.monotonic()+2
                pending=[]
                while not pending and time.monotonic()<deadline:
                    pending=bridge.pending('codex:'+sid);time.sleep(.01)
                self.assertTrue(pending);self.assertFalse(future.done())
                bridge.answer('codex:'+sid,pending[0]['id'],{'Color?':['Green']})
                self.assertEqual(future.result(timeout=3)['answers'],{'Color?':'Green'})

class PricingTests(unittest.TestCase):
    def test_cache_ttl_unknown_is_range_and_requests_use_their_own_model(self):
        from companion.pricing import claude_cost
        record={'model':'claude-sonnet-5-5','usage':{'input_tokens':100,'output_tokens':100,'cache_read_input_tokens':100,'cache_creation_input_tokens':100}}
        result=claude_cost([record]);self.assertIsNone(result['amount']);self.assertLess(result['minimum'],result['maximum'])
        record['usage']['cache_creation']={'ephemeral_5m_input_tokens':100,'ephemeral_1h_input_tokens':0}
        result=claude_cost([record]);self.assertAlmostEqual(result['amount'],.00146)
        self.assertEqual(claude_cost([record,{'model':'unknown'}])['measurement'],'partial_estimate')
        self.assertIsNone(claude_cost([{'model':'unknown'}])['amount'])

class PermissionHookTests(unittest.TestCase):
    def test_allow_once_requires_explicit_matching_answer_and_never_updates_rules(self):
        import concurrent.futures,json,time
        from companion.claude_hooks import permission
        from prototype.question_bridge import QuestionBridge
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);sid=str(uuid.uuid4())
            (root/'config.json').write_text(json.dumps({'sessions':[{'provider':'claude','id':sid,'workspace':'/test'}]}))
            bridge=QuestionBridge(root)
            payload={'hook_event_name':'PermissionRequest','session_id':sid,'cwd':'/test','tool_name':'Bash','tool_input':{'command':'echo hello'}}
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future=pool.submit(permission,payload,root,3);pending=[];deadline=time.monotonic()+2
                while not pending and time.monotonic()<deadline:pending=bridge.pending(sid);time.sleep(.01)
                self.assertTrue(pending);self.assertEqual(pending[0]['kind'],'approval');self.assertFalse(future.done())
                text=pending[0]['questions'][0]['text'];bridge.answer(sid,pending[0]['id'],{text:['Allow once']})
                self.assertEqual(future.result(timeout=3),{'hookSpecificOutput':{'hookEventName':'PermissionRequest','decision':{'behavior':'allow'}}})
    def test_protected_project_and_timeout_return_no_decision(self):
        import json
        from companion.claude_hooks import permission
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);sid=str(uuid.uuid4());config={'protectedWorkspaces':['/protected'],'sessions':[{'provider':'claude','id':sid,'workspace':'/protected'}]}
            (root/'config.json').write_text(json.dumps(config))
            self.assertEqual(permission({'hook_event_name':'PermissionRequest','session_id':sid,'cwd':'/protected','tool_name':'Bash','tool_input':{'command':'echo hello'}},root,0),{})

class AccountBoundResetTests(unittest.TestCase):
    def test_account_switch_cannot_consume_another_accounts_reset(self):
        from companion.account_usage import CodexUsageReader,AccountChanged
        calls=[]
        def call(identifier,method,params):
            calls.append(method)
            if method=='account/read':return {'account':{}}
            if method=='account/rateLimits/read':return {'accountId':'new-account'}
            self.fail('Consumption must not run for another account')
        reader=CodexUsageReader('/unused');reader._request=lambda operation:operation(call)
        with self.assertRaises(AccountChanged):reader.consume_reset(None,'same-operation',hashlib.sha256(b'old-account').hexdigest())
        self.assertNotIn('account/rateLimitResetCredit/consume',calls)


class UploadCreationRecoveryTests(unittest.TestCase):
    def test_empty_orphan_from_creation_crash_is_recovered_but_content_is_not_adopted(self):
        with tempfile.TemporaryDirectory() as directory:
            store=AttachmentStore(directory);identifier=str(uuid.uuid4());(store.root/identifier).touch()
            self.assertEqual(store.create(identifier,'chat','empty',0,hashlib.sha256(b'').hexdigest())['offset'],0)
            bad=str(uuid.uuid4());(store.root/bad).write_bytes(b'unverified')
            with self.assertRaises(ValueError):store.create(bad,'chat','x',10,hashlib.sha256(b'unverified').hexdigest())

class ProtectedScopeTests(unittest.TestCase):
    def test_protection_survives_disabled_discovery_and_pinned_chat_workspace_move(self):
        from prototype.server import App,Problem,load_config
        from companion.scope import interaction_blocked
        with tempfile.TemporaryDirectory() as directory:
            config=load_config(directory);sid=str(uuid.uuid4());config['protectedSessions']=['codex:'+sid]
            config['sessions']=[{'provider':'codex','id':sid,'workspace':'/renamed/project','title':'Protected','transcript':'/unused','binary':'/unused'}]
            app=App(config,directory)
            with self.assertRaises(Problem) as error:app.send('codex:'+sid,{'text':'must never dispatch','commandId':str(uuid.uuid4())})
            self.assertEqual(error.exception.status,403)
            self.assertFalse(app.list_sessions()['sessions'][0]['capabilities']['sendMessage'])
            self.assertTrue(interaction_blocked('',[]))
            self.assertTrue(interaction_blocked('/protected/sub',['/protected']))
            self.assertFalse(interaction_blocked('/protected-other',['/protected']))

class ThreadCostTests(unittest.TestCase):
    def test_read_uses_account_only_rpc_and_rejects_another_threads_usage(self):
        from companion.account_usage import CodexUsageReader
        reader=CodexUsageReader('/unused');calls=[]
        def call(identifier,method,params):
            calls.append((method,params));return {'summary':{'estimatedUsageUsdMicros':99999999},'threadUsage':{'threadId':'wrong','estimatedUsageUsdMicros':500}}
        reader._request=lambda operation:operation(call)
        self.assertIsNone(reader.thread_usage('expected'))
        self.assertEqual(calls,[('account/usage/read',{'threadId':'expected'})])
    def test_missing_dollars_are_not_invented_from_credits(self):
        from companion.thread_cost import normalize
        result=normalize({'estimatedUsageCreditsMicros':2500000})
        self.assertIsNone(result['amount']);self.assertEqual(result['estimatedCredits'],2.5)
        self.assertEqual(normalize({'estimatedUsageUsdMicros':0})['amount'],0)
        self.assertIsNone(normalize({}))
