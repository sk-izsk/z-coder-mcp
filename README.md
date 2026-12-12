# Z Coder — Android companion proposal

Keep working in the official Codex and Claude Code desktop apps. Follow their local sessions, receive requests, and respond from one Android app.

**Status: researched proposal, not an implemented app.** Independent control of existing desktop sessions remains unproven. That is the first engineering milestone, not an assumption.

Prepared December 11, 2026, using the user's America/Toronto date.

| Read | Purpose |
| --- | --- |
| [Implementation plan](docs/PLAN.md) | Scope, architecture, technology choices, notification delivery, milestones, risks, and estimates |
| [Desktop feasibility tests](docs/FEASIBILITY.md) | Evidence gathered, unresolved integration contracts, and exact go/no-go experiments |
| [Android design](docs/DESIGN.md) | Skill-informed interaction design, wireframes, themes, accessibility, and validation criteria |
| [Claude review brief](docs/CLAUDE_REVIEW.md) | A ready-to-use prompt for a second review |

Recommended next engineering task: run the desktop feasibility experiments against disposable sessions before building the Android application. Start with Claude Desktop's message input path and Codex Desktop's actual session owner; these can block the core requirement.

The proposal assumes macOS first, one user, one computer, Android, and local coding sessions. Terminal support is secondary. Cloud sessions and general ChatGPT/Claude chats require separate integrations.
