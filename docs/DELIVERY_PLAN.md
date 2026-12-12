# Z Coder delivery plan

Updated December 12, 2026 (America/Toronto). This is the ordered implementation checklist. [PRODUCT_PLAN.md](PRODUCT_PLAN.md) defines the full behavior; [MOBILE.md](MOBILE.md) describes the native build.

## Architecture and scope

Use three separate runtime components: the mobile apps, a companion running on each computer, and a small hosted relay. Code and provider credentials stay on the computers. A single companion serves all enrolled local projects. Closing the setup webpage is safe; stopping the companion makes the computer unreachable.

Use native Kotlin/Compose Android and SwiftUI iPhone/iPad, with Kotlin Multiplatform for shared rules/models. Z-Tube provides the reference for native platform separation, one version across platforms, repeatable APK/unsigned IPA scripts, and device-based validation. Its media engine, account configuration, signing keys, and unrelated product code are outside this project's scope. Reading that repository must not send messages to its existing Claude conversation.

Keep the existing Python prototype/provider adapters as the reference while building the persistent companion. Put the relay in its own deployable module with versioned JSON contracts. No relay deployment is needed to review the local native shell. Provider support must be capability-based: observing a chat, sending text, answering a native question, attaching a file, and granting an approval are separate capabilities, including across desktop/terminal/extension surfaces.

## Ordered work and acceptance

1. **Preserve the evidence and build foundation — started.** Keep the verified original-desktop text round trips and Claude native-question answer test. Introduce native app targets, common models, reproducible scripts, and one version file. Establish provider/version diagnostics. Acceptance: Python checks, shared Kotlin tests, APK and unsigned IPA build results are recorded honestly. A compiled app is not a live integration test.

2. **Define durable contracts and data storage.** Version computer/provider/session identities, public messages, events, question requests, command receipts, attachments, read cursors, visibility tombstones, usage snapshots, and capability flags. Every event has a stable ID and a sequence scoped to its stream. Commands have idempotency IDs and explicit accepted/failed/unknown outcomes. Use additive schema changes and replayable synthetic fixtures shared by both platforms. Acceptance: duplicates, restarts and two computers with the same session ID cannot collide.

3. **Make the companion discover and synchronize sessions.** Watch supported provider metadata and incrementally read only authorized public conversation data. Enroll projects without sending to them. Persist file offsets/cursors; handle truncation, compaction, partial JSONL writes, provider upgrades, and missing files. Acceptance: a new chat in an enrolled project appears automatically without interaction. An out-of-scope project remains read-only/un-enrolled until the user changes its grant.

4. **Connect the Android and iPad shells locally.** Replace sample repositories with authenticated companion endpoints. Implement Computers → Chats → Conversation, provider/search filters, previews, unread, drafts and truthful Working state. iPad gets an adaptive sidebar/list/detail layout. Acceptance: each client reads the same real chat and sends a deliberate test reply to the intended desktop test conversation. Remove the sample banner only when using a live repository.

5. **Add safe removal and large-history storage.** Implement archive/hide, restore, remove local downloads, and multi-select bulk removal. Store per-device visibility tombstones; discovery must not immediately resurrect a hidden chat. Removing a project group hides its current conversations with a clearly stated scope; unenrolling a project is a separate action that stops future syncing. Deleting the original provider conversation stays a separate confirmed capability and can remain unavailable. Stop/work-in-progress cancellation is never implied by Remove. Acceptance: hide/restart/resync/restore works and source transcripts remain intact.

6. **Implement pagination, virtualization and search.** Native lists render lazily from the first prototype, but that alone does not limit database/network memory. Add indexed cursor-based pages (initial defaults: 50 chat rows, 100 messages), bounded in-memory windows, bidirectional chat history, stable row keys and scroll anchors. Keep the newest visible message anchored during streaming; do not force-scroll someone reading older history. Index project/title/description on the companion and local database; debounce/cancel search and reject stale responses. Full history search loads targeted results, not entire transcripts. Acceptance: fixtures with 10,000 chats and 100,000 messages in one chat remain responsive with memory that plateaus; benchmark on real Android/iPad hardware.

