# Native Android and iPad starter

Two native UIs consume a small Kotlin Multiplatform core: `mobile/androidApp` (Compose), `mobile/iosApp` (SwiftUI), and `mobile/shared` (models, sample repository, search and online-entry rules). Both platform shells start together. `mobile/version.properties` supplies artifact versions to both build scripts.

This is a **sample-data preview**, not a mobile client connected to the existing desktop prototype. It has Computers, provider/search filters, conversation preview, reversible sample-chat removal, Chat Details and Usage. Missing usage is shown as Unavailable. Android uses `LazyColumn`; iOS uses `List`/`LazyVStack`. Database pagination and bounded caches remain separate implementation work.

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

Verify offline/Pair again rows cannot open chats; search spans project/title/preview; Claude/Codex filters apply; removal requires a clear action and is reversible; missing metrics are not shown as zero. Sample visibility is not the production persistent tombstone store.

Next: implement the paged wire repository and plug it into both platform screens, preserving the existing Python bridge as the integration reference. Move transient screen state into platform lifecycle-aware state holders as live subscriptions arrive. Extend shared models with versioned wire serialization, sync reducers and repository interfaces, keeping provider-specific records out of UI code. Follow [DELIVERY_PLAN.md](DELIVERY_PLAN.md) for the full sequence.

The reference Android toolchain uses AGP's legacy Kotlin/DSL compatibility switches. Migrate those to built-in Kotlin/new DSL before upgrading to AGP 10; current local compilation is verified, clean-runner/mobile CI remains to be established. Test and artifact evidence is recorded in [NATIVE_BUILD_RESULTS.md](NATIVE_BUILD_RESULTS.md).
