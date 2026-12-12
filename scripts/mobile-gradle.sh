#!/bin/sh
set -eu
PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
TOOLS_DIR="${ZCODER_DEV_TOOLS:-/Volumes/Mac Mini 1tb Ext/Projects/Dev-Tools}"
export JAVA_HOME="${JAVA_HOME:-$TOOLS_DIR/jdk17}"
export ANDROID_HOME="${ANDROID_HOME:-$TOOLS_DIR/android-sdk}"
export GRADLE_USER_HOME="${GRADLE_USER_HOME:-$TOOLS_DIR/gradle-user-home}"
export ANDROID_USER_HOME="$PROJECT_DIR/mobile/.build-tools/android"
export KONAN_DATA_DIR="$PROJECT_DIR/mobile/.build-tools/konan"
export PATH="$JAVA_HOME/bin:$PATH"
mkdir -p "$ANDROID_USER_HOME" "$KONAN_DATA_DIR" "$PROJECT_DIR/mobile/.build-tools/tmp"
cd "$PROJECT_DIR/mobile"
exec sh ./gradlew --no-daemon -Pandroid.builder.sdkDownload=false \
    -Djava.io.tmpdir="$PROJECT_DIR/mobile/.build-tools/tmp" "$@"
