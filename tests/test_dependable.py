"""Phase 1: nothing stalls the desktop, nothing is lost on the way to the phone."""
import http.client
import base64
import hashlib
import socket
import ssl
import json
from datetime import datetime,timezone
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import uuid

import companion
from companion.app import App,load_config
from companion.catalog import Catalog,Source
from companion.claude_hooks import permission
from companion.events import EventStore
from companion.health import reachable
from companion.liveness import alive,announce
from companion.pairing import PairingAuthority,qr_svg
from companion.tls import SecureServer,identity
from companion.push import PushDelivery
from companion.question_bridge import QuestionBridge
from companion.server import handler


class Temp(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)


class LivenessTests(Temp):
    def test_alive_follows_the_listening_port(self):
        self.assertFalse(alive(self.root))
        server=ThreadingHTTPServer(('127.0.0.1',0),None);announce(self.root,server.server_port)
        self.assertTrue(alive(self.root));server.server_close();self.assertFalse(alive(self.root))

    def test_waiting_permission_returns_to_the_desktop_when_the_companion_stops(self):
        sid=str(uuid.uuid4());(self.root/'config.json').write_text(json.dumps({'sessions':[{'provider':'claude','id':sid,'workspace':'/test'}]}))
        payload={'hook_event_name':'PermissionRequest','session_id':sid,'cwd':'/test','tool_name':'Bash','tool_input':{'command':'ls'}}
        started=time.monotonic()
        self.assertEqual(permission(payload,self.root,30,released=lambda:True),{})
        self.assertLess(time.monotonic()-started,6);self.assertEqual(QuestionBridge(self.root).pending(sid),[])


class PushTests(Temp):
    def test_question_is_not_swallowed_by_a_later_message_and_messages_coalesce(self):
        events=EventStore(self.root);pairing=PairingAuthority(self.root);push=PushDelivery(self.root,'mac')
        pairing.redeem(pairing.invite()['code'],'phone');push.register('phone','android','t'*32,0)
        for n in range(3):events.append(f'm{n}','message',{'sessionKey':'claude:a'})
        events.append('q','question',{'sessionKey':'claude:a'});events.append('m9','message',{'sessionKey':'claude:b'})
        sent=[]
        with patch.object(PushDelivery,'fcm',lambda self,token,data:sent.append((data['kind'],data['session'],data['sequence']))):
            push.flush(events,pairing);push.flush(events,pairing)
        self.assertEqual(sent,[('message','claude:a','3'),('question','claude:a','4'),('message','claude:b','5')])

    def test_failure_resumes_at_the_unsent_event(self):
        events=EventStore(self.root);pairing=PairingAuthority(self.root);push=PushDelivery(self.root,'mac')
        pairing.redeem(pairing.invite()['code'],'phone');push.register('phone','android','t'*32,0)
        events.append('q1','question',{'sessionKey':'claude:a'});events.append('q2','question',{'sessionKey':'claude:a'})
        sent=[]
        def fcm(self,token,data):
            if data['sequence']=='2' and len(sent)<2:sent.append('failed');raise OSError()
            sent.append(data['sequence'])
        with patch.object(PushDelivery,'fcm',fcm):
            push.flush(events,pairing)
            with push.db() as db:db.execute('UPDATE devices SET next_attempt=0');db.commit()
            push.flush(events,pairing)
        self.assertEqual(sent,['1','failed','2'])


class ActivityTests(Temp):
    def test_a_long_codex_command_still_counts_as_working(self):
        sid=str(uuid.uuid4());path=self.root/'chat.jsonl'
        def state(minutes,idle):
            at=datetime.fromtimestamp(time.time()-minutes*60,timezone.utc).isoformat()
            path.write_text(json.dumps({'type':'session_meta','payload':{'id':sid}})+'\n'+json.dumps({'type':'event_msg','timestamp':at,'payload':{'type':'task_started'}})+'\n')
            os.utime(path,(time.time()-idle*60,)*2)
            catalog=Catalog(self.root/(uuid.uuid4().hex+'.sqlite'),'mac');catalog.ingest(Source('codex',sid,path,'/x','T'));return catalog.page('codex',sid)['activity']
        self.assertEqual(state(3,3),'working');self.assertEqual(state(40,0),'working');self.assertEqual(state(40,40),'unknown')

    def test_claude_uses_its_live_registry(self):
        sid=str(uuid.uuid4());registry=self.root/'r.json';app=App(load_config(self.root),self.root)
        session={'id':sid,'registry':str(registry)}
        registry.write_text(json.dumps({'sessionId':sid,'pid':os.getpid(),'status':'busy'}));self.assertEqual(app.claude_activity(session),'working')
        registry.write_text(json.dumps({'sessionId':sid,'pid':os.getpid(),'status':'idle'}));self.assertEqual(app.claude_activity(session),'idle')
        (self.root/'activity').mkdir(exist_ok=True);note=self.root/'activity'/(sid+'.json');note.write_text(json.dumps({'state':'working','updatedAt':time.time()}))
        registry.write_text(json.dumps({'sessionId':sid,'pid':os.getpid(),'status':'waiting'}));self.assertEqual(app.claude_activity(session),'unknown') # not the older note
        note.unlink()
        registry.write_text(json.dumps({'sessionId':'other','pid':os.getpid(),'status':'busy'}));self.assertEqual(app.claude_activity(session),'unknown')


