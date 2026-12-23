#!/bin/sh
# Builds the signed app once scripts/android-key.sh has made a key, and a test build before that.
set -eu
PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
KIND=debug; TASK=assembleDebug
if [ -f "$PROJECT_DIR/mobile/keystore.properties" ]; then KIND=release; TASK=assembleRelease; fi
sh "$PROJECT_DIR/scripts/mobile-gradle.sh" :shared:jvmTest ":androidApp:$TASK" "$@"
mkdir -p "$PROJECT_DIR/dist"
cp "$PROJECT_DIR/mobile/androidApp/build/outputs/apk/$KIND/androidApp-$KIND.apk" "$PROJECT_DIR/dist/z-coder.apk"
cp "$PROJECT_DIR/mobile/version.properties" "$PROJECT_DIR/dist/z-coder-apk.properties"
echo "Built the $KIND app: dist/z-coder.apk"
shasum -a 256 "$PROJECT_DIR/dist/z-coder.apk"
