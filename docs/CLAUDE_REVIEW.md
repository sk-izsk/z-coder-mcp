# Review brief for Claude

Use this prompt with the current plans, integration evidence and native starter in this project.

---

Review the current implementation and remaining plan critically. Read `README.md`, `docs/PRODUCT_PLAN.md`, `docs/DELIVERY_PLAN.md`, `docs/MOBILE.md`, `docs/NATIVE_BUILD_RESULTS.md`, `docs/LIVE_RESULTS.md`, `docs/QUESTION_BRIDGE.md`, and `docs/DESIGN.md`. Older `docs/PLAN.md` and `docs/FEASIBILITY.md` preserve earlier investigation; they do not supersede the current product scope.

The user primarily uses the official Codex desktop application and the Code section of Claude Desktop. They want Android and iPad apps that show existing local sessions across multiple computers, report progress, send notifications, answer questions/approvals, and support follow-up chat in the same session. They do not want to adopt a replacement coding environment or launch all sessions through a third-party platform. The browser prototype has verified both original-desktop text round trips and a human-selected Claude native-question answer. Native 0.2.0 clients now connect to the live local bridge. Actual native iPad composer round trips passed for both original desktop test chats; a compact iPhone layout check also passed. Physical Android/iPad/LiveContainer checks remain pending. See docs/MOBILE_TEST.md for the device handoff.

Separate documented support, version-specific evidence, untested assumptions, and unavailable capabilities. Check current primary documentation and, where necessary, public source. Do not claim an SDK or first-party mobile feature automatically permits an independent client to control an already-running desktop session.

Prioritize these questions:

1. What supported endpoint allows an independent client to attach to the actual Codex desktop session owner? Can both clients observe events and resolve requests without changing ownership or losing desktop tools?
2. What supported path submits arbitrary follow-up text into an existing Claude Desktop Code session? Are hooks sufficient for questions and approvals in that desktop host, including timeout/race handling and prompt coverage?
3. Does any proposed approach accidentally create a second runtime, fork a conversation, resume a transcript elsewhere, or depend on writing private databases?
4. Can ambiguous command delivery be reconciled without repeating execution? Does the design correctly distinguish a local receipt from provider acceptance?
5. Are device pairing, request identity, stale approvals, host sleep, Android background delivery, and notification privacy handled adequately?
6. Does the Android design make the right session and action clear, support large text and TalkBack, and avoid alert fatigue?
7. Are the native Android and local-service choices proportionate for a personal tool? Are estimates conditional enough on the integration findings?
8. Does the account usage design distinguish subscription windows from chat context, tokens and API-equivalent estimates? Are unknown/stale values, compaction, cumulative counters, cache overlap and account identity across computers handled correctly? SessionWatcher MCP exposes account limits, not all chat diagnostics.
9. Do chat visibility tombstones survive discovery/resync, and are removal, cache clearing, project unenrollment and original-provider deletion distinct operations?
10. Are cursor pagination, virtualization, stable scroll anchors and bounded caches sufficient for the proposed 10,000-chat/100,000-message tests? Does shared Kotlin logic preserve native Android/iPad behavior without premature framework complexity?

Deliver a prioritized review with blockers first. For every feasibility claim, provide a source or a concrete experiment. Identify any less complex design that preserves the user's actual desktop workflow. Do not substitute a service-owned-session demo for existing-session support.

Conclude with the next milestone that is justified by evidence, any blocked capabilities and concrete changes to the plan. Do not change provider settings, send messages to existing work chats, or run interaction tests against real work sessions during this read-only review. LiveContainer remote push is unsupported and must not be presented as merely untested.
