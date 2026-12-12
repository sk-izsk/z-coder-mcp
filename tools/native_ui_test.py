"""Opt-in native simulator checks; live mode sends to enrolled TEST chats only."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulator", required=True, help="An existing, booted simulator UUID")
    parser.add_argument("--layout-only", action="store_true", help="Type a draft and capture the compact layout without sending")
    args = parser.parse_args()
    directory = ROOT / "reports/mobile"
    link = (directory / "connection.txt").read_text().strip()
    environment = dict(os.environ, TEST_RUNNER_ZCODER_TEST_LINK=link)
    suffix = str(time.time_ns())
    result = directory / ("native-" + suffix + ".xcresult")
    log_path = directory / ("native-" + suffix + ".log")
    method = "testCompactConversationLayout" if args.layout_only else "testOriginalDesktopChatsFromNativeComposer"
    command = ["xcodebuild", "-project", "mobile/iosApp/ZCoder.xcodeproj", "-scheme", "ZCoder", "-configuration", "Debug",
               "-destination", "platform=iOS Simulator,id=" + args.simulator,
               "-derivedDataPath", "mobile/.build-tools/simulator", "ARCHS=arm64", "ONLY_ACTIVE_ARCH=YES", "CODE_SIGNING_ALLOWED=NO",
               "-parallel-testing-enabled", "NO", "-only-testing:ZCoderUITests/LiveBridgeTests/" + method,
               "-resultBundlePath", str(result), "test"]
    with log_path.open("w") as log:
        completed = subprocess.run(command, cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT)
    print("Native check passed." if completed.returncode == 0 else "Native check failed.")
    print("Private results:", result.relative_to(ROOT))
    return completed.returncode


if __name__ == "__main__":
    sys.exit(main())
