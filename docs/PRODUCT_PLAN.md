# Z Coder: multi-computer Android and iPad plan

This is the current product direction, incorporating the user's December 12 requirements. Earlier documents record the proof-of-concept investigation; this document supersedes their single-computer scope.

The ordered implementation checklist, including large histories, removal and account/chat telemetry, is in [DELIVERY_PLAN.md](DELIVERY_PLAN.md). The native Android and iPad starter and build instructions are in [MOBILE.md](MOBILE.md).

## Product and proven starting point

Think of a messaging app whose contacts are coding sessions on your computers. Computers → conversations → chat is the primary flow. Each computer owns its projects, files, accounts, tools, and permissions. Connecting a phone does not move code execution to a cloud platform.

The prototype has verified local text submission/reply observation for existing Codex and Claude Desktop conversations. The human also selected Dark in the prototype UI and Claude received the native AskUserQuestion tool result and continued. Codex native form responses, general permission approvals, media injection, remote pairing, push delivery, and automatic discovery are not yet proven production features.

## Decisions and corrections to the initial idea

The setup webpage can close after QR pairing. A small background **companion service must remain running on every connected computer**. Without it, the phone cannot observe or control local work. Install it as a user-level service with start-at-login, restart, status, and uninstall controls; do not require a project-specific web server for every repository.

Pair once per phone/computer relationship. Ordinary reconnects and expiring short-lived access tokens should refresh automatically. Require another QR only for revoked/lost identity, reinstallation, or an optional enrollment-expiry policy. A persistent authenticated connection is reasonable; an indefinitely valid bearer key is not. The prototype's reusable connection key/QR is temporary and will be replaced.

Connection health and trust are different states. “Offline” means the service cannot be reached; “Pair again” means the relationship cannot authenticate. Showing a QR will not wake an offline computer or fix its Wi-Fi. This distinction prevents unnecessary trips to the desktop.

## Pairing and device management

1. Install/start companion. It creates a stable computer ID and a long-term identity key in the OS secret store.
2. Open its setup page or tray menu, choose Add phone, and show a single-use QR expiring in five minutes.
3. Android scans with camera permission requested in context. Provide a paste/code alternative.
4. QR contains protocol version, computer ID, identity fingerprint, pairing challenge, endpoint/relay reference, and expiry. It never contains provider credentials or an enduring access token.
5. Phone creates its own key in Android Keystore (iPad uses Keychain), verifies host identity through the scanned fingerprint, and completes an authenticated TLS enrollment. Show the enrolled device on the computer; permit revocation there.
6. Store separate grants for every device/computer pair. Use short-lived access tokens with key-bound refresh/rotation and reuse detection. Initial proposed access lifetime: 15 minutes. Device enrollment persists until revocation; offer an optional inactivity expiry rather than mandatory scans every few days.
7. Scope synchronization by project and scope actions separately from observation. Discovery does not itself send anything to a chat. Revoking a device invalidates refresh, active connections, notification actions, and pending remote commands.

Phone supports add, rename, remove, reorder, and reconnect computers. Removing a computer from the phone does not delete its projects or provider conversations. No hostname, chat title, or basename is an identity: `(computerId, provider, sessionId)` is the durable chat key.

## Computer health and offline behavior

| State | Display | Action |
| --- | --- | --- |
| Online | Green dot + Online | Open conversations |
| Connecting | Neutral progress + Connecting | Wait/cancel |
| Reconnecting | Amber indicator + Reconnecting | Automatic retry; view details |
| Offline | Gray indicator + last seen | Connection details; no chat entry |
| Pairing required | Amber icon + Pair again | Scan a fresh QR |
| Revoked | Revoked label | Explicit fresh enrollment if wanted |

Per user instruction, offline/reconnecting computers cannot open their chat list or conversation. If a computer disconnects while a chat is open, freeze actions immediately, preserve its draft, and show a blocking connection state with Back. A notification targeting an offline computer opens that computer's connection page and retains the destination until it reconnects. Optional read-only offline history is a later preference, not the default.

The host maintains one outbound relay connection, reporting availability on change and periodically. Initial tunable values: heartbeat every 20 seconds; stale after 45 seconds; offline after 120 seconds. The observer uses its own monotonic receipt time. A server restart starts presence as unknown; it cannot reuse persisted monotonic timestamps. False online state from stale sockets is forbidden.

Reconnect uses capped exponential backoff with jitter and network-change hints. Notify only on meaningful transitions, with a grace period and deduplication. A phone with no internet cannot receive an immediate offline alert; its own status shows network unavailable. Only an independent always-on observer can notify a sleeping phone that a computer disappeared.

## Chat list and conversation

### Distinguishing QR expiry, offline status, and expired pairing

