"""Restart-safe, bounded chunk uploads to a private companion-owned directory."""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
import uuid

MAX_FILE=100*1024*1024
MAX_TOTAL=500*1024*1024
CHUNK=256*1024

class AttachmentStore:
    def __init__(self,directory):
        self.root=Path(directory)/'attachments';self.root.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.database=self.root/'uploads.sqlite';self.lock=threading.RLock()
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS uploads(id TEXT PRIMARY KEY,session TEXT,name TEXT,size INTEGER,sha TEXT,offset INTEGER,status TEXT,created REAL)');db.commit()
        self.database.chmod(0o600)
    def db(self):return closing(sqlite3.connect(self.database,timeout=10))
    def get(self,identifier,session):
        with self.db() as db:
            db.row_factory=sqlite3.Row;row=db.execute('SELECT * FROM uploads WHERE id=? AND session=?',(str(identifier).lower(),session)).fetchone()
        if not row:raise ValueError('Attachment unavailable')
        return dict(row)
    def create(self,identifier,session,name,size,sha):
        identifier=str(uuid.UUID(identifier))
        if not isinstance(name,str) or not 1<=len(name)<=255:raise ValueError('Invalid filename')
        name=re.sub(r'[\x00-\x1f\x7f/\\]','_',name).strip() or 'attachment'
        if isinstance(size,bool) or not isinstance(size,int) or not 0<=size<=MAX_FILE:raise ValueError('Files must be 100 MB or smaller')
        if not isinstance(sha,str) or not re.fullmatch('[0-9a-f]{64}',sha):raise ValueError('Expected SHA-256 checksum')
        with self.lock,self.db() as db:
            old=db.execute('SELECT session,name,size,sha FROM uploads WHERE id=?',(identifier,)).fetchone()
            if old:
                if old!=(session,name,size,sha):raise ValueError('Upload ID belongs to another file')
            else:
                total=db.execute('SELECT COALESCE(SUM(size),0) FROM uploads').fetchone()[0]
                if total+size>MAX_TOTAL:raise ValueError('Attachment storage is full. Remove unused files first.')
                path=self.root/identifier
                try:
                    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
                except FileExistsError:
                    # Recover a crash after empty-file creation but before the DB insert.
                    if path.is_symlink() or not path.is_file() or path.stat().st_size!=0:raise ValueError('Conflicting orphan upload file')
                db.execute('INSERT INTO uploads VALUES(?,?,?,?,?,0,?,?)',(identifier,session,name,size,sha,'uploading',time.time()));db.commit()
        return self.get(identifier,session)
    def chunk(self,identifier,session,offset,data):
        if isinstance(offset,bool) or not isinstance(offset,int) or offset<0 or not isinstance(data,bytes) or not 0<len(data)<=CHUNK:raise ValueError('Invalid upload chunk')
        with self.lock:
            row=self.get(identifier,session);path=self.root/row['id']
            if offset+len(data)>row['size']:raise ValueError('Chunk exceeds declared size')
            if offset>row['offset']:raise ValueError('Upload gap; resume at the confirmed offset')
            with path.open('r+b') as file:
                if offset<row['offset']:
                    file.seek(offset)
                    if offset+len(data)>row['offset'] or file.read(len(data))!=data:raise ValueError('Conflicting retried chunk')
                    return row
                file.seek(offset);file.write(data);file.flush();os.fsync(file.fileno())
            with self.db() as db:db.execute('UPDATE uploads SET offset=? WHERE id=?',(offset+len(data),row['id']));db.commit()
            return self.get(identifier,session)
    def finish(self,identifier,session):
        with self.lock:
            row=self.get(identifier,session);path=self.root/row['id']
            if row['offset']!=row['size']:raise ValueError('Upload is incomplete')
            with path.open('rb') as file:digest=hashlib.file_digest(file,'sha256').hexdigest()
            if digest!=row['sha']:raise ValueError('File checksum mismatch')
            with self.db() as db:db.execute('UPDATE uploads SET status=? WHERE id=?',('ready',row['id']));db.commit()
            return self.get(identifier,session)
    def ready(self,session):
        with self.db() as db:return [r[0] for r in db.execute("SELECT id FROM uploads WHERE session=? AND status='ready'",(session,))]
    def references(self,session,identifiers):
        if not isinstance(identifiers,list) or len(identifiers)>10 or len(set(identifiers))!=len(identifiers):raise ValueError('Choose at most ten attachments')
        lines=[]
        for identifier in identifiers:
            row=self.get(identifier,session)
            if row['status']!='ready':raise ValueError('Finish uploading before sending')
            path=(self.root/row['id']).resolve()
            if path.parent!=self.root.resolve() or not path.is_file() or path.is_symlink():raise ValueError('Attachment file unavailable')
            lines.append(f'{row["name"]} ({row["size"]} bytes): {path}')
        return lines
    def remove(self,identifier,session):
        with self.lock:
            row=self.get(identifier,session)
            (self.root/row['id']).unlink(missing_ok=True)
            with self.db() as db:db.execute('DELETE FROM uploads WHERE id=?',(row['id'],));db.commit()
