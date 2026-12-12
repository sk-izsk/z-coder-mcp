# Native validation — 0.3.0 (4)

December 12, 2026, America/Toronto. This records a device-test release, not completion of all production/deployment milestones.

| Check | Result |
| --- | --- |
| Python service/domain/HTTP tests | 110 passed |
| Shared Kotlin JVM contracts/window tests | 10 passed |
| Android debug APK | Passed; 16,617,006 bytes |
| Unsigned iPhone/iPad IPA | Passed; 2,124,450 bytes |
| iOS simulator target | Passed |
| iPad pairing fallback + real usage UI | Passed, read-only |
| Compact iPhone pairing fallback + real usage UI | Passed, explicit accessible field labels |
| Native chat-details navigation + real token/context values | Passed, read-only |
| Previously verified original desktop text round trips | Native iPad composer → original Claude and Codex test chats → exact replies |
| Previously verified physical Android Claude choice | Human Orange choice recorded in the original AskUserQuestion tool result and continuation |
| Live discovery + protected boundary | 42 locally available main conversations; protected project remains read-only |
| Single-use manual-code enrollment | Authenticated grant bound to test device; wrong-device use/revocation covered |
| Chunked file transfer | Live HTTP create/chunk/checksum/finish/remove passed without sending a provider message |
| Read-only quota collection | Both providers return fresh 5-hour/weekly windows; Codex returned two banked resets |
| Reset redemption | Account binding/idempotency implemented and tested; no real reset redeemed |
| Read-only Codex thread-cost RPC | Adapter verified; current/test threads returned no estimate, correctly unavailable |
| Conditional history requests | Authorized unchanged page returns 304; auth still required |
| Pairing setup webpage | Observed QR image, code below it, address, countdown and separate Computer online status |
| Independent macOS login agent | Installed/healthy under Application Support; serves matching APK/IPA downloads |
| App icon | Matching bubbles/terminal artwork; iPad packaged PNG decoded/visually verified; Android adaptive/themed/notification assets compiled |
| Live FCM/APNs / cellular VPN | Not validated: credentials/tailnet setup absent; LiveContainer remote push unsupported |
| Multiple physical computers / complete battery/accessibility matrix | Pending user device testing |

The native UI checks used only read-only screens and explicitly enrolled test identities. A screenshot review caught a glass form that blurred its content; the form now uses a solid readable surface, while navigation/controls retain glass. A details-navigation bug was fixed so opening diagnostics preserves the selected conversation. The compact phone test passed after explicit accessible labels were added. Earlier failing results are retained privately rather than represented as passes.

Private evidence is in `reports/mobile/ui-*.xcresult` and corresponding logs. Machine reports, actual session IDs, QR/code secrets, grants, transcripts and binaries are ignored by Git. The installed runtime/state/logs live under `~/Library/Application Support/ZCoder/`. Existing device credentials were preserved during installation. Closing the setup webpage/project does not stop the login agent.

Source implements scoped Claude permission/activity hooks and a portable MCP question tool. These have blocking/answer and protected-scope tests; this does not prove a live human permission grant or Codex's unavailable built-in owner callbacks. Files are local references, not native inline video payloads. See [integration limits](INTEGRATIONS.md), [remote/push configuration](REMOTE_ACCESS.md) and [implementation ledger](IMPLEMENTATION_STATUS.md).

```text
4ab90a716447571b88ae91cefffa2ce950ab0c47356c0afa95b2fb1a6506b4be  z-coder-debug.apk
5840bb37368468697b2d06782a32b33bf36c1df0aa07d238e19ba62b08f77070  z-coder-unsigned.ipa
```
