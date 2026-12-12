#!/bin/sh
set -eu
PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
sh "$PROJECT_DIR/scripts/mobile-gradle.sh" -PwithApple=true :shared:linkDebugFrameworkIosArm64
VERSION_NAME=$(sed -n 's/^versionName=//p' "$PROJECT_DIR/mobile/version.properties")
VERSION_CODE=$(sed -n 's/^versionCode=//p' "$PROJECT_DIR/mobile/version.properties")
xcodebuild -project "$PROJECT_DIR/mobile/iosApp/ZCoder.xcodeproj" -scheme ZCoder \
    -configuration Debug -destination 'generic/platform=iOS' \
    -derivedDataPath "$PROJECT_DIR/mobile/.build-tools/xcode" \
    MARKETING_VERSION="$VERSION_NAME" CURRENT_PROJECT_VERSION="$VERSION_CODE" \
    CODE_SIGNING_ALLOWED=NO build "$@"
PACKAGE_DIR=$(mktemp -d "$PROJECT_DIR/mobile/.build-tools/ipa.XXXXXX")
trap 'rm -rf "$PACKAGE_DIR"' EXIT
mkdir -p "$PACKAGE_DIR/Payload" "$PROJECT_DIR/dist"
cp -R "$PROJECT_DIR/mobile/.build-tools/xcode/Build/Products/Debug-iphoneos/ZCoder.app" "$PACKAGE_DIR/Payload/"
(cd "$PACKAGE_DIR" && zip -qr "$PROJECT_DIR/dist/z-coder-unsigned.ipa" Payload)
shasum -a 256 "$PROJECT_DIR/dist/z-coder-unsigned.ipa"
