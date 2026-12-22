# Implementation status — 0.3.1 device-test release

December 12, 2026, America/Toronto. This ledger distinguishes source implementation, observed tests and remaining deployment/provider work.

## Delivered in this pass

- Version 0.3.1 adds an animated three-dot working bubble, foreground/reduced-motion adaptation, bottom-of-conversation anchoring for long replies, and return-to-latest controls while reading older messages.

- Restart-safe SQLite discovery/indexing of locally available Codex and Claude main conversations; partial records, rewrite detection, FTS, stable cursor paging and private-reasoning filtering.
- Original-session routing with transcript/runtime identity checks, dynamic moved/missing-source handling and protected-workspace enforcement.
- Device-scoped initial unread baselines, read markers and hide/restore tombstones.
- Native Android/iPad multi-computer profiles; secure credential/draft/file-draft metadata storage; independent presence states; offline entry/sending gates.
- In-app QR scanning and manual address + six-character alphanumeric fallback. Single-use five-minute challenges, global attempt throttling, 90-day device grants and independent revocation API. Expired QR and offline computer remain distinct.
- Paged native search/history, row- and byte-bounded message rendering, conditional authenticated reads, resume-to-latest, model/context/token diagnostics and real Codex/Claude quota windows with freshness.
- Verified standard Claude API-equivalent cost estimates/ranges for supported request models, plus a bounded background adapter for provider-reported Codex thread estimates. Current Codex test/current threads did not expose a cost; unknown costs remain unavailable.
- Server/native chunked attachment uploads, SHA-256 verification, restart-safe offsets, native draft retry/recovery and original-chat file references.
- Scoped Claude question, permission and activity hooks; explicit allow-once/deny without persistent permission-rule changes. Portable question MCP blocks for the mobile answer and returns that original tool result.
- Durable deduplicated message/question/usage/reset event feed, Android local actions/WorkManager and optional FCM adapter, Apple local categories/actions and optional signed-install APNs adapter.
- Codex banked reset availability/expiry display and explicit redemption with account-bound persistent idempotency keys/receipts. No automatic redemption or purchase.
- Private VPN address support, optional dependencies/configuration status, per-user login-agent installation with independent runtime/state in Application Support, native app icons and AMOLED/readable form design.

## Verification

The Python suite, shared contracts, builds and latest native UI evidence are recorded in [NATIVE_BUILD_RESULTS.md](NATIVE_BUILD_RESULTS.md). Live read-only checks found 42 main conversations, both providers' real quota windows and two Codex banked resets. A single-use code produced a device-bound grant; file chunks completed and were removed without sending any provider message. Protected-project capabilities remained read-only. New source checks did not redeem a real reset.

## Remaining requirements and honest limits

- A live Firebase project/service account and Apple APNs signing configuration are absent. Adapter/receiver source is implemented; end-to-end external push delivery is not validated. LiveContainer cannot receive remote push.
- Tailscale is not installed/signed in here. The clients accept its private IPv4 range and the server supports a VPN endpoint; cellular-away-from-home validation still needs the user's VPN setup. No public hosted relay has been implemented or deployed. The first remote architecture uses the private VPN instead of the earlier mandatory relay plan.
- Codex built-in question/permission callback ownership remains unavailable in the tested original desktop session. Portable MCP questions are a separate supported flow, not proof of those callbacks.
- Current SessionWatcher Claude telemetry does not expose personalized claimable promotions. Official Usage links are present; universal promotion/claim detection is not implemented.
- New Claude permission hooks need fresh project sessions and a live human approval validation. Hooks are installed in this project only; unrelated projects remain readable without adopting interaction hooks. The protected project is never enrolled for interaction.
- Files are local references, not native inline video/image payloads. Native cache files may be purged by the OS; if secure storage is unavailable in an unsigned/LiveContainer installation, connection/draft persistence cannot be guaranteed.
- Release-grade TLS enrollment/public relay, broad provider/version compatibility, multiple physical computers, signed-store distribution and the full physical battery/accessibility matrix remain production work. Legacy local prototype owner links do not have per-device expiry/revocation semantics.

This is ready for a broader device test of the local implementation. It is not a claim that every original production milestone or provider limitation has been solved.

## User feedback

- December 12, 2026: the pairing page button touched the QR card. Fixed in 0.4.0: the code, address and button now sit beside the QR with their own spacing.
