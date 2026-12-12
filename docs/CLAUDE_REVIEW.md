# Review brief for Claude

Use the prompt below with the four Markdown documents in this project.

---

Review this proposal critically before any full application build. Read `README.md`, `docs/PLAN.md`, `docs/FEASIBILITY.md`, and `docs/DESIGN.md`.

The user primarily uses the official Codex desktop application and the Code section of Claude Desktop. They want an Android app that automatically shows those existing local sessions, reports progress, sends notifications, answers questions/approvals, and supports follow-up chat in the same session. They do not want to adopt a replacement coding environment or launch all sessions through a third-party platform.

Separate documented support, version-specific evidence, untested assumptions, and unavailable capabilities. Check current primary documentation and, where necessary, public source. Do not claim an SDK or first-party mobile feature automatically permits an independent client to control an already-running desktop session.

Prioritize these questions:

1. What supported endpoint allows an independent client to attach to the actual Codex desktop session owner? Can both clients observe events and resolve requests without changing ownership or losing desktop tools?
2. What supported path submits arbitrary follow-up text into an existing Claude Desktop Code session? Are hooks sufficient for questions and approvals in that desktop host, including timeout/race handling and prompt coverage?
3. Does any proposed approach accidentally create a second runtime, fork a conversation, resume a transcript elsewhere, or depend on writing private databases?
4. Can ambiguous command delivery be reconciled without repeating execution? Does the design correctly distinguish a local receipt from provider acceptance?
5. Are device pairing, request identity, stale approvals, host sleep, Android background delivery, and notification privacy handled adequately?
6. Does the Android design make the right session and action clear, support large text and TalkBack, and avoid alert fatigue?
7. Are the native Android and local-service choices proportionate for a personal tool? Are estimates conditional enough on the integration findings?

Deliver a prioritized review with blockers first. For every feasibility claim, provide a source or a concrete experiment. Identify any less complex design that preserves the user's actual desktop workflow. Do not substitute a service-owned-session demo for existing-session support.

Conclude with one of: proceed to feasibility experiments; revise the experiments; original scope currently blocked. Suggest edits to the plan. Do not begin a full build, change provider settings, or run tests against real work sessions during the review.