7. **Connect usage and chat diagnostics.** Add the separate account Usage screen and conversation Details described below. Start with trusted read-only data; measure freshness, record the source and expose unavailable fields. Acceptance: reported zero, unknown, stale and estimated values remain distinguishable. Test compaction, cumulative provider totals, duplicate streaming events, account switches and account identity across computers. Reconcile a known test chat against provider output before presenting totals as reported.

8. **Implement pairing and computer identity.** A host creates a single-use five-minute QR, a phone creates a device key, and both bind the grant to the scanned computer fingerprint. Use short-lived access tokens, rotating/key-bound refresh and revocation. Setup UI can close after pairing. Pairing credentials live in OS secure storage. Acceptance: a consumed/expired QR cannot enroll a device; replay and revocation tests pass; ordinary token refresh does not demand another scan.

9. **Add remote transport and presence.** Deploy a small always-on relay only after the local flow works. Both computer and mobile initiate outbound authenticated connections; do not forward ports into the Mac. Keep chat payloads end-to-end encrypted with a reviewed, established cryptographic implementation, with relay metadata minimized. Presence uses the observer's receipt clock, grace periods and deduplicated transitions. Acceptance: phone on mobile data can connect, host sleep becomes Offline, flapping networks recover, and pairing expiry is distinct from network failure. Tailscale remains an undecided transport alternative, per the user's preference.

10. **Deliver notifications and direct actions.** Android FCM is the background wake mechanism; foreground sockets are tied to lifecycle. Add deep links to the exact computer/chat/request, inline text replies where supported, and a choice screen for longer/multi-select questions. Never map a generic notification reply to an approval. Minimal push payloads avoid exposing chat content by default. Revalidate trust, prompt expiry and host presence at action time. Acceptance: locked screen, Doze, app/process restart, duplicate delivery, stale links, offline computer and already-answered request tests on a physical Android device. APNs remains a native iPad adapter; LiveContainer cannot receive remote push.

11. **Complete native questions and approval capability gates.** Preserve the proven Claude hook bridge, add free-text answers only when its schema supports them, and resolve race/expiry/desktop fallback behavior. Codex native form resolution needs its own proof; ordinary text acceptance is insufficient. Each permission approval must display its real operation and scope and target the original callback. Acceptance: the user's chosen answer resolves the original tool request exactly once; unsupported surfaces visibly fall back to the desktop.

12. **Add attachments and ordinary chat polish.** Use system pickers, emoji keyboards, resumable bounded uploads, checksums, safe generated filenames and a per-session inbox folder on the computer. Show upload progress/cancel/retry and provider-specific attachment support. Receiving a file does not prove the model consumed it; show Delivered to computer separately from Attached to conversation. Acceptance: a real image, file and supported video workflow; invalid paths, quota limits, interruption and unsupported types handled correctly.

13. **Prove multiple real computers and performance.** Add a second actual computer, account deduplication where identity is verified, concurrent chats, revocation from one phone, and host restarts. Measure startup, frame pacing, database size, long-history memory, reconnect latency, notification latency and battery. Test dark/light, font scaling, TalkBack/VoiceOver, reduced motion, narrow iPad windows and keyboard use. Acceptance: no cross-computer commands or false online state; cache growth remains bounded and scrolling remains usable under active streaming.

14. **Package, review and release.** Package the companion with user-level start-at-login/status/uninstall. Keep development and production relay environments separate. Publish documented build artifacts and a compatibility matrix, retain previous known-good artifacts, and run a security/reliability review. Android first; iPad foreground functionality is developed alongside it, with push validated separately on a supported signed install. The full app is ready only after real-device/remote tests, not merely compilation.

## Chat Details: what each conversation shows

