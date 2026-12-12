# Z Coder — Android companion proposal

Keep working in the official Codex and Claude Code desktop apps. Follow their local sessions, receive requests, and respond from one Android app.

**Status: working browser prototype connects to both desktop test chats.** Chat replies and a human-selected answer to Claude's native multiple-choice question have passed live tests. Native Android, Codex native form resolution, permission approvals, internet access, and background notifications remain future work.

Prepared December 11, 2026, using the user's America/Toronto date.

| Read | Purpose |
| --- | --- |
| [Current product plan](docs/PRODUCT_PLAN.md) | Multi-computer Android/iPad requirements, pairing, presence, notifications, media, and delivery milestones |
| [Implementation plan](docs/PLAN.md) | Scope, architecture, technology choices, notification delivery, milestones, risks, and estimates |
| [Desktop feasibility tests](docs/FEASIBILITY.md) | Evidence gathered, unresolved integration contracts, and exact go/no-go experiments |
| [Android design](docs/DESIGN.md) | Skill-informed interaction design, wireframes, themes, accessibility, and validation criteria |
| [Claude review brief](docs/CLAUDE_REVIEW.md) | A ready-to-use prompt for a second review |
| [Development and current findings](docs/DEVELOPMENT.md) | Run the diagnostic/probe, tests, and see observed desktop integration results |
| [Live test results](docs/LIVE_RESULTS.md) | Verified message delivery to both original desktop conversations and the remaining limits |
| [Run and test the prototype](docs/PROTOTYPE.md) | Working local browser app, phone connection, scope, and validation |
| [Claude question bridge](docs/QUESTION_BRIDGE.md) | Verified UI selection → native tool result → Claude continuation |

Immediate next step: try the browser prototype with the two test conversations. Investment in a native Android build follows that feedback. The full question/approval feasibility gate remains open.

The multi-computer foundation has started in `companion/`: transport-independent presence states, online-only chat-entry rules, computer-scoped chat identities, project/title/description search, and SQLite-backed per-device read cursors. These are tested domain components, not deployed heartbeat, pairing, or notification services. The current product plan defines the next implementation milestones.

The proposal assumes macOS first, one user, one computer, Android, and local coding sessions. Terminal support is secondary. Cloud sessions and general ChatGPT/Claude chats require separate integrations.

## Run the first milestone

Python 3.11+ is sufficient; no packages or provider API keys are required.

```sh
make test
make doctor
```

The doctor reads executable/version/listener metadata and never opens provider sockets or reads conversations. macOS or the coding sandbox may restrict process inspection; it reports the restriction explicitly. Local machine reports belong under the ignored `reports/` directory.
