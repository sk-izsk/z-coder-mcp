#!/bin/sh
set -eu
PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
sh "$PROJECT_DIR/scripts/mobile-gradle.sh" :shared:jvmTest :androidApp:assembleDebug "$@"
mkdir -p "$PROJECT_DIR/dist"
cp "$PROJECT_DIR/mobile/androidApp/build/outputs/apk/debug/androidApp-debug.apk" "$PROJECT_DIR/dist/z-coder-debug.apk"
shasum -a 256 "$PROJECT_DIR/dist/z-coder-debug.apk"
