# Claude review brief — 0.3.1

Review the actual code and [implementation ledger](IMPLEMENTATION_STATUS.md), not a blanket completion claim. The user requested autonomous implementation followed by a full phone/iPad test. Source now includes discovery/indexing, native profiles/code pairing, resumable file references, usage/reset controls, scoped interaction hooks and optional push adapters.

Prior live evidence: native iPad text round trips to both original desktop test chats; a physical Android human Orange choice recorded in Claude's actual AskUserQuestion result. Codex's native question tool was unavailable in its test session. Current test evidence: Python service tests, shared Kotlin tests, APK/unsigned IPA builds, real quota reads, HTTP pairing/upload checks and read-only iPad/phone UI checks. See [build results](NATIVE_BUILD_RESULTS.md).

Prioritize these review risks:

1. Preserve original-session identity: Codex queues to the original thread without resume; Claude verifies workspace/session/PID start/socket ownership. Protected workspaces must reject every remote interaction, including portable MCP and hook paths.
2. Separate pairing-code expiry, device-grant expiry/revocation and connection loss. Treat the legacy owner link and trusted-LAN HTTP transport as explicit test compatibility, not production TLS enrollment. Check one-use races, brute-force throttling, token/device binding and secure native persistence.
3. Audit native async epochs, selection/navigation, file retry scopes, durable command IDs and unknown outcomes. Never retry an uncertain send as a fresh command or a banked reset with another idempotency key.
4. Inspect history compaction/rewrite, partial JSONL, pagination/unread baselines, bounded native rendering and metadata cache behavior. Unavailable source files must not redirect dispatch or masquerade as live sessions.
5. Check permission hooks: only explicit matching Allow once / Deny; no permanent rules/input rewrite; timeout falls back to desktop; first-decider host races remain provider-owned. This new hook has synthetic blocking/answer tests, not a live human approval proof.
6. Keep quota/context/cost separate. Counters may be unknown; cache/reasoning subsets must not double count; Claude cost bounds use request-specific model/rates. A reset deadline alone does not prove recovery. No reset has been auto-redeemed.
7. Review push privacy/configuration and what each native build can actually do. No Firebase/APNs credentials or tailnet login are present; LiveContainer remote push is unsupported. A generic APNs notification may require opening the app for full choice hydration. Claude promotions are not exposed by the current quota source.

Run `make test`, `sh scripts/build-apk.sh`, `sh scripts/build-ipa.sh`. Native integration checks are explicit opt-in and default to read-only. Never send to the protected Z-Tube conversation. Private reports, logs, connection keys, QR secrets, real IDs and artifacts stay outside Git.
