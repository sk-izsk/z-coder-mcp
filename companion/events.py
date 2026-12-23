"""Durable, deduplicated events. Reset recovery is observed, never inferred from a timer."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import threading
import time

from companion.alerts import DEFAULTS, changed
from companion.telemetry import tokens, week


def stamp(value):
    try:
        date = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return date.timestamp() if date.tzinfo else None
    except (ValueError, TypeError, AttributeError): return None


class EventStore:
    def __init__(self, directory):
        self.path = Path(directory) / 'events.sqlite'; self.lock = threading.RLock()
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS events(sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                identity TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS observations(identity TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS dismissed(device TEXT NOT NULL, sequence INTEGER NOT NULL, PRIMARY KEY(device,sequence));
                CREATE TABLE IF NOT EXISTS alerts(device TEXT PRIMARY KEY, payload TEXT NOT NULL);''')
        self.path.chmod(0o600)

    def db(self):
        return closing(sqlite3.connect(self.path, timeout=10))

    def append(self, identity, kind, payload):
        with self.lock, self.db() as db:
            db.execute('INSERT OR IGNORE INTO events(identity,kind,payload,created) VALUES(?,?,?,?)',
                       (identity, kind, json.dumps(payload), time.time()))
            db.commit()

    def observe(self, key, value):
        with self.lock, self.db() as db:
            old = db.execute('SELECT value FROM observations WHERE identity=?', (key,)).fetchone()
            db.execute('INSERT OR REPLACE INTO observations VALUES(?,?)', (key, json.dumps(value)))
            db.commit()
            return json.loads(old[0]) if old else None

    def page(self, after=None, limit=100):
        if after is not None and (isinstance(after, bool) or not isinstance(after, int) or after < 0):
            raise ValueError('Invalid event cursor')
        with self.db() as db:
            latest = db.execute('SELECT COALESCE(MAX(sequence),0) FROM events').fetchone()[0]
            if after is None: return {'events': [], 'cursor': latest, 'hasMore': False}
            rows = db.execute('SELECT sequence,kind,payload,created FROM events WHERE sequence>? ORDER BY sequence LIMIT ?', (after, limit+1)).fetchall()
        events = [{**json.loads(r[2]), 'sequence': r[0], 'kind': r[1], 'createdAt': r[3]} for r in rows[:limit]]
        return {'events': events, 'cursor': events[-1]['sequence'] if events else max(after, latest), 'hasMore': len(rows)>limit}

    def recent(self, device, kinds, since):
        """The newest such event of each chat that this device has not cleared."""
        with self.db() as db:
            rows = db.execute('SELECT sequence,kind,payload,created FROM events WHERE created>? AND kind IN (' + ','.join('?' for _ in kinds) + ') AND sequence NOT IN (SELECT sequence FROM dismissed WHERE device=?) ORDER BY sequence DESC', (since, *kinds, device)).fetchall()
        newest = {}
        for sequence, kind, payload, created in rows:
            event = {**json.loads(payload), 'sequence': sequence, 'kind': kind, 'createdAt': created}
            newest.setdefault(event.get('sessionKey'), event)
        return list(newest.values())

    def count(self, kind, since):
        with self.db() as db: return db.execute('SELECT COUNT(*) FROM events WHERE kind=? AND created>?', (kind, since)).fetchone()[0]

    def dismiss(self, device, sequences):
        if not isinstance(sequences, list) or len(sequences) > 500 or any(isinstance(s, bool) or not isinstance(s, int) for s in sequences):
            raise ValueError('Invalid inbox items')
        with self.lock, self.db() as db:
            db.executemany('INSERT OR IGNORE INTO dismissed VALUES(?,?)', [(device, s) for s in sequences]); db.commit()

    def alerts(self, device, changes=None):
        """This device's alert settings, after any changes."""
        with self.lock, self.db() as db:
            row = db.execute('SELECT payload FROM alerts WHERE device=?', (device,)).fetchone()
            settings = {**DEFAULTS, **(json.loads(row[0]) if row else {})}
            if changes is not None:
                settings = changed(settings, changes)
                db.execute('INSERT OR REPLACE INTO alerts VALUES(?,?)', (device, json.dumps(settings))); db.commit()
        return settings

    def usage(self, snapshot):
        now = time.time()
        for account in snapshot.get('accounts', []):
            if account.get('stale'): continue
            identity = json.dumps(account.get('accountKey') or [account.get('provider'), account.get('label')], sort_keys=True)
            base = hashlib.sha256(identity.encode()).hexdigest()[:24]
            label = account.get('label', account.get('provider', 'Account'))
            for window in account.get('windows', []):
                key = f'usage:{base}:{window["id"]}'
                previous = self.observe(key, window)
                if not previous: continue
                used, old_used = window.get('usedPercent'), previous.get('usedPercent')
                known=isinstance(used,(int,float)) and isinstance(old_used,(int,float))
                if known:
                    level=next((n for n in (95,80) if old_used<n<=used),None)
                    if level:self.append(f'{key}:low:{level}:{window.get("resetsAt")}','quota_low',{'title':f'{label}: {window["label"].lower()} almost used','body':f'{100-used:g}% left.','provider':account['provider']})
                old_reset, new_reset = stamp(previous.get('resetsAt')), stamp(window.get('resetsAt'))
                # Percent drops can be rolling-window recovery. Say what the provider reported,
                # not which promotion caused it; a changed deadline alone proves nothing.
                scheduled = old_reset is not None and old_reset <= now and new_reset is not None and new_reset > old_reset
                decrease=old_used-used if known else None
                if scheduled or (decrease is not None and decrease>=5):
                    kind='usage_reset' if scheduled and decrease is not None and decrease>0 else 'usage_window_updated' if scheduled else 'usage_recovered'
                    body=f'Provider reports {100-used:g}% remaining.' if isinstance(used,(int,float)) else 'The provider reported a new quota window. Check Usage for details.'
                    self.append(f'{key}:{kind}:{window.get("resetsAt")}:{used}',kind,
                        {'title':f'{label}: {window["label"].lower()}','body':body,'provider':account['provider']})
            resets = account.get('resets') or {}
            if resets.get('availability') != 'reported': continue
            current = [r for r in resets.get('credits', []) if r.get('status') == 'available' and (stamp(r.get('expiresAt')) is None or stamp(r['expiresAt'])>now)]
            previous = self.observe(f'resets:{base}', {'ids': [r['id'] for r in current], 'count': resets.get('availableCount')})
            # A first observed banked reset is useful information, unlike historical messages.
            for credit in current:
                if previous and credit['id'] in previous['ids']: continue
                self.append(f'reset-available:{base}:{credit["id"]}', 'reset_available',
                    {'title': f'{label}: reset available', 'body': credit['title'], 'provider': account['provider'], 'creditId': credit['id']})
            count = resets.get('availableCount')
            if not current and isinstance(count, int) and count>0 and (not previous or count> (previous.get('count') or 0)):
                self.append(f'reset-count:{base}:{count}:{datetime.now(timezone.utc).date()}', 'reset_available',
                    {'title': f'{label}: reset available', 'body': f'{count} banked resets reported. Review in Usage.', 'provider': account['provider']})


