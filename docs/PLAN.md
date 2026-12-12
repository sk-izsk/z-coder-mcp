# Implementation plan

For the current expanded multi-computer Android/iPad scope, follow [PRODUCT_PLAN.md](PRODUCT_PLAN.md). This document retains the original prototype investigation and estimates; those estimates do not cover the expanded product.

**December 12 update:** local text delivery and reply observation passed in both existing desktop test sessions. At the user's request, a small Python/browser prototype was built before the proposed production stack. Its actual composer sent messages to both desktop apps and displayed their replies. See [prototype scope and test instructions](PROTOTYPE.md). The user deferred the remote-network choice and confirmed Google Play services on the phone. Computer identity is retained from the start for future multi-computer support.

## 1. Product outcome and current verdict

The user normally works in the official Codex and Claude Code desktop applications. The product should automatically collect connected coding sessions into one Android app, organized by project, so the user can leave the desk, follow progress, answer questions, review approvals, and continue conversations. The official desktop applications remain the place where the user starts and manages work.

The mobile UI, local companion service, synchronization, and notification system are conventional engineering. The uncertain part is independent access to the **same live session** owned by each desktop application. Existing provider SDKs and first-party remote features do not establish that contract for a third-party client.

Recommendation: proceed with a bounded feasibility phase. Commit to a full build only after both desktop integrations pass. A useful monitoring-only product may still be possible if control fails, but it would be a reduced scope requiring a product decision.

## 2. Scope

| Capability | Initial target | Acceptance condition |
| --- | --- | --- |
| Session discovery | Both desktop apps, local sessions | A desktop-created session appears without launching it through our service |
| Project organization | Repository plus worktree plus computer | Sessions with identical folder names never merge accidentally |
| Conversation | User/assistant messages and supported tool activity | The user can read the context preceding a request |
| Progress | Working, waiting, finished, failed, unknown | Labels come from observed events; no invented completion percentages |
| Questions | Choice and free-text answers | The original session receives the answer and continues |
| Approvals | Review, allow once, reject where supported | The provider confirms resolution; desktop and phone agree |
| Follow-up chat | Send a message to the same session | The message is visible in the desktop conversation |
| Notifications | Questions, approvals, failures, optional completion | Tapping opens the correct request and verifies its current state |
| Reconnection | Phone network changes and companion restarts | History catches up without duplicated messages or approvals |
| Existing history | Supported sources, paginated | Missing or partial history is clearly identified |

Observe active and newly created sessions after a one-time connection setup. Historical import is separate from live discovery. Some apps may require a session restart or opt-in setting; record this rather than promising zero setup.

macOS is the first host because it matches this workspace. Android is the only initial mobile target. Terminal-created sessions get explicit compatibility tests after desktop support. The extensible architecture can accommodate IDEs, Windows, and multiple computers later; it does not establish universal compatibility today.

General Claude chat, Cowork, general ChatGPT chat, and cloud-executed coding sessions are outside the first release. A local collector cannot automatically see every cloud conversation. Attachments, editing files from the phone, Git operations, model switching, and creating new sessions can follow later.

## 3. Evidence informing the approach

