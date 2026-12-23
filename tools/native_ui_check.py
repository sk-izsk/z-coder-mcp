"""Opt-in simulator checks; default check reads usage and displays pairing, never sends."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import urllib.request

from companion.paths import state_directory
ROOT=Path(__file__).resolve().parent.parent


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--device',required=True,help='iOS simulator UDID');parser.add_argument('--check',choices=['read-only','details','compact','latest','keyboard','roundtrip'],default='read-only');parser.add_argument('--port',type=int,default=47931);args=parser.parse_args()
    config=json.loads((state_directory()/'config.json').read_text())
    env=os.environ.copy();env['TEST_RUNNER_ZCODER_TEST_LINK']=f'http://127.0.0.1:{args.port}/#key='+config['token']
    for provider in ('claude','codex'):
        enrolled=next((s for s in config['sessions'] if s['provider']==provider),None)
        if enrolled:env[f'TEST_RUNNER_ZCODER_TEST_{provider.upper()}_SESSION']=enrolled['id']
    if args.check=='latest':
        sid=env['TEST_RUNNER_ZCODER_TEST_CODEX_SESSION']
        request=urllib.request.Request(f'http://127.0.0.1:{args.port}/api/sessions/codex:'+sid+'/messages?limit=1',headers={'Authorization':'Bearer '+config['token'],'X-ZCoder-Device':'native-ui-read-only'})
        with urllib.request.urlopen(request,timeout=10) as response:history=json.load(response)
        env['TEST_RUNNER_ZCODER_TEST_LATEST_MESSAGE']=history['messages'][-1]['id']
    tests={'read-only':'testPairingFallbackAndRealUsage','details':'testChatDetailsRetainsSelectedConversation','compact':'testCompactConversationLayout','latest':'testLatestMessagesOnOpening','keyboard':'testKeyboardShortcuts','roundtrip':'testOriginalDesktopChatsFromNativeComposer'}
    result=ROOT/'reports/mobile'/('ui-'+args.check+'-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.xcresult')
    log=result.with_suffix('.log')
    command=['xcodebuild','-project',str(ROOT/'mobile/iosApp/ZCoder.xcodeproj'),'-scheme','ZCoder','-configuration','Debug','-destination','platform=iOS Simulator,id='+args.device,'-derivedDataPath',str(ROOT/'mobile/.build-tools/simulator'),'ARCHS=arm64','ONLY_ACTIVE_ARCH=YES','CODE_SIGNING_ALLOWED=NO','-resultBundlePath',str(result),'-only-testing:ZCoderUITests/LiveBridgeTests/'+tests[args.check],'test']
    with log.open('w') as handle:process=subprocess.run(command,env=env,stdout=handle,stderr=subprocess.STDOUT)
    print('UI check:',args.check,'passed' if process.returncode==0 else 'failed');print('Evidence:',result.relative_to(ROOT))
    raise SystemExit(process.returncode)

if __name__=='__main__':main()
