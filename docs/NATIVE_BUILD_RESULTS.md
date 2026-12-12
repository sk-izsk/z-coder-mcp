# Native starter validation

December 12, 2026 (America/Toronto), version 0.1.0 (1).

| Check | Result |
| --- | --- |
| Python domain/prototype/usage tests | 79 passed |
| Shared Kotlin JVM tests | 2 passed |
| Android debug build | Passed; `dist/z-coder-debug.apk`, approximately 12 MB |
| iOS/iPadOS device build | Passed; shared Kotlin/Native arm64 framework linked into SwiftUI app |
| Unsigned IPA packaging | Passed; `dist/z-coder-unsigned.ipa`, approximately 757 KB compressed |
| Apple Silicon iPad simulator | Build, install, launch and initial-screen visual smoke check passed; full interaction tests remain pending |
| Live mobile conversation sync | Not implemented in native starter |
| Physical Android/iPad testing | Pending |
| LiveContainer installation/push | Installation pending; remote push unsupported by LiveContainer |

Local build environment: Xcode 27.2, JDK 17, Gradle 9.9.3, Kotlin 2.5.0, Android Gradle Plugin 9.5.3. Dependency versions match the installed Z-Tube reference environment; this does not prove a clean CI runner has those dependencies provisioned. The existing Python CI workflow remains separate from mobile build validation.

The APK and IPA are local ignored artifacts, not committed binaries or a signed production release. Both shells clearly label sample data. Usage is unavailable in the native UI until a real telemetry repository is connected. The existing browser prototype remains the live-tested desktop bridge.

Build checksums:

```text
89ef9785a70c9e51ce303f0027896493cdce9647b822efc259a64a9a7af97926  z-coder-debug.apk
16d3e25747537d235606549be431f618df9fbddb5071dc7be34213d6d6a315de  z-coder-unsigned.ipa
```
