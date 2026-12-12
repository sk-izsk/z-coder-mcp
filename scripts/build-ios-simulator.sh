#!/bin/sh
set -eu
PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
sh "$PROJECT_DIR/scripts/mobile-gradle.sh" -PwithApple=true :shared:linkDebugFrameworkIosSimulatorArm64
xcodebuild -project "$PROJECT_DIR/mobile/iosApp/ZCoder.xcodeproj" -scheme ZCoder \
    -configuration Debug -destination 'generic/platform=iOS Simulator' \
    -derivedDataPath "$PROJECT_DIR/mobile/.build-tools/simulator" \
    ARCHS=arm64 ONLY_ACTIVE_ARCH=YES CODE_SIGNING_ALLOWED=NO build "$@"
