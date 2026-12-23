#!/bin/sh
# Makes the key that signs the Android app. Android accepts updates only from the same key, so back both files up.
set -eu
PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
KEY="$PROJECT_DIR/mobile/zcoder.keystore"; SETTINGS="$PROJECT_DIR/mobile/keystore.properties"
if [ -e "$KEY" ] || [ -e "$SETTINGS" ]; then echo "A signing key already exists. Nothing was changed."; exit 0; fi
JAVA_HOME="${JAVA_HOME:-${ZCODER_DEV_TOOLS:-/Volumes/Mac Mini 1tb Ext/Projects/Dev-Tools}/jdk17}"
umask 077
PASSWORD=$(openssl rand -hex 24); export PASSWORD
"$JAVA_HOME/bin/keytool" -genkeypair -alias zcoder -keyalg RSA -keysize 4096 -validity 10950 -dname "CN=Z Coder" \
    -keystore "$KEY" -storetype PKCS12 -storepass:env PASSWORD -keypass:env PASSWORD
printf 'password=%s\n' "$PASSWORD" > "$SETTINGS"
echo "Signing key made. Back up these two private files together:"
echo "  mobile/zcoder.keystore"
echo "  mobile/keystore.properties"