These use different icons, titles, recovery actions, and semantic states, not just different colors. A QR is a temporary enrollment challenge; pairing is a persisted trust relationship; presence is whether the computer is reachable.

| Situation | Visual treatment and exact wording | Primary action | Meaning |
| --- | --- | --- | --- |
| QR valid | Crisp QR; neutral countdown “QR expires in 04:32” | Scan QR | New device can pair |
| QR about to expire | QR retained; amber clock badge; “QR expires in 00:30” | Generate new QR | Challenge has little time left; computer status is unchanged |
| QR expired | Replace scan area with clock icon and “QR expired”; remove scannable code | Generate new QR | Old challenge is invalid; existing paired devices remain connected |
| QR already used | Checkmark and “Device added”; QR removed | Done | Single-use challenge consumed successfully |
| Mac offline | Gray computer icon/status dot; “Mac offline”; “Last seen 5 minutes ago” | Connection details | Keep trust; retry network automatically; block chat entry |
| Reconnecting | Amber connection/progress icon; “Reconnecting to Mac…” | Connection details | Network recovery in progress; no QR forced |
| Pairing expired/revoked | Key/device-trust icon; “Pair again” plus reason | Scan new QR | Authentication relationship is no longer valid; network retries cannot fix trust |

Show the computer's own status above the pairing panel: an expired QR can coexist with a green Online label. If the Mac is offline, generation of a fresh host QR is unavailable until its companion is reachable. Do not show a camera as the primary cure for an offline Mac. QR expiry does not emit a “computer disconnected” notification. Announce countdown milestones accessibly without reading every second aloud; respect reduced motion.

These are design specifications, not rendered mobile screens yet. `PairingCodeState` and `ConnectionState` are separate foundation types, with tests proving that one does not imply the other.

## Conversation details

Each computer's conversation list has search and All / Claude / Codex filters, plus optional Unread and Needs you filters. Search title, project name/path label, and description; multiple words can match across these fields. Use local indexed metadata for instant results, with paginated history search later.

Rows show provider icon/name, project, chat title/short description, last public message, timestamp, activity state, unread dot/count, and an attention marker for a pending question. No expensive AI-generated summary on every update: use provider titles, user labels, and existing previews first. Project grouping can retain worktree identity without splitting one repository into unrelated projects.

Read markers are per client device and chat, updated only while the conversation is visibly read. Replayed/duplicate messages do not create new unread counts; events need stable IDs and host-local sequence numbers. Returning to the list preserves search, filter, and scroll position.

Conversation supports text, emoji through the system keyboard, multiline drafts, copy, readable code blocks, and expandable activity. Distinguish Submitting, Queued, Provider accepted, and Outcome unknown. Never auto-repeat ambiguous instructions. Use authoritative events for Working/Typing; file changes can provide “Activity detected” but cannot prove the LLM is typing. If an adapter cannot observe typing reliably, omit the indicator or show Working. Never animate a false typing indicator after a disconnect.

For native questions, show real choices, multi-select where supported, free text only where supported, and Submit answer. Preserve selections during new events; do not reorder controls beneath a finger. Expired/already-answered prompts become inert with an explanation. Map every answer to the exact native callback, session, turn, and schema version. Codex's native callback remains a separate integration gate. Permission approvals have their own operation/scope review and must not be inferred from a chat “yes.”

## Removal, scale and diagnostics

Support reversible local removal/archive and bulk selection without deleting original desktop conversations. Persist per-device visibility tombstones so resync does not immediately restore removed rows. Clear downloaded history separately from hiding a conversation; unenroll a project separately from removing its visible rows. Provider-side deletion requires a distinct supported action and explicit scope. Removing a chat does not cancel its running work.

