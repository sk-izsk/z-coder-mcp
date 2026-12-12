# Z Coder — remote coding companion

Keep working in the official Codex and Claude Code desktop apps. Follow their local sessions, receive requests, and respond from Android or iPad.

**Status: live Android/iPad local-network test build.** Native iPad UI automation has sent messages into both original desktop test chats and observed their replies. The Android APK and unsigned iPad IPA connect to the same bridge with real paged history, text replies and eligible Claude question controls. Physical-device validation, automatic discovery, production pairing, Codex native form resolution, permission approvals, internet access and background notifications remain future work.

Updated December 12, 2026, using the user's America/Toronto date.

| Read | Purpose |
| --- | --- |
| [Current product plan](docs/PRODUCT_PLAN.md) | Multi-computer Android/iPad requirements, pairing, presence, notifications, media, and delivery milestones |
| [Ordered delivery plan](docs/DELIVERY_PLAN.md) | Start-to-finish steps, chat removal, large histories, chat diagnostics and account usage |
| [Native mobile starter](docs/MOBILE.md) | Android/iPad source layout and APK/unsigned IPA build commands |
| [Test on your phone or iPad](docs/MOBILE_TEST.md) | Private setup QR, authenticated APK/IPA downloads, installation and live-chat checks |
| [Implementation plan](docs/PLAN.md) | Scope, architecture, technology choices, notification delivery, milestones, risks, and estimates |
| [Desktop feasibility tests](docs/FEASIBILITY.md) | Evidence gathered, unresolved integration contracts, and exact go/no-go experiments |
| [Android design](docs/DESIGN.md) | Skill-informed interaction design, wireframes, themes, accessibility, and validation criteria |
| [Claude review brief](docs/CLAUDE_REVIEW.md) | A ready-to-use prompt for a second review |
| [Development and current findings](docs/DEVELOPMENT.md) | Run the diagnostic/probe, tests, and see observed desktop integration results |
| [Live test results](docs/LIVE_RESULTS.md) | Verified message delivery to both original desktop conversations and the remaining limits |
| [Run and test the prototype](docs/PROTOTYPE.md) | Working local browser app, phone connection, scope, and validation |
| [Claude question bridge](docs/QUESTION_BRIDGE.md) | Verified UI selection → native tool result → Claude continuation |

Immediate next step: install the 0.2.0 native build and test the two enrolled conversations on physical devices. The full question/approval feasibility gate remains open.

The multi-computer foundation has started in `companion/`: transport-independent presence states, online-only chat-entry rules, computer-scoped chat identities, project/title/description search, and SQLite-backed per-device read cursors. These are tested domain components, not deployed heartbeat, pairing, or notification services. The current product plan defines the next implementation milestones.

The current product targets macOS companions on multiple computers, one user, Android and iPad, and local coding sessions. Terminal support is secondary. Cloud sessions and general ChatGPT/Claude chats require separate integrations.

## Run the first milestone

Python 3.11+ is sufficient; no packages or provider API keys are required.

```sh
make test
make doctor
```

The doctor reads executable/version/listener metadata and never opens provider sockets or reads conversations. macOS or the coding sandbox may restrict process inspection; it reports the restriction explicitly. Local machine reports belong under the ignored `reports/` directory.
