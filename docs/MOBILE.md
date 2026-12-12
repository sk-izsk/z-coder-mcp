# Native Android and iPad starter

Two native UIs consume a small Kotlin Multiplatform core: `mobile/androidApp` (Compose), `mobile/iosApp` (SwiftUI), and `mobile/shared` (wire models/codec, search and connection rules). Both platform shells start together. `mobile/version.properties` supplies artifact versions to both build scripts.

Version 0.2.0 is a **live local-network client** for the enrolled desktop test chats. Both UIs use the same shared JSON contracts and connection-link validation. Platform transports handle networking and lifecycle; Android encrypts saved connection links with Keystore and iOS uses Keychain with a session-only fallback. It includes computer status, provider/search filters, paged history, text replies, eligible Claude question controls, and persistent local hiding. Chat Details and Usage explicitly keep unconnected metrics Unavailable. See [MOBILE_TEST.md](MOBILE_TEST.md) for installation and current limits.

## Build

Build scripts follow Z-Tube's reusable local toolchain arrangement. Set `ZCODER_DEV_TOOLS` to a directory containing `jdk17`, `android-sdk` and `gradle-user-home`, or set the standard `JAVA_HOME`, `ANDROID_HOME` and `GRADLE_USER_HOME` variables. This machine's existing Dev-Tools path is a convenience default, not a repository requirement. Android requires SDK platform `android-37.2`; the script disables implicit SDK modification. The wrapper/dependency versions match the installed reference toolchain and need a clean-runner check before release.

```sh
sh scripts/build-apk.sh
sh scripts/build-ipa.sh
```

The APK command runs shared JVM tests and builds `dist/z-coder-debug.apk`. The IPA command builds the Kotlin/Native device framework, runs Xcode with signing disabled and packages `dist/z-coder-unsigned.ipa`. Apple requires macOS/Xcode and may download Kotlin/Native tools on first build. A successful IPA build does not validate LiveContainer behavior. Debug artifacts are for local review; production signing/distribution is a later step. No signing credentials are copied from another project.

For an Apple Silicon simulator, run `sh scripts/build-ios-simulator.sh`. This selects arm64 explicitly to match the shared simulator framework. Direct Xcode builds need the corresponding framework built first. Intel simulator support is not configured. Apple targets are opt-in so Android-only builds do not download Native tools.

The iPad UI uses an adaptive split view. Remote APNs push is a later native adapter and cannot work in LiveContainer. Current shells do not request notification/camera/file permissions before those capabilities exist.

## Review and next integration

Verify offline/Pair again states cannot open/send to chats; search spans project/title/preview; Claude/Codex filters apply; hiding is reversible and persists per device/computer; missing metrics are not shown as zero. The client history window is bounded to 600 messages with explicit 50-message pages. The Python reference still scans a bounded 8 MB transcript; database-backed synchronization and production replay remain later work.

Next: physical-device feedback, automatic scoped discovery, and durable database-backed synchronization before remote pairing/relay. Live state is held in Android's lifecycle-aware ViewModel/StateFlow and an observable main-actor iOS store. Refresh stops in the background; mutations are never automatically retried. Follow [DELIVERY_PLAN.md](DELIVERY_PLAN.md) for the full sequence.

For opt-in simulator integration checks, first build the shared simulator framework, boot the chosen simulator and start the local bridge. `python3 -m tools.native_ui_test --simulator UUID` sends harmless markers through the native composer to the two enrolled TEST conversations and checks the original desktop replies. `--layout-only` types a draft without sending. Private credentials are passed through the test runner's environment, not source code or app assets. The DEBUG-only app launch hook is omitted in Release builds; test artifacts/logs stay ignored under `reports/mobile/`.

The reference Android toolchain uses AGP's legacy Kotlin/DSL compatibility switches. Migrate those to built-in Kotlin/new DSL before upgrading to AGP 10; current local compilation is verified, clean-runner/mobile CI remains to be established. Test and artifact evidence is recorded in [NATIVE_BUILD_RESULTS.md](NATIVE_BUILD_RESULTS.md).
