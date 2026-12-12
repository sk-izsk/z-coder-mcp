# Native live-client validation

December 12, 2026 (America/Toronto), version 0.2.0 (2).

| Check | Result |
| --- | --- |
| Python domain/prototype/usage/HTTP tests | 82 passed |
| Shared Kotlin JVM tests | 6 passed |
| Android debug APK | Passed; 13,445,156 bytes |
| Unsigned iOS/iPadOS IPA | Passed; 1,650,687 bytes |
| Native iPad → original Claude chat → native iPad | Passed through the actual text composer; exact assistant marker observed |
| Native iPad → original Codex chat → native iPad | Passed through the actual text composer; exact assistant marker observed |
| Compact iPhone conversation/keyboard | Passed; typed a draft without dispatching it |
| Authenticated APK/IPA downloads | Passed; downloaded bytes match the packaged artifact checksums |
| Setup QR | Decoded with Apple Vision; payload matches the private setup URL |
| Native physical Android/iPad and LiveContainer installation | Pending user testing |
| Push / remote internet access | Not implemented in this build; LiveContainer remote push remains unsupported |

The iPad integration test ran against the two explicitly enrolled, reopened desktop test conversations. Its prompt requested an exact harmless marker and no tools/file changes. Both original desktop assistant replies appeared back in the native app. No unrelated conversation was targeted. The test exposed an input-focus problem in the glass composer; explicit focus, a larger input target and a solid send control resolved it before the passing run.

Private evidence is under `reports/mobile/live-native-composer.xcresult`, `compact-layout.xcresult`, and exported screenshots. Logs, real session IDs, connection links, QR data and binary artifacts stay outside Git. Simulator tests seed authentication through a private runner environment and exercise real HTTP, real provider dispatch and the actual native composer; they do not mock the assistant replies. Manual connection entry, physical permissions, physical-device behavior, Keychain availability in LiveContainer, offline/restart races and the complete accessibility/performance matrix still need device validation.

Native question answering was previously verified end-to-end in the browser prototype. This native build exposes the same authenticated Claude hook endpoint with explicit choice controls; a fresh native human-choice test is still needed. Codex native form resolution and generic permission approvals remain unavailable.

The Android APK compiles against the same shared wire contracts and running bridge, but has not yet passed a physical-phone UI round trip. The compact layout check uses an iPhone simulator; it is layout evidence for the Apple client, not an Android screenshot or a LiveContainer test.

Local environment: Xcode 27.2, JDK 17, Gradle 9.9.3, Kotlin 2.5.0, Android Gradle Plugin 9.5.3. Dependency versions match the existing local reference toolchain. Python CI is separate from these local native build checks; clean-runner mobile CI remains future work.

```text
13e1fc9863bf37fe30d7f32a8f9263f5b0d854648e234a9774a96074cc45c00c  z-coder-debug.apk
5274947af8a745fa9ec97879383b1753510743641ce7efc7fd7595185adb9d65  z-coder-unsigned.ipa
```
