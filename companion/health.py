"""What a phone needs to tell "the Mac is fine" from "something needs fixing"."""
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time

from companion import VERSION

DIST=Path(__file__).resolve().parent.parent/'dist'
TAILNET=ipaddress.ip_network('100.64.0.0/10')


def reachable(value):
    """Only addresses that cannot belong to a public host: LAN, loopback or Tailscale."""
    try:address=ipaddress.ip_address(value)
    except ValueError:return False
    return address.version==4 and not address.is_link_local and (address.is_private or address in TAILNET)


def addresses():
    """This computer's LAN and Tailscale IPv4 addresses, LAN first. They change with the network."""
    found=[]
    try:
        text=subprocess.run(['/sbin/ifconfig'],capture_output=True,text=True,timeout=3).stdout
        for block in re.split(r'\n(?=\S)',text):
            if block.startswith(('en','utun','eth')):found+=re.findall(r'\binet (\d+\.\d+\.\d+\.\d+)',block)
    except (OSError,subprocess.TimeoutExpired):
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as route:
            try:route.connect(('192.0.2.1',9));found.append(route.getsockname()[0])  # Route lookup only; nothing is sent.
            except OSError:pass
    usable=[a for a in dict.fromkeys(found) if reachable(a) and not ipaddress.ip_address(a).is_loopback]
    return sorted(usable,key=lambda a:ipaddress.ip_address(a) in TAILNET)


def _output(command):
    try:result=subprocess.run(command,capture_output=True,text=True,timeout=5,stdin=subprocess.DEVNULL)
    except (OSError,subprocess.TimeoutExpired):return None
    return result.stdout.strip() if result.returncode==0 else None


def _version(text):
    match=re.search(r'\d+\.\d+\.\d+\S*',text or '')
    return match[0] if match else None


def claude_binary():
    # A login agent has a minimal PATH, so also look where Claude Code installs itself.
    return shutil.which('claude') or next((str(p) for p in (Path.home()/'.local/bin/claude',Path('/opt/homebrew/bin/claude'),Path('/usr/local/bin/claude')) if p.is_file()),None)


class Health:
    def __init__(self,app):self.app=app;self.started=time.time();self.cached=(0,None)

    def providers(self):
        checked,value=self.cached
        if value and time.time()-checked<3600:return value
        codex=self.app.codex_binary;claude=claude_binary()
        queue=bool(codex and _output([codex,'queue','--help']) is not None)
        protocols=set()
        for path in (Path.home()/'.claude/sessions').glob('*.json'):
            try:protocols.add(json.loads(path.read_text()).get('peerProtocol'))
            except (OSError,ValueError,AttributeError):continue
        replies=1 in protocols or not protocols-{None}
        value={'claude':{'version':_version(_output([claude,'--version']) if claude else None),'ok':bool(claude) and replies,
                         'detail':'Not installed on this computer.' if not claude else 'Replies work with this version.' if replies else 'This version changed how it receives messages. History works; replies may not.'},
               'codex':{'version':_version(_output([codex,'--version']) if codex else None),'ok':queue,
                        'detail':'Not found on this computer.' if not codex else 'Replies work with this version.' if queue else 'This version has no message queue. History works; replies do not.'}}
        self.cached=(time.time(),value);return value

    def hooks(self):
        """Projects whose Claude chats can send questions and approvals to a phone."""
        if not self.app.runtime:return {'projects':[],'missing':[]}
        with self.app.runtime.catalog.db() as db:
            folders=[r[0] for r in db.execute("SELECT cwd FROM sessions WHERE provider='claude' AND cwd<>'' GROUP BY cwd ORDER BY MAX(updated) DESC LIMIT 20")]
        result={'projects':[],'missing':[]}
        for folder in folders:
            if self.app.is_protected({'workspace':folder,'provider':'claude'}) or not Path(folder).is_dir():continue
            texts=[]
            for settings in (Path(folder)/'.claude/settings.local.json',Path.home()/'.claude/settings.json'):
                try:texts.append(settings.read_text())
                except (OSError,UnicodeError):continue
            result['projects' if any('claude_hooks.py' in t or 'claude_question_hook.py' in t for t in texts) else 'missing'].append(Path(folder).name)
        return result

    def report(self):
        runtime=self.app.runtime
        return {'protocolVersion':1,'computer':self.app.config['computer'],'version':VERSION,'startedAt':self.started,
                'discovery':bool(runtime),'lastScan':runtime.last_scan if runtime else None,'issues':len(runtime.errors) if runtime else 0,
                'addresses':addresses(),'localNetworkOnly':True}

    def android_build(self):
        """Version number of the Android app this computer can hand out, or None."""
        try:return int(re.search(r'^versionCode=(\d+)$',(DIST/'z-coder-apk.properties').read_text(),re.M)[1]) if (DIST/'z-coder.apk').is_file() else None
        except (OSError,TypeError):return None

    def details(self):return {**self.report(),'providers':self.providers(),'hooks':self.hooks(),'androidBuild':self.android_build()}
