"""Read-only, bounded background Codex thread-cost cache; no thread is resumed."""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import threading
import time
from companion.account_usage import CodexUsageReader
from companion.usage import _number


def normalize(value):
    if not isinstance(value,dict):return None
    usd=_number(value.get('estimatedUsageUsdMicros'));credits=_number(value.get('estimatedUsageCreditsMicros'))
    native=_number(value.get('nativeUsageUsdMicros'))
    if usd is None and credits is None and native is None:return None
    return {'amount':usd/1e6 if usd is not None else None,'currency':'USD','measurement':'provider_estimate',
            'label':'Provider-estimated usage cost','observedAt':datetime.now(timezone.utc).isoformat(),
            'estimatedCredits':credits/1e6 if credits is not None else None,'nativeUsageUSD':native/1e6 if native is not None else None,
            'coverage':"Codex's read-only estimate for this original thread; not a subscription invoice."+(' Estimated credits: '+f'{credits/1e6:g}.' if credits is not None else '')}


class ThreadCostCache:
    def __init__(self,directory,binary):
        self.root=Path(directory)/'chat-costs';self.root.mkdir(exist_ok=True,mode=0o700)
        self.binary=binary;self.lock=threading.Lock();self.active=set();self.attempts={};self.closed=False
    def close(self):self.closed=True
    def get(self,sid):
        path=self.root/(hashlib.sha256(sid.encode()).hexdigest()+'.json');record=None
        try:record=json.loads(path.read_text())
        except (OSError,ValueError):pass
        if not isinstance(record,dict):record=None
        now=time.time()
        with self.lock:
            last=self.attempts.get(sid,0)
            if self.binary and not self.closed and sid not in self.active and len(self.active)<2 and now-last>60:
                self.active.add(sid);self.attempts[sid]=now
                if len(self.attempts)>200:self.attempts=dict(sorted(self.attempts.items(),key=lambda item:item[1])[-200:])
                threading.Thread(target=self.refresh,args=(sid,path),daemon=True,name='zcoder-thread-usage').start()
        if record:
            age=now-record.get('updatedAt',0);cost=record.get('cost')
            if cost and (age>300 or age< -60):cost={**cost,'measurement':'stale_provider_estimate','coverage':cost['coverage']+' Stale cached estimate.'}
            return cost
        return None
    def refresh(self,sid,path):
        try:
            cost=normalize(CodexUsageReader(self.binary).thread_usage(sid))
            if self.closed:return
            data={'updatedAt':time.time(),'cost':cost}
            temporary=path.with_suffix('.tmp');fd=os.open(temporary,os.O_CREAT|os.O_TRUNC|os.O_WRONLY,0o600)
            with os.fdopen(fd,'w') as handle:json.dump(data,handle)
            temporary.replace(path)
        except (OSError,ValueError,RuntimeError,TimeoutError):pass
        finally:
            with self.lock:self.active.discard(sid)