class PairingTests(Temp):
    def test_regular_use_extends_trust_but_absence_and_revocation_end_it(self):
        now=[1_000_000.0];pairing=PairingAuthority(self.root,clock=lambda:now[0]);token=pairing.redeem(pairing.invite()['code'],'phone')['token']
        for _ in range(4):now[0]+=60*86400;self.assertTrue(pairing.verify(token,'phone'))
        now[0]+=91*86400;self.assertFalse(pairing.verify(token,'phone'))
        token=pairing.redeem(pairing.invite()['code'],'phone')['token'];pairing.revoke('phone');self.assertFalse(pairing.verify(token,'phone'))


class QRTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform=='darwin','Drawn by macOS')
    def test_mac_draws_a_scannable_size_with_finder_squares(self):
        svg=qr_svg('zcoder-pair:https://192.168.1.4:47932#code=AB2CD3&fp='+'p'*43)
        self.assertTrue(all(corner in svg for corner in ('M4 4h1','M10 4h1','M4 10h1')))


class AddressTests(Temp):
    def test_only_private_addresses_are_reachable(self):
        self.assertTrue(all(map(reachable,('192.168.1.4','10.0.0.2','100.80.1.2','127.0.0.1'))))
        self.assertFalse(any(map(reachable,('8.8.8.8','100.128.0.1','169.254.1.1','example.com','::1'))))

    def test_host_must_be_the_address_the_request_arrived_on(self):
        app=App(load_config(self.root),self.root);server=ThreadingHTTPServer(('127.0.0.1',0),handler(app,set()))
        threading.Thread(target=server.serve_forever,daemon=True).start();port=server.server_port
        def status(host):
            client=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
            try:client.request('GET','/api/health',headers={'Host':host,'Authorization':'Bearer '+app.config['token']});return client.getresponse().status
            finally:client.close()
        try:
            self.assertEqual(status(f'127.0.0.1:{port}'),200)
            for host in (f'evil.example:{port}',f'192.168.1.9:{port}','127.0.0.1:1','127.0.0.1'):self.assertEqual(status(host),403)
        finally:server.shutdown();server.server_close()


class EncryptionTests(Temp):
    def test_phones_get_the_pinned_certificate_and_a_silent_client_blocks_nobody(self):
        certificate,key,fingerprint=identity(self.root);self.assertEqual(identity(self.root)[2],fingerprint);self.assertEqual(key.stat().st_mode&0o777,0o600)
        self.assertLess(len(ssl.PEM_cert_to_DER_cert(certificate.read_text())),450)  # A named curve; phones refuse the long form.
        app=App(load_config(self.root),self.root);server=SecureServer(('127.0.0.1',0),handler(app,set(),(1,fingerprint)),certificate,key)
        threading.Thread(target=server.serve_forever,daemon=True).start();port=server.server_port
        try:
            silent=socket.create_connection(('127.0.0.1',port))
            context=ssl.create_default_context();context.check_hostname=False;context.verify_mode=ssl.CERT_NONE
            client=http.client.HTTPSConnection('127.0.0.1',port,timeout=3,context=context);client.connect()
            self.assertEqual(base64.urlsafe_b64encode(hashlib.sha256(client.sock.getpeercert(True)).digest()).decode().rstrip('='),fingerprint)
            client.request('POST','/api/pairing/invite','{}',{'Authorization':'Bearer '+app.config['token'],'Content-Type':'application/json'});invite=json.loads(client.getresponse().read())
            self.assertRegex(invite['qrPayload'],r'^zcoder-pair:https://[\d.]+:1#code=[A-Z2-9]{6}&fp='+fingerprint+'$');self.assertTrue(invite['link'].endswith('&fp='+fingerprint))
            plain=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
            with self.assertRaises((OSError,http.client.HTTPException)):plain.request('GET','/api/health');plain.getresponse()
            silent.close();client.close();plain.close()
        finally:server.shutdown();server.server_close()


class VersionTests(unittest.TestCase):
    def test_companion_and_apps_share_one_version(self):
        self.assertIn('versionName='+companion.VERSION+'\n',(Path(__file__).parent.parent/'mobile/version.properties').read_text())