Codex documents an App Server with thread/turn operations, streamed events, approvals, and local transports. Stored history and a live session are different: reading or resuming a thread in a separate process is not proof of attaching to its current owner. [Codex App Server](https://developers.openai.com/codex/app-server/)

Claude Desktop documents connecting local Code sessions to its Remote Control surfaces. Claude Code hooks offer lifecycle signals and some interaction handling, but their availability and behavior must be tested inside the actual desktop host. An independent general message submission API has not been established in this research. [Claude Desktop](https://code.claude.com/docs/en/desktop), [Claude hooks](https://code.claude.com/docs/en/hooks)

T3 Code's architecture separates clients from the computer executing the work and isolates provider protocols behind adapters. Those are useful patterns. Its server owns provider processes, which differs from attaching to sessions already owned by official desktop applications. We will use it as a reference, without requiring its UI, runtime, or a fork. [T3 architecture](https://github.com/pingdotgg/t3code/blob/main/docs/internals/01_architecture.md)

See [the evidence and experiment matrix](FEASIBILITY.md) for the precise limits of these findings.

## 4. Architecture

```mermaid
flowchart TB
    C[Official Codex desktop app] <--> CA[Codex adapter]
    A[Claude Desktop: Code] <--> AA[Claude adapter]
    CA <--> B[Local companion service]
    AA <--> B
    B <--> D[(Local state and event journal)]
    B <-->|Authenticated HTTPS and live events over private network| P[Android app]
    B -->|Opaque alert reference| F[Firebase Cloud Messaging]
    F -->|User-visible notification| P
```

The adapter arrows are proposed integration boundaries, conditional on feasibility. They are not claims of working desktop APIs.

The companion observes supported provider events, maintains a normalized session index, serves history, and routes explicit actions. It does not replace the agent runtime. Provider permissions and tool execution stay with the existing desktop session. Project files and provider login credentials stay on the host.

The phone keeps a limited local cache and renders state. It does not infer whether a command succeeded just because the network request completed. The provider owns execution state; the companion owns synchronization state and command receipts.

MCP can optionally expose an explicit `notify_phone` or `ask_on_phone` tool. It is not the primary synchronization mechanism: a model calling an MCP tool does not guarantee complete history, every approval, or arbitrary input into the desktop's current conversation. Do not rely on an instruction telling the model to remember to notify the user.

## 5. Proposed technology choices

These are recommendations for a blank project, not descriptions of an existing stack. Pin current stable dependencies when implementation begins.

| Component | Proposal | Reason |
| --- | --- | --- |
| Android UI | Kotlin, Jetpack Compose, Material 3 components | Native navigation, notification integration, text scaling, accessibility |
| Android state | ViewModels, coroutines, StateFlow | Lifecycle-aware streams and predictable UI state |
| Android cache | Room | Paginated history, drafts, synchronization cursor, command receipts |
| Android networking | OkHttp HTTPS/WebSocket | One transport stack for requests and live events |
| Local service | TypeScript on a supported Node.js LTS | Practical fit for JSON protocols, hooks, and provider adapters |
| Local persistence | SQLite with migrations | Simple deployment and transactional event/command storage |
| Wire contract | Versioned JSON Schema; generated Kotlin/TypeScript types where useful | Independent app/service upgrades and compatibility tests |
| Host operation | Foreground process for prototype; macOS LaunchAgent for installed version | Easy diagnosis first, then automatic restart and login startup |
| Away-from-home networking | Tailscale initially; application authentication still required | Avoid maintaining a public relay for one personal installation |
| Background alerts | FCM, with server credentials held on the computer | Android background delivery without a permanent phone socket |

Tailscale is a networking dependency, not a place where coding runs. Its documented setup connects devices into a private network. A self-managed WireGuard alternative can be evaluated if avoiding an external coordination service is important. [Tailscale quickstart](https://tailscale.com/kb/1017/install)

Prefer a small Android project with `app`, `domain`, and `data` modules initially. Put presentation and design components under `app`; extract feature modules only when they help. Domain models and action rules stay independent of Android, database, and networking classes. Repositories implement domain interfaces; ViewModels render state rather than containing provider logic.

Suggested implementation layout, to create after feasibility passes:

```text
apps/android/{app,domain,data}/
apps/companion/src/{api,pairing,events,commands,notifications,storage}/
packages/contracts/
packages/adapters/{codex,claude}/
experiments/desktop-interop/
tests/fixtures/
docs/
```

## 6. Provider adapters and capability negotiation

Each adapter reports `readHistory`, `observeLive`, `answerQuestion`, `decideApproval`, `sendMessage`, `steerTurn`, and `interruptTurn` separately. Include provider runtime version, desktop version if known, connection generation, supported request kinds, history completeness, and any experimental status.

An action is exposed only when supported by the attached session, not merely by the provider brand. Some sessions may permit observation while others permit replies. If a version update breaks attachment, keep cached history available and disable actions with a useful explanation.

Adapter interfaces should cover discovering sessions, reading paginated history, subscribing to activity, retrieving pending requests, executing a typed command, and reconciling after connection loss. Persist stable provider identity plus computer identity; never route by chat title, project basename, window position, or the currently focused window.

Do not edit provider databases or transcript files to inject messages. Do not automatically resume a live thread in a second process. A controlled handoff would require a separately proven ownership protocol and would be described as a different mode.

## 7. State and synchronization contract

Core records:

| Record | Essential fields |
| --- | --- |
| Computer | Stable ID, display name, connection state, last seen |
| Project | Host ID, canonical workspace path, optional repo/worktree mapping, user label |
| Session | Provider ID, provider session ID, project ID, title, capabilities, status, observed timestamp |
| Message/item | Stable item ID, role/type, content blocks, source timestamp, completion state |
| Request | Request ID, session/turn identity, kind, original action/input digest, choices/schema, expiry, resolution |
| Command | Client command ID, target, expected request/session revision, state, provider receipt if available |
| Event | Host generation, monotonic sequence, session ID, type, schema version, payload |

Worktree sessions remain distinct but can be grouped under their repository. Avoid reconstructing a provider's private project catalog from guesses. When the source lacks an item ID, derive a stable observation key from its documented location/offset and generation; do not deduplicate repeated chat text by content alone.

Proposed API, owned by this project rather than either provider:

```text
GET  /v1/computers
GET  /v1/sessions?projectId=...&cursor=...
GET  /v1/sessions/{id}/items?before=...
GET  /v1/sessions/{id}/requests
POST /v1/commands
GET  /v1/commands/{commandId}
GET  /v1/snapshot
WS   /v1/events?after=...
```

An event journal and current projections commit together. A phone reconnects with its last durable cursor; it advances the cursor only after applying the event transactionally. If the replay window has expired, use a snapshot with its cursor and then replay subsequent events. Snapshot creation must not introduce a gap between the snapshot and subscription.

Keep session status and connection health separate. A disconnected phone cannot know an agent stopped. Render “Last seen working” with a timestamp. An assistant saying “done” is not necessarily an authoritative turn-completed signal.

Stream coalesced text updates while retaining final message content. Pagination and virtualized lists keep large histories usable. Treat raw tool output and external Markdown as untrusted display content. Show public conversation content and supported activity summaries; do not surface hidden reasoning or dump credential-bearing logs.

## 8. Sending messages and answering requests

The phone assigns a command ID before sending. The service stores a receipt before dispatch and records each state transition: `received`, `dispatching`, `accepted`, `confirmed`, `rejected`, or `unknown`. A successful HTTP response can mean receipt recorded; it must not falsely mean the agent accepted the message.

Deduplicate retries at the service. Where a provider supports idempotency or receipt lookup, use it. Where it does not, a crash after dispatch but before acknowledgement produces an **unknown outcome**. Reconcile from authoritative history/receipts when possible; otherwise ask the user to inspect the conversation. Never automatically repeat an ambiguously delivered instruction.

Serialize the companion's commands per session. This does not serialize actions coming from the desktop: the adapter must also honor provider ownership and resolution events. If desktop and phone answer together, the provider's accepted resolution wins and the phone shows “Already answered on computer.” Local locking alone cannot guarantee this.

For each approval, bind the decision to the exact request identity, turn, session, action digest, and connection generation. Revalidate immediately before dispatch. Reusing a stale notification must never approve a new action. An approval stays pending until the provider confirms resolution. On timeout/disconnection, never auto-allow.

Keep free-form questions, structured question forms, permission prompts, and plan approval distinct. A message saying “yes” is not sufficient authorization for an unrelated permission request. Do not invent broader approval options than the provider offers. Initial UI prefers “Allow once” and “Reject”; persistent permission changes are deferred.

When busy, provide “Send after current turn” only if queue semantics are proven. Offer a separate “Send now”/steer action only for adapters supporting it. Otherwise preserve the draft and explain when sending becomes available. No imitation of queueing by starting a parallel runtime.

## 9. Notifications and networking

Use a foreground WebSocket for live activity and FCM for alerts while the app is backgrounded. Android can suspend background work, so an always-open phone socket is not a reliable notification design. FCM high-priority messages are intended for timely user-visible notifications and can be deprioritized if used without producing them. Delivery is best effort, not a guaranteed deadline. [FCM message priority](https://firebase.google.com/docs/cloud-messaging/android-message-priority)

Recommended personal setup: the host and phone connect through Tailscale; the host sends FCM messages directly using this project's Firebase configuration. No custom hosted relay is required. The host needs outbound internet access and the phone needs a working private-network route to fetch full content. An FCM alert can arrive even when that route is unavailable, in which case show connection recovery instead of pretending the session is reachable.

The push payload contains an opaque alert reference and generic category, not chat text, source code, commands, or project paths. Google still processes push routing metadata and delivery timing. Notification text can say “A coding session needs your answer”; the authenticated app fetches details when opened. A push is a hint to reconcile state, never an instruction to execute.

Channels: Needs your answer, Approvals, Failures, and Finished. Enable the first three by default; make completion alerts configurable. Group by session, deduplicate by request/event identity, and cancel resolved notifications when synchronized. Streaming tokens and ordinary tool calls do not produce alerts. A resolved request opened from an old push displays its final state.

Ask for notification permission after pairing, with a test notification. Android 13+ requires runtime permission for ordinary notifications. A denied permission must remain visible in device health with an action to open settings. [Android notification permission](https://developer.android.com/develop/ui/compose/notifications/notification-permission)

A lost phone connection, disabled VPN, sleeping computer, force-stopped app, denied notification permission, and phone without Google Play services are distinct failures to test. Do not claim instant notifications in all of them. No-Google support via UnifiedPush or another delivery system is a separate implementation track.

## 10. Pairing, privacy, and operation

Proposed pairing: the host displays a short-lived QR containing a single-use pairing token, private-network address, and TLS certificate fingerprint. The phone verifies that fingerprint, generates a device key in Android Keystore, and enrolls over the pinned TLS channel. The host records the device and explicitly authorizes its session scope. Use established TLS and cryptographic libraries; no home-grown encrypted transport.

Use per-device authentication, revocation, and request authorization even on a private network. Pin the paired host identity; require re-pairing or a signed rotation flow for unexpected changes. Store host secrets in macOS Keychain and phone keys in Android Keystore. Provider account tokens and FCM server credentials never belong in the APK.

Enable only the necessary companion API on the private interface. Keep raw provider servers local. Limit request sizes, rate-limit actions, reject unpaired clients, and record action audit metadata without recording secrets. Keep arbitrary shell execution out of the phone API; all agent actions still pass through the provider's existing permission system.

Let the user select projects to sync. Keep a bounded phone cache, configurable retention, clear-cache control, and no conversation-bearing diagnostics by default. Exclude sensitive cache and authentication material from routine cloud backup. Validate any chosen database encryption solution during implementation; filesystem sandboxing alone is not a claim of encrypted data at rest.

Package the service with explicit start/stop/status/uninstall behavior and a connection-health page. The host must stay awake and connected for live local work. Expose an optional keep-awake setting later rather than silently changing macOS power settings.

## 11. Delivery stages and estimates

Estimates are engineering effort for one developer, conditional on supported desktop access. They are planning ranges, not promises or API-discovery deadlines.

| Stage | Work | Exit condition | Effort |
| --- | --- | --- | --- |
| 0: Desktop feasibility | Run the experiments in FEASIBILITY.md against both official apps | Same-session observation, question, approval, follow-up, and race behavior proven; otherwise explicit stop/re-scope | 3–5 working days initially |
| 1: Service foundation | Adapter contracts, SQLite, event replay, command receipts, pairing | Fixtures and a test client verify restart, deduplication, authorization | 4–7 days |
| 2: Android vertical slice | Pairing, session list, chat, question and approval UI | End-to-end flow on a physical phone and both desktop apps | 5–8 days |
| 3: Background delivery | FCM, channels, network recovery, stale-alert handling | Phone locked/backgrounded; Wi-Fi/mobile transition; expired request tests pass | 3–5 days |
| 4: Daily-use hardening | Packaging, offline cache, accessibility, version checks, diagnostics | Repeatable install and recovery; no duplicate agent execution in failure tests | 5–8 days |

Rough total: 20–33 working days, about 4–7 full-time weeks, **if both integrations pass**. Unsupported desktop interfaces can make the original requirement infeasible; do not hide that risk inside a longer estimate. Windows, other surfaces, attachments, and a public release are additional scope.

Prototype costs are mainly engineering time and existing provider usage. Firebase and private-network setup are external dependencies; verify their applicable current plans before provisioning. An SDK-launched replacement could change authentication/billing, so it is not assumed equivalent to the user's existing subscription workflow.

## 12. Validation that matters

Use unit/contract tests for event mapping, request expiry, idempotency, migrations, and snapshot/replay consistency. Use sanitized protocol fixtures pinned to tested versions. These tests cannot prove a desktop integration; the end-to-end experiments remain mandatory.

Physical-device scenarios include notification permission denied, screen locked/Doze, Wi-Fi to cellular, VPN lost, airplane mode, process death, host sleep, service restart, provider restart, and a provider upgrade. Verify ambiguous command delivery, simultaneous answers, stale approvals, multiple sessions requesting the same action, and long histories.

Targets to measure after integration succeeds: a connected desktop event appears on the phone within two seconds under normal conditions; a supported command gets a provider receipt within two seconds under normal conditions; no duplicate effects across retry tests. Push latency is measured separately across device states, not presented as an SLA.

Design validation uses the [screen and accessibility contract](DESIGN.md). No UI or interoperability test has been run as part of this planning deliverable.

## 13. Decisions and unresolved preferences

Working assumptions: macOS first, personal use, local coding sessions, native Android preferred, one-time companion setup acceptable, existing provider authentication preserved, external networking/push services acceptable when they do not host coding work.

Before implementation needs these answers, confirm the phone model/Android version/Google Play availability, whether Tailscale is acceptable, desired cache retention, and whether a reduced monitoring-only product would still be useful if full desktop control fails. None of these blocks reviewing this proposal.

The immediate next step is the feasibility experiment, followed by the Claude review. A polished Android shell is not evidence that the essential desktop interaction works.
