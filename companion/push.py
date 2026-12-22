"""Optional minimal-content FCM/APNs delivery. Chat bodies and provider credentials never leave the computer."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import time
import urllib.request

class PushDelivery:
    def __init__(self,directory,computer_id):
        self.path=Path(directory)/'push.sqlite';self.computer=computer_id
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,platform TEXT,token TEXT,cursor INTEGER,failures INTEGER DEFAULT 0,next_attempt REAL DEFAULT 0)');db.commit()
        self.path.chmod(0o600)
    def db(self):return closing(sqlite3.connect(self.path,timeout=10))
    def configuration(self):
        names={'projectId':'ZCODER_FIREBASE_PROJECT_ID','applicationId':'ZCODER_FIREBASE_APP_ID','apiKey':'ZCODER_FIREBASE_API_KEY','senderId':'ZCODER_FIREBASE_SENDER_ID'}
        firebase={key:os.environ.get(value,'') for key,value in names.items()}
        configured=all(firebase.values()) and bool(os.environ.get('GOOGLE_APPLICATION_CREDENTIALS'))
        return {'android':{'configured':configured,'firebase':firebase if configured else None},
                'ios':{'configured':all(os.environ.get(n) for n in ('APNS_KEY_ID','APNS_TEAM_ID','APNS_AUTH_KEY','APNS_TOPIC'))},
                'privacy':'Push contains a generic activity notice and routing IDs; conversation text stays on your computer.'}
    def register(self,device,platform,token,cursor):
        if platform not in ('android','ios') or not isinstance(token,str) or not 16<=len(token)<=4096:raise ValueError('Invalid push registration')
        with self.db() as db:
            db.execute('INSERT INTO devices(id,platform,token,cursor) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET platform=excluded.platform,token=excluded.token,failures=0,next_attempt=0',(device,platform,token,cursor));db.commit()
    def flush(self,events,pairing):
        with self.db() as db:rows=db.execute('SELECT id,platform,token,cursor,failures,next_attempt FROM devices').fetchall()
        live={d['id'] for d in pairing.devices() if not d['revoked'] and d['expiresAt']>time.time()}
        for device,platform,token,cursor,failures,next_attempt in rows:
            if device not in live or next_attempt>time.time():continue
            page=events.page(cursor,20)
            if not page['events']:continue
            # Several new messages in one chat are one alert; a question is never folded into another event.
            newest={(e.get('sessionKey'),e['kind']):e['sequence'] for e in page['events'] if e['kind']=='message'}
            try:
                for event in page['events']:
                    if newest.get((event.get('sessionKey'),event['kind']),event['sequence'])==event['sequence']:
                        data={'computer':self.computer,'session':event.get('sessionKey',''),'sequence':str(event['sequence']),'kind':event['kind']}
                        if platform=='android':self.fcm(token,data)
                        else:self.apns(token,data)
                    with self.db() as db:db.execute('UPDATE devices SET cursor=?,failures=0,next_attempt=0 WHERE id=?',(event['sequence'],device));db.commit()
            except Exception:
                with self.db() as db:db.execute('UPDATE devices SET failures=?,next_attempt=? WHERE id=?',(failures+1,time.time()+min(3600,15*2**min(failures,8)),device));db.commit()
    def fcm(self,token,data):
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request
        credentials=service_account.Credentials.from_service_account_file(os.environ['GOOGLE_APPLICATION_CREDENTIALS'],scopes=['https://www.googleapis.com/auth/firebase.messaging'])
        credentials.refresh(Request())
        project=os.environ['ZCODER_FIREBASE_PROJECT_ID']
        body={'message':{'token':token,'data':data,'android':{'priority':'high','ttl':'300s','collapse_key':(data['kind']+':'+(data['session'] if data['kind']=='message' else data['sequence']))[:64]}}}
        request=urllib.request.Request(f'https://fcm.googleapis.com/v1/projects/{project}/messages:send',data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+credentials.token,'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=15) as response:response.read(65536)
    def apns(self,token,data):
        import httpx
        import jwt
        key=Path(os.environ['APNS_AUTH_KEY']).read_text()
        auth=jwt.encode({'iss':os.environ['APNS_TEAM_ID'],'iat':int(time.time())},key,algorithm='ES256',headers={'kid':os.environ['APNS_KEY_ID']})
        domain='api.sandbox.push.apple.com' if os.environ.get('APNS_SANDBOX')=='1' else 'api.push.apple.com'
        body={**data,'aps':{'thread-id':self.computer+':'+data.get('session',''),'category':'chat' if data.get('kind')=='message' else 'activity','alert':{'title':'Z Coder','body':'New activity on your computer'},'sound':'default','mutable-content':1}}
        with httpx.Client(http2=True,timeout=15) as client:
            response=client.post(f'https://{domain}/3/device/{token}',json=body,headers={'authorization':'bearer '+auth,'apns-topic':os.environ['APNS_TOPIC'],'apns-push-type':'alert','apns-priority':'10','apns-expiration':str(int(time.time())+300)})
            response.raise_for_status()
