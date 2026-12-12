"""Opt-in simulator checks; default check reads usage and displays pairing, never sends."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess

from companion.paths import state_directory
ROOT=Path(__file__).resolve().parent.parent


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--device',required=True,help='iOS simulator UDID');parser.add_argument('--check',choices=['read-only','details','compact','roundtrip'],default='read-only');args=parser.parse_args()
    config=json.loads((state_directory()/'config.json').read_text())
    env=os.environ.copy();env['TEST_RUNNER_ZCODER_TEST_LINK']='http://127.0.0.1:47931/#key='+config['token']
    for provider in ('claude','codex'):
        enrolled=next((s for s in config['sessions'] if s['provider']==provider),None)
        if enrolled:env[f'TEST_RUNNER_ZCODER_TEST_{provider.upper()}_SESSION']=enrolled['id']
    tests={'read-only':'testPairingFallbackAndRealUsage','details':'testChatDetailsRetainsSelectedConversation','compact':'testCompactConversationLayout','roundtrip':'testOriginalDesktopChatsFromNativeComposer'}
    result=ROOT/'reports/mobile'/('ui-'+args.check+'-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.xcresult')
    log=result.with_suffix('.log')
    command=['xcodebuild','-project',str(ROOT/'mobile/iosApp/ZCoder.xcodeproj'),'-scheme','ZCoder','-configuration','Debug','-destination','platform=iOS Simulator,id='+args.device,'-derivedDataPath',str(ROOT/'mobile/.build-tools/simulator'),'ARCHS=arm64','ONLY_ACTIVE_ARCH=YES','CODE_SIGNING_ALLOWED=NO','-resultBundlePath',str(result),'-only-testing:ZCoderUITests/LiveBridgeTests/'+tests[args.check],'test']
    with log.open('w') as handle:process=subprocess.run(command,env=env,stdout=handle,stderr=subprocess.STDOUT)
    print('UI check:',args.check,'passed' if process.returncode==0 else 'failed');print('Evidence:',result.relative_to(ROOT))
    raise SystemExit(process.returncode)

if __name__=='__main__':main()
