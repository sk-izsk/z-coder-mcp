"""Install an independent per-user macOS companion runtime and login agent."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
from companion.paths import INSTALL,state_directory

LABEL='com.izsk.zcoder.companion'
ROOT=Path(__file__).resolve().parent.parent


def specification(port=47931):
    runtime=INSTALL/'runtime';state=INSTALL/'state';logs=INSTALL/'logs'
    args=[sys.executable,'-u','-m','companion.server','--directory',str(state),'--port',str(port),'--lan']
    environment={'PYTHONUNBUFFERED':'1'}
    existing=Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist'
    try:previous=plistlib.loads(existing.read_bytes()).get('EnvironmentVariables',{})
    except (OSError,ValueError):previous={}
    for name in ('ZCODER_FIREBASE_PROJECT_ID','ZCODER_FIREBASE_APP_ID','ZCODER_FIREBASE_API_KEY','ZCODER_FIREBASE_SENDER_ID','GOOGLE_APPLICATION_CREDENTIALS','APNS_KEY_ID','APNS_TEAM_ID','APNS_AUTH_KEY','APNS_TOPIC','APNS_SANDBOX'):
        if name in os.environ:
            if os.environ[name]:environment[name]=os.environ[name]
        elif previous.get(name):environment[name]=previous[name]
    return {'Label':LABEL,'ProgramArguments':args,'WorkingDirectory':str(runtime),'RunAtLoad':True,'KeepAlive':True,
            'ThrottleInterval':15,'StandardOutPath':str(logs/'companion.log'),'StandardErrorPath':str(logs/'companion.log'),
            'EnvironmentVariables':environment,'ProcessType':'Background'}


def install(port=47931):
    from tools.mobile_test import stop,MOBILE,private_file
    stop()
    domain=f'gui/{os.getuid()}'
    subprocess.run(['launchctl','bootout',domain+'/'+LABEL],capture_output=True)
    source_state=state_directory();destination=INSTALL/'state';runtime=INSTALL/'runtime'
    # Keep explicit project restrictions attached to already discovered chat identities,
    # even if the provider later records a renamed/moved workspace path.
    config_path=source_state/'config.json'
    if config_path.is_file() and (source_state/'catalog.sqlite3').is_file():
        import sqlite3
        from companion.scope import interaction_blocked
        from companion.question_bridge import save
        config=json.loads(config_path.read_text());pinned=set(config.get('protectedSessions',[]))
        with sqlite3.connect(source_state/'catalog.sqlite3') as db:
            for provider,sid,cwd in db.execute('SELECT provider,id,cwd FROM sessions'):
                if cwd and interaction_blocked(cwd,config.get('protectedWorkspaces',[])):pinned.add(provider+':'+sid)
        config['protectedSessions']=sorted(pinned);save(config_path,config)
    for directory in (INSTALL,destination,runtime,INSTALL/'logs'):
        directory.mkdir(parents=True,exist_ok=True,mode=0o700);directory.chmod(0o700)
    # Do not overwrite an existing installation's grants/receipts/index on an upgrade.
    if not (destination/'config.json').exists():
        shutil.copytree(source_state,destination,dirs_exist_ok=True)
    ignore=shutil.ignore_patterns('__pycache__','*.pyc')
    for name in ('companion','prototype','tools'):
        source=ROOT/name;target=runtime/name
        if source.resolve()!=target.resolve():shutil.copytree(source,target,dirs_exist_ok=True,ignore=ignore)
    (runtime/'dist').mkdir(exist_ok=True)
    for name in ('z-coder-debug.apk','z-coder-unsigned.ipa'):
        source=ROOT/'dist'/name;target=runtime/'dist'/name
        if source.is_file() and source.resolve()!=target.resolve():shutil.copy2(source,target)
    target=Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist';target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(plistlib.dumps(specification(port)));target.chmod(0o600)
    subprocess.run(['launchctl','bootstrap',domain,str(target)],check=True)
    (INSTALL/'installed.json').write_text(json.dumps({'schemaVersion':1}));(INSTALL/'installed.json').chmod(0o600)
    MOBILE.mkdir(parents=True,exist_ok=True,mode=0o700)
    private_file(MOBILE/'service.json',json.dumps({'managedByLaunchd':True,'port':port}))
    print('Companion installed. It starts at login and restarts itself; closing the setup page is safe.')


def pair(port):
    """Open the pairing page on this computer; its key stays out of the terminal."""
    import time,webbrowser
    from companion.liveness import alive
    state=state_directory()
    for _ in range(50):
        if alive(state):break
        time.sleep(.2)
    else:raise SystemExit('The companion is not running. Install it with: python3 -m companion.desktop_agent install')
    webbrowser.open(f"http://127.0.0.1:{port}/mobile#key="+json.loads((state/'config.json').read_text())['token'])
    print('Pairing page opened in your browser.')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['prepare','install','remove','pair']);parser.add_argument('--port',type=int,default=47931);args=parser.parse_args()
    target=Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist';domain=f'gui/{os.getuid()}'
    if args.action=='remove':
        subprocess.run(['launchctl','bootout',domain+'/'+LABEL],capture_output=True);target.unlink(missing_ok=True)
        print('Login agent removed. Private state is retained in Application Support.');return
    if args.action=='prepare':
        prepared=ROOT/'reports/mobile'/f'{LABEL}.plist';prepared.parent.mkdir(parents=True,exist_ok=True);prepared.write_bytes(plistlib.dumps(specification(args.port)));prepared.chmod(0o600)
        print('Prepared reports/mobile/'+prepared.name);return
    if args.action=='install':install(args.port)
    pair(args.port)

if __name__=='__main__':main()
