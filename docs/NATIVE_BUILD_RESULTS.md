# Native validation

## 0.4.0 (6), December 22, 2026

| Check | Result |
| --- | --- |
| Python tests | 156 passed |
| Shared Kotlin tests, including the pinned certificate | Passed |
| Android debug build; release build signed with a throwaway key | Passed; the release signature verifies and plain HTTP is off |
| iOS simulator build | Passed |
| iPad UI tests: keyboard shortcuts, pairing and usage, compact chat layout | Passed against demo data |
| iPad: right certificate connects, wrong one is refused | Seen on screen |
| iPad: portrait, landscape, dark mode, large text | Seen on screen |
| iPad: two photos from the gallery, 5.6 MB | Reached the Mac complete, and Retry works |
| Search across 100,000 messages | 4 to 7 ms; about 500 ms before |
| Android on a phone or emulator, including widget, tile, camera and update button | Not tested, only built |
| Camera on a real iPad | Not tested; the simulator has none |
| Phone alerts through Firebase, Tailscale, a second Mac | Not tested; they need your accounts and devices |

The iPad checks used demo chats on a test companion, never real conversations.

## 0.3.1 (5)

December 12, 2026, America/Toronto. This records a device-test release, not completion of all production/deployment milestones.

| Check | Result |
| --- | --- |
| Python service/domain/HTTP tests | 110 passed |
| Shared Kotlin JVM contracts/window tests | 10 passed |
| Android debug APK | Passed; 15,996,261 bytes |
| Unsigned iPhone/iPad IPA | Passed; 2,165,465 bytes |
| iOS simulator target | Passed |
| iPad pairing fallback + real usage UI | Passed, read-only |
| Compact iPhone pairing fallback + real usage UI | Passed, explicit accessible field labels |
| Latest-message opening + return from older messages | Passed on iPhone simulator with the original test chat; read-only |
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

Version 0.3.1 adds a three-dot working bubble in both native clients, static dots under reduced motion, and latest-message anchoring. The Apple regression check initially failed; it passed after scrolling was tied to actual content geometry instead of an early lazy-list request. Android compiled with the same bottom-anchor behavior; physical scrolling/animation checks remain part of device testing.

The native UI checks used only read-only screens and explicitly enrolled test identities. A screenshot review caught a glass form that blurred its content; the form now uses a solid readable surface, while navigation/controls retain glass. A details-navigation bug was fixed so opening diagnostics preserves the selected conversation. The compact phone test passed after explicit accessible labels were added. Earlier failing results are retained privately rather than represented as passes.

Private evidence is in `reports/mobile/ui-*.xcresult` and corresponding logs. Machine reports, actual session IDs, QR/code secrets, grants, transcripts and binaries are ignored by Git. The installed runtime/state/logs live under `~/Library/Application Support/ZCoder/`. Existing device credentials were preserved during installation. Closing the setup webpage/project does not stop the login agent.

Source implements scoped Claude permission/activity hooks and a portable MCP question tool. These have blocking/answer and protected-scope tests; this does not prove a live human permission grant or Codex's unavailable built-in owner callbacks. Files are local references, not native inline video payloads. See [integration limits](INTEGRATIONS.md), [remote/push configuration](REMOTE_ACCESS.md) and [implementation ledger](IMPLEMENTATION_STATUS.md).

```text
7a222309a0f8112b25ade2865d26ea15dff909134a1487ac08bc4356655ab67b  z-coder-debug.apk
3bdc777517ee0445f89c12f8f57477dfb2282049c2e915c780c26fcecb3f217f  z-coder-unsigned.ipa
```
