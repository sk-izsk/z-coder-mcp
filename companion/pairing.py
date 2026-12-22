"""Single-use short-code enrollment, separate from persistent device trust.

Local test transport is HTTP on a trusted LAN. Production requires TLS or a private
VPN; short-code entropy is supplemented by expiry, global throttling and one use.
"""
from contextlib import closing
import hashlib
import hmac
from pathlib import Path
import secrets
import sqlite3
import subprocess
import threading
import time

ALPHABET='ABCDEFGHJKLMNPQRSTUVWXYZ23456789'

class PairingError(ValueError):pass

class PairingAuthority:
    def __init__(self,directory,clock=time.time):
        self.root=Path(directory);self.path=self.root/'pairing.sqlite';self.clock=clock;self.lock=threading.RLock()
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS invites(digest TEXT PRIMARY KEY,expires REAL,used INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS attempts(moment REAL);
                CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,name TEXT,token TEXT UNIQUE,created REAL,expires REAL,revoked INTEGER DEFAULT 0);''')
        self.path.chmod(0o600)
    def db(self):return closing(sqlite3.connect(self.path,timeout=10))
    def invite(self):
        code=''.join(secrets.choice(ALPHABET) for _ in range(6))
        while not any(c.isdigit() for c in code) or not any(c.isalpha() for c in code):code=''.join(secrets.choice(ALPHABET) for _ in range(6))
        expires=self.clock()+300
        with self.lock,self.db() as db:
            db.execute('DELETE FROM invites');db.execute('INSERT INTO invites VALUES(?,?,0)',(hashlib.sha256(code.encode()).hexdigest(),expires));db.commit()
        return {'code':code,'expiresAt':expires,'ttlSeconds':300}
    def redeem(self,code,device,name='Mobile device'):
        if not isinstance(code,str) or not isinstance(device,str) or not 1<=len(device)<=128 or not all(c.isalnum() or c in '_-' for c in device):raise PairingError('Invalid pairing request')
        normalized=code.strip().upper().replace(' ','').replace('-','')
        with self.lock,self.db() as db:
            now=self.clock();db.execute('DELETE FROM attempts WHERE moment<?',(now-300,))
            if db.execute('SELECT COUNT(*) FROM attempts').fetchone()[0]>=10:raise PairingError('Too many attempts. Wait five minutes, then generate a new code on the computer.')
            db.execute('INSERT INTO attempts VALUES(?)',(now,));db.commit()
            digest=hashlib.sha256(normalized.encode()).hexdigest()
            row=db.execute('SELECT expires,used FROM invites WHERE digest=?',(digest,)).fetchone()
            if not row or row[0]<=now or row[1]:raise PairingError('Code expired, already used, or incorrect. Generate a new code on the computer.')
            token=secrets.token_urlsafe(32)
            db.execute('UPDATE invites SET used=1 WHERE digest=?',(digest,))
            # New enrollment rotates this device's old credential, leaving other devices intact.
            db.execute('INSERT OR REPLACE INTO devices VALUES(?,?,?,?,?,0)',(device,str(name)[:100],hashlib.sha256(token.encode()).hexdigest(),now,now+90*86400));db.commit()
        return {'token':token,'expiresAt':now+90*86400,'deviceId':device}
    def verify(self,token,device):
        with self.db() as db:
            row=db.execute('SELECT expires,revoked FROM devices WHERE id=? AND token=?',(device,hashlib.sha256(token.encode()).hexdigest())).fetchone()
            now=self.clock();valid=bool(row and not row[1] and row[0]>now)
            # A device in regular use never has to pair again; one unused for 90 days does.
            if valid and row[0]<now+89*86400:db.execute('UPDATE devices SET expires=? WHERE id=? AND revoked=0',(now+90*86400,device));db.commit()
        return valid
    def devices(self):
        with self.db() as db:return [{'id':r[0],'name':r[1],'createdAt':r[2],'expiresAt':r[3],'revoked':bool(r[4])} for r in db.execute('SELECT id,name,created,expires,revoked FROM devices')]
    def revoke(self,device):
        with self.lock,self.db() as db:db.execute('UPDATE devices SET revoked=1 WHERE id=?',(device,));db.commit()


# macOS draws the code itself, so pairing needs no extra package.
QR_SCRIPT="""ObjC.import('AppKit');ObjC.import('CoreImage');
const data=$.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile;
const filter=$.CIFilter.filterWithName('CIQRCodeGenerator');filter.setValueForKey(data,'inputMessage');filter.setValueForKey('M','inputCorrectionLevel');
const image=$.NSBitmapImageRep.alloc.initWithCIImage(filter.outputImage);const rows=[];
for(let y=0;y<image.pixelsHigh;y++){let row='';for(let x=0;x<image.pixelsWide;x++)row+=image.colorAtXY(x,y).redComponent<0.5?'1':'0';rows.push(row)}
rows.join(' ')"""


def qr_svg(value):
    """None when this computer cannot draw one; the typed code always works."""
    try:result=subprocess.run(['/usr/bin/osascript','-l','JavaScript','-e',QR_SCRIPT],input=value,capture_output=True,text=True,timeout=10)
    except (OSError,subprocess.TimeoutExpired):return None
    matrix=result.stdout.split()
    if result.returncode or len(matrix)<21:return None
    size=len(matrix)+6  # Readers need a quiet margin around the code.
    blocks=''.join(f'M{x+3} {y+3}h1v1h-1z' for y,row in enumerate(matrix) for x,cell in enumerate(row) if cell=='1')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}"><path fill="white" d="M0 0h{size}v{size}H0z"/><path fill="black" d="{blocks}"/></svg>'
