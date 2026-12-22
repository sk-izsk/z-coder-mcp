import base64
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
import urllib.error
import urllib.parse
import uuid

from companion import alerts
from companion.catalog import Catalog,Source
from companion.events import EventStore
from companion.pairing import PairingAuthority
from companion.push import PushDelivery,setup
from tests.test_dependable import Temp

at=lambda text:datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp()


class SettingsTests(Temp):
    def test_changes_are_checked_and_kept_per_device(self):
        events=EventStore(self.root);self.assertFalse(events.alerts('phone')['messages'])
        events.alerts('phone',{'messages':True,'quietFrom':'23:30','timezone':'Asia/Karachi'})
        self.assertTrue(events.alerts('phone')['messages']);self.assertFalse(events.alerts('tablet')['messages'])
        for bad in ({},{'x':True},{'messages':1},{'quietFrom':'24:00'},{'timezone':'Mars/Base'},{'timezone':'../../etc/passwd'}):
            with self.subTest(bad),self.assertRaises(ValueError):events.alerts('phone',bad)
    def test_quiet_hours_cross_midnight_in_the_phones_timezone(self):
        settings={**alerts.DEFAULTS,'quiet':True,'timezone':'Asia/Karachi'}  # UTC+5
        self.assertTrue(alerts.quiet(settings,at('2026-01-01T18:00')));self.assertFalse(alerts.quiet(settings,at('2026-01-01T16:59')));self.assertFalse(alerts.quiet(settings,at('2026-01-01T03:00')))
        self.assertFalse(alerts.wanted(settings,{'kind':'question'},now=at('2026-01-01T18:00')))
    def test_types_and_mute(self):
        want=lambda kind,muted=():alerts.wanted(alerts.DEFAULTS,{'kind':kind,'sessionKey':'claude:a'},muted)
        self.assertTrue(want('approval'));self.assertTrue(want('quota_low'));self.assertFalse(want('message'));self.assertFalse(want('question',{'claude:a'}))
    def test_quota_low_fires_once_per_level(self):
        events=EventStore(self.root)
        def usage(used):events.usage({'accounts':[{'provider':'claude','label':'Claude','windows':[{'id':'w','label':'Weekly window','usedPercent':used,'resetsAt':'2099-01-01T00:00:00Z'}]}]})
        for used in (70,81,83,96,97):usage(used)
        self.assertEqual([e['body'] for e in events.page(0)['events']],['19% left.','4% left.'])


class PushSetupTests(Temp):
    def files(self,**changes):
        key=self.root/'k.pem';subprocess.run(['/usr/bin/openssl','genrsa','-out',str(key),'2048'],check=True,capture_output=True)
        services={'project_info':{'project_id':'p','project_number':'12'},'client':[{'client_info':{'mobilesdk_app_id':'1:12:android:ab','android_client_info':{'package_name':changes.get('package','com.izsk.zcoder')}},'api_key':[{'current_key':'public'}]}]}
        account={'type':'service_account','project_id':changes.get('project','p'),'client_email':'push@p.example','private_key':key.read_text()}
        a,b=self.root/'a.json',self.root/'b.json';a.write_text(json.dumps(services));b.write_text(json.dumps(account));return key,a,b
    def test_wrong_project_or_app_is_refused(self):
        for change in ({'package':'other'},{'project':'q'}):
            _,a,b=self.files(**change)
            with self.assertRaises(ValueError):setup(self.root/'state',a,b)
        self.assertFalse((self.root/'state').exists())
    def test_signed_request_generic_payload_and_dead_token(self):
        key,a,b=self.files();state=self.root/'state';setup(state,b,a)  # Either order works.
        self.assertEqual((state/'firebase-key.pem').stat().st_mode&0o777,0o600)
        push=PushDelivery(state,'mac');self.assertNotIn('push@p.example',json.dumps(push.configuration()));self.assertTrue(push.configuration()['android']['configured'])
        events=EventStore(state);pairing=PairingAuthority(state);pairing.redeem(pairing.invite()['code'],'phone');push.register('phone','android','t'*32,0)
        events.append('q','question',{'title':'Secret plan','sessionKey':'claude:a'});events.append('m','finished',{'title':'Secret','sessionKey':'claude:a'})
        calls=[]
        class Response:
            def __init__(self,body):self.body=body
            def read(self,*_):return self.body
            def __enter__(self):return self
            def __exit__(self,*_):pass
        def urlopen(request,timeout):
            calls.append(request)
            if 'oauth2' in request.full_url:return Response(b'{"access_token":"T","expires_in":3600}')
            if len(calls)==3:raise urllib.error.HTTPError(request.full_url,404,'gone',{},None)
            return Response(b'{}')
        with patch('urllib.request.urlopen',urlopen):push.flush(events,pairing)
        self.assertEqual(len(calls),3)  # One token, reused for both sends.
        head,claim,signature=urllib.parse.parse_qs(calls[0].data.decode())['assertion'][0].split('.');raw=lambda s:base64.urlsafe_b64decode(s+'='*(-len(s)%4))
        (self.root/'sig').write_bytes(raw(signature));subprocess.run(['/usr/bin/openssl','rsa','-in',str(key),'-pubout','-out',str(self.root/'pub')],check=True,capture_output=True)
        subprocess.run(['/usr/bin/openssl','dgst','-sha256','-verify',str(self.root/'pub'),'-signature',str(self.root/'sig')],input=f'{head}.{claim}'.encode(),check=True,capture_output=True)
        self.assertEqual(json.loads(raw(claim))['iss'],'push@p.example');self.assertNotIn(b'Secret',calls[1].data)
        with push.db() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM devices').fetchone()[0],0)


class ChatPreferenceTests(Temp):
    def test_pin_rename_mute_and_paging(self):
        catalog=Catalog(self.root/'c.sqlite','mac');ids=[str(uuid.uuid4()) for _ in range(5)]
        for n,sid in enumerate(ids):
            path=self.root/f'{sid}.jsonl';path.write_text(json.dumps({'type':'user','sessionId':sid,'message':{'role':'user','content':f'Chat {n}'}})+'\n');import os;os.utime(path,(1000+n,)*2)
            catalog.ingest(Source('claude',sid,path,'/code/shop',f'Chat {n}'))
        catalog.prefs('claude',ids[0],{'pinned':True,'title':'  Payment   work '});catalog.prefs('claude',ids[1],{'muted':True})
        seen=[];cursor=None
        while True:
            rows,cursor=catalog.list(before=cursor,limit=2);seen+=[r['title'] for r in rows]
            if not cursor:break
        self.assertEqual(seen,['Payment work','Chat 4','Chat 3','Chat 2','Chat 1'])
        self.assertEqual([r['title'] for r in catalog.list('payment')[0]],['Payment work']);self.assertEqual(len(catalog.list('chat shop')[0]),5)
        self.assertEqual(catalog.muted(),{'claude:'+ids[1]});self.assertEqual(catalog.session('claude',ids[0])['title'],'Payment work')
        catalog.prefs('claude',ids[0],{'title':''});self.assertEqual(catalog.session('claude',ids[0])['title'],'Chat 0')
        for bad in ({},{'pinned':1},{'title':'x'*121},{'hidden':True}):
            with self.assertRaises(ValueError):catalog.prefs('claude',ids[0],bad)