| Field | Meaning and source rule |
| --- | --- |
| Identity | Computer, provider, project/worktree, chat title and provider session ID |
| Execution | Provider surface/version, model when reported, Working/idle/request state, last activity |
| Context | Current used tokens and effective window/capacity when available; percentage only if both measurements are compatible |
| Tokens | Input, output, cache read/write and reasoning where reported; expose provider-specific inclusion rules rather than summing overlapping counters |
| Cost | Reported estimate or calculated API-equivalent estimate, currency, pricing version/date, coverage and basis; otherwise Unavailable |
| Health | Latest sync, telemetry measurement time/source, stale flag, supported actions and last delivery error |

Context occupancy is not cumulative chat token consumption. Compaction can reduce the current context while lifetime usage increases. Do not divide all-time tokens by the context window. A provider may report usage only for the latest request, the active process, or a subset of tools/subagents; display scope and coverage.

Prefer authoritative cumulative totals when available; do not add the same total after every replay. For per-request usage, deduplicate by stable request ID; streaming chunks may repeat cumulative counters. Cache reads/writes and reasoning may already be included in another total. Never calculate a reassuring zero because counters are absent. If an estimate covers only part of the conversation, label it Partial rather than displaying a complete total.

API-equivalent cost is not the amount charged for a Claude/Codex subscription. Record model-specific input/output/cache rates, currency and pricing date; no hand-waving tokens × one rate. Unknown model, cache billing, contracted rates, residency charges or incomplete usage must produce an unavailable/partial estimate as appropriate. No billing claim comes from SessionWatcher's unrelated OpenAI API account.

## Usage screen: Claude and Codex accounts

The user-requested SessionWatcher MCP inspection confirmed account identity/label, provider, quota windows, used/remaining percentages, reset timestamp, window duration, pace/possible exhaustion, update timestamp, age and stale status. Its three MCP tools do not expose every chat's tokens/context/cost. Treat it as an optional read-only data source, not a required installed dependency or evidence of a public universal provider API.

Show provider/account cards with the reported windows (commonly five-hour and weekly), progress, reset in the phone's timezone, last refreshed, source and stale/error state. Window names/durations come from data. A pace forecast is an estimate, not a guaranteed exhaustion time. Refresh once per active account with backoff and bounded cadence; do not poll once per chat or continuously from a sleeping phone. A failed refresh retains last-known data with a stale marker; it does not reset usage to zero.

Direct provider adapters are preferred when supported and authorized. Codex documents `account/rateLimits/read`, `account/rateLimits/updated`, `account/usage/read` and `thread/tokenUsage/updated`. Availability still depends on the installed version, authentication and access to the existing desktop owner; starting a new app-server is not proof that it can observe that owner's sessions. [Codex App Server](https://learn.chatgpt.com/docs/app-server)

Claude documents subscription usage separately from locally estimated session API cost. Its locally calculated cost figure is not authoritative subscription billing. Evaluate supported status-line/hooks/local telemetry and any authorized account-usage interface separately, without assuming subscription-window APIs exist just because a third-party app can display them. [Claude Code usage and costs](https://code.claude.com/docs/en/costs)

Account IDs returned by one local tool may only be meaningful on that computer. Do not merge accounts from two computers just because both are named `codex` or `CL1`; do not sum their quota percentages either. Link verified canonical account identities when available; otherwise show their source computer and allow explicit account association later. Preserve different quota buckets/models under one account where provided.

## Current implementation boundary

Version 0.2.0 connects both native apps to the enrolled real desktop test chats. The native iPad composer round trip passed for Claude and Codex; a compact iPhone conversation/keyboard check also passed. The clients use lazy lists, cursor-based history pages, a bounded 600-message window, lifecycle-aware foreground refresh, persistent local hide/restore and explicit send receipts/uncertain-delivery guards. The bridge still scans a bounded transcript; database-backed sync, automatic scoped discovery, production QR enrollment, relay, provider telemetry collection and push remain later steps. The SessionWatcher normalizer accepts an explicitly supplied snapshot; it does not silently read credentials or install background collectors. Physical Android/iPad/LiveContainer tests remain the user's next check.