class EventPump:
    def __init__(self, app):
        self.app=app; self.stop_event=threading.Event(); self.thread=None
    def start(self):
        self.thread=threading.Thread(target=self.loop,name='zcoder-events',daemon=True);self.thread.start()
    def close(self):
        self.stop_event.set()
        if self.thread: self.thread.join(timeout=2)
    def loop(self):
        while not self.stop_event.is_set():
            try: self.app.hand_back()
            except Exception: pass  # Tried again on the next round.
            try: self.scan(); self.app.push.flush(self.app.events,self.app.pairing,self.app.alert_wanted)
            except Exception: pass  # One unavailable transcript must not terminate event collection.
            self.stop_event.wait(5)
    def summary(self, now=None):
        """One look back at the day. shortcut: always at 20:00 on the Mac's clock, add a time setting if someone asks."""
        now=now or datetime.now().astimezone()
        if now.hour<20:return
        day=now.date().isoformat()
        if self.app.events.observe('summary',day)==day:return
        midnight=now.replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
        done,failed=(self.app.events.count(kind,midnight) for kind in ('finished','failed'))
        used=sum(v for k,v in week(self.app.runtime.catalog,now,1)['days'][0].items() if k!='day')
        if not done and not failed and not used:return
        plural=lambda n:f"{n} task{'' if n==1 else 's'}"
        parts=[plural(done)+' finished']+([plural(failed)+' stopped with an error'] if failed else [])+([tokens(used)+' tokens used'] if used else [])
        self.app.events.append('summary:'+day,'summary',{'title':'Today on '+self.app.config['computer']['name'],'body':', '.join(parts)+'.'})
    def scan(self):
        from companion.usage_collector import load_usage
        self.app.events.usage(load_usage(self.app.directory/'account-usage.json'))
        if not self.app.runtime: return
        cursor=None
        while True:
            rows,cursor=self.app.runtime.catalog.list(before=cursor,limit=200,include_hidden=True)
            for row in rows:
                key=row['provider']+':'+row['id']; history=self.app.history(key,limit=1)
                latest=history['messages'][-1] if history['messages'] else None
                generation=history.get('streamId')
                if latest:
                    previous=self.app.events.observe('message:'+key,{'id':latest['id'],'generation':generation})
                    if previous and previous.get('generation') in (generation,'starting') and previous['id']!=latest['id'] and latest['role']=='assistant':
                        self.app.events.append('message:'+key+':'+latest['id'],'message',{'title':row['title'],'body':'New assistant message', 'sessionKey':key,'provider':row['provider']})
                ended=self.app.events.observe('outcome:'+key,{'outcome':history.get('outcome'),'at':history.get('outcomeAt'),'generation':generation})
                if ended and ended['generation'] in (generation,'starting') and history.get('outcome') and history['outcomeAt']!=ended['at']:
                    self.app.events.append(f"outcome:{key}:{history['outcomeAt']}",'finished' if history['outcome']=='done' else 'failed',
                        {'title':row['title'],'body':'Finished' if history['outcome']=='done' else 'Stopped with an error','sessionKey':key,'provider':row['provider'],'messageSequence':latest['sequence'] if latest else 0})
                for question in history.get('questions',[]):
                    if question.get('canResolve') and question.get('state')=='pending':
                        approval=question.get('kind')=='approval'
                        self.app.events.append('question:'+key+':'+question['id'],'approval' if approval else 'question',{'title':row['title'],'body':'Needs your permission' if approval else 'Needs your answer','sessionKey':key,'provider':row['provider'],'requestId':question['id']})
            if not cursor: break
        self.summary()
