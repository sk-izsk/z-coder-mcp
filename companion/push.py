"""Optional minimal-content FCM/APNs delivery. Chat bodies and provider credentials never leave the computer."""
from contextlib import closing
import argparse
import base64
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

TOKEN_URL='https://oauth2.googleapis.com/token'
PACKAGE='com.izsk.zcoder'


class Unregistered(Exception):
    """The app was removed or its token replaced; it registers again when opened."""


class PushDelivery:
    def __init__(self,directory,computer_id):
        self.path=Path(directory)/'push.sqlite';self.computer=computer_id;self.token=('',0)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,platform TEXT,token TEXT,cursor INTEGER,failures INTEGER DEFAULT 0,next_attempt REAL DEFAULT 0)');db.commit()
        self.path.chmod(0o600)
    def db(self):return closing(sqlite3.connect(self.path,timeout=10))
    def configuration(self):
        settings=self.firebase();public={k:settings[k] for k in ('projectId','applicationId','apiKey','senderId')} if settings else None
        return {'android':{'configured':bool(public),'firebase':public},
                'ios':{'configured':all(os.environ.get(n) for n in ('APNS_KEY_ID','APNS_TEAM_ID','APNS_AUTH_KEY','APNS_TOPIC'))},
                'privacy':'Push contains a generic activity notice and routing IDs; conversation text stays on your computer.'}
    def register(self,device,platform,token,cursor):
        if platform not in ('android','ios') or not isinstance(token,str) or not 16<=len(token)<=4096:raise ValueError('Invalid push registration')
        with self.db() as db:
            db.execute('INSERT INTO devices(id,platform,token,cursor) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET platform=excluded.platform,token=excluded.token,failures=0,next_attempt=0',(device,platform,token,cursor));db.commit()
    def flush(self,events,pairing,wanted=lambda device,event:True):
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
                    if wanted(device,event) and newest.get((event.get('sessionKey'),event['kind']),event['sequence'])==event['sequence']:
                        data={'computer':self.computer,'session':event.get('sessionKey',''),'sequence':str(event['sequence']),'kind':event['kind']}
                        if platform=='android':self.fcm(token,data)
                        else:self.apns(token,data)
                    with self.db() as db:db.execute('UPDATE devices SET cursor=?,failures=0,next_attempt=0 WHERE id=?',(event['sequence'],device));db.commit()
            except Unregistered:
                with self.db() as db:db.execute('DELETE FROM devices WHERE id=?',(device,));db.commit()
            except Exception:
                with self.db() as db:db.execute('UPDATE devices SET failures=?,next_attempt=? WHERE id=?',(failures+1,time.time()+min(3600,15*2**min(failures,8)),device));db.commit()
    def fcm(self,token,data):
        body={'message':{'token':token,'data':data,'android':{'priority':'high','ttl':'300s','collapse_key':(data['kind']+':'+(data['session'] if data['kind']=='message' else data['sequence']))[:64]}}}
        request=urllib.request.Request(f"https://fcm.googleapis.com/v1/projects/{self.firebase()['projectId']}/messages:send",data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+self.google_token(),'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(request,timeout=15) as response:response.read(65536)
        except urllib.error.HTTPError as error:
            if error.code==404:raise Unregistered() from error
            raise
    def firebase(self):
        try:return json.loads((self.path.parent/'firebase.json').read_text())
        except (OSError,ValueError):return None
    def google_token(self):
        """An hour-long access token, signed for with the service account key kept on this computer."""
        if self.token[1]>time.time():return self.token[0]
        now=int(time.time())
        part=lambda value:base64.urlsafe_b64encode(value).rstrip(b'=')
        claim=part(b'{"alg":"RS256","typ":"JWT"}')+b'.'+part(json.dumps({'iss':self.firebase()['clientEmail'],'scope':'https://www.googleapis.com/auth/firebase.messaging','aud':TOKEN_URL,'iat':now,'exp':now+3600}).encode())
        signed=subprocess.run(['/usr/bin/openssl','dgst','-sha256','-sign',str(self.path.parent/'firebase-key.pem')],input=claim,capture_output=True,timeout=10,check=True).stdout
        form=urllib.parse.urlencode({'grant_type':'urn:ietf:params:oauth:grant-type:jwt-bearer','assertion':(claim+b'.'+part(signed)).decode()}).encode()
        with urllib.request.urlopen(urllib.request.Request(TOKEN_URL,data=form),timeout=15) as response:answer=json.loads(response.read(65536))
        self.token=(answer['access_token'],now+min(3000,answer.get('expires_in',3600)-300))
        return self.token[0]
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


def setup(directory,services,account):
    """Keep what push needs from the two files Firebase provides. The key never leaves this computer."""
    from companion.question_bridge import save
    services,account=json.loads(Path(services).read_text()),json.loads(Path(account).read_text())
    if 'private_key' in services and 'project_info' in account:services,account=account,services
    client=next((c for c in services.get('client',[]) if c['client_info']['android_client_info']['package_name']==PACKAGE),None)
    if not client:raise ValueError(f'google-services.json has no Android app named {PACKAGE}. Add one in Firebase and download it again.')
    project=services['project_info']
    if account.get('type')!='service_account' or account.get('project_id')!=project['project_id']:raise ValueError('The service account key belongs to a different Firebase project.')
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True,mode=0o700);key=directory/'firebase-key.pem'
    key.unlink(missing_ok=True)
    with os.fdopen(os.open(key,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as handle:handle.write(account['private_key'])
    save(directory/'firebase.json',{'projectId':project['project_id'],'senderId':project['project_number'],'applicationId':client['client_info']['mobilesdk_app_id'],
        'apiKey':client['api_key'][0]['current_key'],'clientEmail':account['client_email']})


if __name__=='__main__':
    from companion.paths import state_directory
    parser=argparse.ArgumentParser(description='Turn on instant Android alerts with your own Firebase project.')
    parser.add_argument('services',help='google-services.json');parser.add_argument('account',help='Service account key (JSON)');args=parser.parse_args()
    try:
        setup(state_directory(),args.services,args.account)
        PushDelivery(state_directory(),'setup').google_token()
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as error:raise SystemExit(f'Push is not ready: {error}')
    print('Push is ready and Google accepted the key. Open Z Coder on the phone once to register it. You can delete both downloaded files.')
