# Native Android and iPad starter

Two native UIs consume a small Kotlin Multiplatform core: `mobile/androidApp` (Compose), `mobile/iosApp` (SwiftUI), and `mobile/shared` (wire models/codec, search and connection rules). Both platform shells start together. `mobile/version.properties` supplies artifact versions to both build scripts.

Both UIs share one set of JSON models and connection rules. Android keeps connections in Keystore-encrypted storage and iOS in the Keychain; without a Keychain, as in an unsigned simulator build, a connection lasts until the app closes. See [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) for features and limits.

## Build

Build scripts follow Z-Tube's reusable local toolchain arrangement. Set `ZCODER_DEV_TOOLS` to a directory containing `jdk17`, `android-sdk` and `gradle-user-home`, or set the standard `JAVA_HOME`, `ANDROID_HOME` and `GRADLE_USER_HOME` variables. This machine's existing Dev-Tools path is a convenience default, not a repository requirement. Android requires SDK platform `android-37.2`; the script disables implicit SDK modification. GitHub Actions builds both apps on clean machines for every pull request.

```sh
sh scripts/build-apk.sh
sh scripts/build-ipa.sh
```

`build-apk.sh` runs the shared tests and writes `dist/z-coder.apk`. It is a signed release once `make android-key` has made a key, and a debug build before that. `build-ipa.sh` writes `dist/z-coder-unsigned.ipa`; the first run downloads Kotlin/Native tools.

For an Apple Silicon simulator, run `sh scripts/build-ios-simulator.sh`. This selects arm64 explicitly to match the shared simulator framework. Direct Xcode builds need the corresponding framework built first. Intel simulator support is not configured. Apple targets are opt-in so Android-only builds do not download Native tools.

## Simulator checks

For opt-in simulator integration checks, first build the shared simulator framework, boot the chosen simulator and start the local bridge. `python3 -m tools.native_ui_test --simulator UUID` sends harmless markers through the native composer to the two enrolled TEST conversations and checks the original desktop replies. `--layout-only` types a draft without sending. Private credentials are passed through the test runner's environment, not source code or app assets. The DEBUG-only app launch hook is omitted in Release builds; test artifacts/logs stay ignored under `reports/mobile/`.

`python3 -m tools.native_ui_check --device UUID` runs the read-only checks; `--check keyboard` covers the iPad shortcuts.

The reference Android toolchain uses AGP's legacy Kotlin/DSL compatibility switches. Migrate those to built-in Kotlin/new DSL before upgrading to AGP 10; current local compilation is verified. Test and artifact evidence is recorded in [NATIVE_BUILD_RESULTS.md](NATIVE_BUILD_RESULTS.md).