Chat Details shows provider/model/project/computer identity, current context occupancy when available, input/output/cache token breakdown, API-equivalent cost estimate with its basis, supported actions and sync/telemetry freshness. A separate Usage screen shows account-level Claude/Codex windows and reset times. Unknown, stale, partial and estimated values must be labeled; subscription limits, current context and accumulated token usage are distinct measurements. See [delivery plan telemetry rules](DELIVERY_PLAN.md#chat-details-what-each-conversation-shows).

Virtualized native rendering must be combined with indexed cursor pagination and bounded caches, including chat message history. Stable identities, scroll anchoring during streaming, canceled obsolete searches and bounded Markdown/media rendering are required before large-history acceptance. Benchmark synthetic 10,000-chat lists and a 100,000-message chat on real devices; merely declaring a lazy list is insufficient.

## Media and attachments

Use Android's system photo/file pickers and iPad's corresponding pickers. Stage images, video, and arbitrary files in an isolated per-computer/per-session attachment folder using generated names, MIME validation, checksums, configured size/quota limits, and resumable uploads. Preserve original filenames as metadata only; never accept a client-controlled filesystem path or automatically open/execute a file.

Stages: selected → uploading → stored on computer → submitted to provider → accepted/unsupported. Retry uploads independently from agent prompts; deduplicate by upload ID/checksum. Generate thumbnails locally, lazy-load previews, avoid autoplay, and offer explicit cancellation and cleanup/retention controls.

Saving an attachment on the computer does not prove a provider can consume it. Negotiate capability per provider/surface: images may be attachable; a file may need a supported local-file reference; video understanding is not guaranteed. Unsupported combinations show a clear state before sending. Do not silently discard attachments or pretend a video was understood. LiveContainer file-picker behavior needs its own compatibility test.

## Notifications and background actions

Channels: Questions, Permission requests, Failures, Finished, and Computer connection. Default urgent alerts are questions, failures, trust-required changes, and confirmed offline transitions. Completion alerts and every-assistant-message alerts are configurable per computer/project/chat. Group by conversation, suppress alerts already read in foreground, support mute/quiet hours, and send at most one alert per event identity.

Android uses FCM rather than a permanent background WebSocket or frequent polling. Foreground uses a live event stream; background relies on push and bounded scheduled synchronization. Push is best effort: OEM restrictions, force-stop, network loss, and denied permission must remain visible in notification health.

Text notifications can offer RemoteInput reply when authorized. Arbitrary option lists open a compact question screen; a small number of direct actions may be offered only when fully representable. Sensitive permission approvals require unlock and an explicit operation review. Notification taps/deep links include computer/provider/session/request identity and revalidate state before showing actions. Stale actions can never resolve a different request. A changed choice schema invalidates the old form.

Default lock-screen text is generic. Push payloads carry minimal opaque references; previews are an opt-in. Persist notification outbox, delivery attempts, deduplication keys, and action receipts. “Sent to FCM” is not “seen on phone.” When the computer is offline, reject state-changing notification actions rather than silently queueing them indefinitely.

## Backend and remote access

Recommend a small self-hostable relay/control service for reachability, device enrollment metadata, presence, push dispatch, and notification actions while the mobile app sleeps. Each computer connects outward, avoiding home-router port forwarding. The relay never executes project commands or holds provider login credentials.

Use WSS/HTTPS, per-device authorization, persistent state and outbox storage. Conversation/attachment content should be encrypted between trusted endpoints before public relay use; use a maintained, reviewed protocol/library and cross-platform interoperability tests, not custom encryption. This security gate precedes exposing the prototype remotely. Decide exact library/deployment in that milestone. Backend storage of unread/action metadata is distinct from storing transcripts; minimize both retention and logs.

Render Free is acceptable for development but not the reliability target: it sleeps after 15 minutes of inactivity and has cold starts. In particular, when the last computer goes offline, inbound heartbeat traffic stops precisely when a reliable offline observer is needed. Do not rely on a free process staying alive, or add artificial keep-alive traffic to evade limits. Choose an always-on paid instance or an existing always-on host with durable storage when enabling standing alerts. No cloud resource is provisioned by this plan. [Render free-service behavior](https://render.com/docs/free)

Direct LAN/private-network transport remains useful for development and as a later optional mode. It cannot alone provide authoritative background offline alerts without an independent observer. The user previously deferred Tailscale; this plan does not install or require it without revisiting that preference.

## Android, iPad, and implementation architecture

Adhaan and Awake (`z-qr-alarm`) use native Kotlin/Compose Android. Keep that native Android approach. Use Kotlin Multiplatform for shared domain, connection state, wire models, repositories, search/unread rules, and retries; use Compose on Android and SwiftUI on iPad. Platform adapters own QR scanning, pickers, secure storage, push, notification actions, and app lifecycle. This preserves familiar Android conventions while avoiding a later rewrite of the hard synchronization rules. KMP supports shared logic with native UIs. [KMP overview](https://kotlinlang.org/docs/multiplatform/kmp-overview.html)

Start the platform boundary and iPad wire-compatibility fixtures alongside Android; ship/test Android first. Existing Java/Android toolchains from other repositories must be located or installed before claiming APK builds; early prototype success is not an Android build. The current Python provider adapters remain the proven reference, and can be packaged/refactored into a companion before considering a language rewrite. The relay can be a small TypeScript service. Versioned JSON contracts and fixtures connect them; do not share raw provider DTOs with UI code.

Suggested boundaries: `mobile/shared`, `mobile/androidApp`, `mobile/iosApp`, `companion/domain`, `companion/providers`, `companion/storage`, `relay`, `contracts`, `prototype`, `tests`. Keep UI functions stateless where practical; provider quirks and transport state never leak into screen code.

**LiveContainer limitation:** remote push is explicitly unsupported, not merely untested. Keep the APNs adapter in the iPad build for a supported signed installation, but show notification capability as unavailable in LiveContainer. Foreground chat/question flows can still be developed there. Local alerts are not a replacement for remote background push. LiveContainer also warns that guest-app isolation differs, so do not assume normal Keychain/storage protections without testing. [LiveContainer limitations](https://github.com/LiveContainer/LiveContainer), [Apple FCM/APNs setup](https://firebase.google.com/docs/cloud-messaging/ios/get-started)

## UI/UX and performance contract

UI/UX Pro Max's specific Chat & Messaging product match recommends minimal layout and micro-interactions. Its broader generator returned a marketing layout, which was rejected. Retain the existing readable neutral/blue theme, semantic green/amber/gray statuses, and full light/dark support; use original branding rather than cloning WhatsApp assets.

Phone: Computers list → Chats list → Conversation; Scan QR is the add-computer action. iPad: adaptive computer sidebar, chat list, and detail panes, collapsing to the same navigation on narrow windows. Computer rows show name, connection text/dot, last seen, and attention count; chat rows favor useful text over decorative cards. Pairing/reconnection are dedicated simple flows. All user-visible states include loading, empty, partial, error, offline, revoked, expired request, upload failure, and successful answer.

Use platform-native motion with short transitions, state-preserving navigation, subtle arrival animation, and reduced-motion support. Never animate each token, reshuffle selected rows, autoplay video, or use indefinite decorative pulses. Minimum 48dp Android targets, scalable typography, visible focus, TalkBack/VoiceOver order, 4.5:1 normal text contrast, and status labels alongside colors.

Virtualized lists, indexed search, bounded caches, thumbnail decoding off the UI thread, coalesced text deltas, event-driven file observation, and bounded event replay keep resource use predictable. Only active foreground screens maintain live subscriptions; no per-chat background socket, no continuous camera after QR scanning, and no polling every computer from a sleeping phone. Preserve drafts locally and perform attachments in bounded/cancellable background work. Measure battery, scroll jank, startup, long-history memory, and reconnect latency on physical devices.

## Useful additions

Add a global **Needs you** inbox across computers, pinned chats, per-chat mute/quiet hours, notification privacy controls, a device-revocation list, and connection diagnostics with last successful contact. These directly reduce interruptions. Add exportable sanitized diagnostics and provider compatibility status for maintenance. Defer voice calls, a remote file editor, Git controls, AI-generated summaries on every message, and other features that turn this into an IDE.

## Delivery milestones and acceptance

1. **Domain/contracts foundation — started:** computer-scoped identities, connection-state evaluation, chat-entry gating, search/filter rules, and durable per-device read cursors. Tests must distinguish network loss from lost pairing and isolate two computers with identical session IDs.
2. **Discovery and sync:** enumerate provider metadata, support scoped project enrollment, publish normalized events/history, and show a newly opened chat automatically. Discovery must not send messages. Persist cursors and survive process restart, incomplete records, and duplicate replay.
3. **Native Android vertical slice:** computer list, chat search/filter, history/reply, unread markers, working/question state, QR enrollment. Acceptance is an APK used on the phone against two separately identified host fixtures and at least one real host. Begin iPad models/adaptive UI parity at the same time.
4. **Remote trust and transport:** short-lived single-use pairing, signed identity verification, rotating credentials, revocation, reconnect, encrypted relay/direct transport, and offline gating. Test mobile data with Wi-Fi off and stale notification links. Never publish the current HTTP prototype.
5. **Background notifications/actions:** deployed always-on presence observer, FCM delivery and action routing, question-choice mini-screen, channels, quiet hours, offline/reconnected notifications, and duplicate suppression. Test locked-screen/Doze and restart on real Android hardware. iPad push stays implemented but explicitly unavailable in LiveContainer.
6. **Interaction/media parity:** finish Codex native callbacks, bounded approvals, images/files/video capability negotiation, quotas, resumable transfer, and cancellation. An unsupported provider/surface remains visibly unsupported rather than blocking every other feature.
7. **Reliability and iPad:** verify a second real computer, slow/flapping networks, credential expiry/revocation, provider upgrade, host sleep, stale prompt races, large histories, accessibility and performance. Package companion auto-start/uninstall and signed app artifacts. LiveContainer foreground compatibility and normal signed-iPad push are different test tracks.

The full scope is substantially larger than the initial prototype. Deliver each milestone with a testable artifact instead of promising all features in one release. The native 0.2.0 Computers/Chats shell now connects to the enrolled live conversations and has passed original-desktop round trips in the iPad simulator. The next concrete deliverables are physical-device feedback, automatic scoped discovery and database-backed synchronization; production pairing and remote notifications follow their own acceptance gates.
