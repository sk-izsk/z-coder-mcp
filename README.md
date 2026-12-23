# Z Coder — remote coding companion

Keep working in the official Codex and Claude Code desktop apps. Follow their local sessions, receive requests, and respond from Android or iPad.

**Status: 0.4.0, ready for testing on your own devices.** One inbox collects everything that needs you from every Mac. Read, start, steer and stop chats, answer questions, allow or deny a command once, and see how long your limits will last. Connections are encrypted and go straight to your Mac, over Wi-Fi or Tailscale.

Codex's own built-in permission prompts cannot be answered remotely, and an iPad app installed through LiveContainer gets no background alerts. See [what works and what does not](docs/IMPLEMENTATION_STATUS.md).

## Set up

Python 3.11 or newer is enough on the Mac; there is nothing else to install and no API key.

```bash
make install
```

```bash
make pair
```

Then follow [the setup guide](docs/MOBILE_TEST.md) for the apps, questions and approvals. [Away from home](docs/REMOTE_ACCESS.md) covers Tailscale and instant alerts.

## Documents

| Read | Purpose |
| --- | --- |
| [Current implementation and limits](docs/IMPLEMENTATION_STATUS.md) | What works, limits and what is untested |
| [Private remote access and push](docs/REMOTE_ACCESS.md) | VPN, Firebase/APNs configuration and reset semantics |
| [Provider integrations](docs/INTEGRATIONS.md) | Original-session dispatch, scoped hooks, portable MCP and file-reference limits |
| [Current product plan](docs/PRODUCT_PLAN.md) | Multi-computer Android/iPad requirements, pairing, presence, notifications, media, and delivery milestones |
| [Ordered delivery plan](docs/DELIVERY_PLAN.md) | Start-to-finish steps, chat removal, large histories, chat diagnostics and account usage |
| [Native mobile starter](docs/MOBILE.md) | Android/iPad source layout and APK/unsigned IPA build commands |
| [Set up your phone or iPad](docs/MOBILE_TEST.md) | Install the companion and apps, pair, hooks and signing |
| [Implementation plan](docs/PLAN.md) | Scope, architecture, technology choices, notification delivery, milestones, risks, and estimates |
| [Desktop feasibility tests](docs/FEASIBILITY.md) | Evidence gathered, unresolved integration contracts, and exact go/no-go experiments |
| [Android design](docs/DESIGN.md) | Skill-informed interaction design, wireframes, themes, accessibility, and validation criteria |
| [Claude review brief](docs/CLAUDE_REVIEW.md) | A ready-to-use prompt for a second review |
| [Development and current findings](docs/DEVELOPMENT.md) | Run the diagnostic/probe, tests, and see observed desktop integration results |
| [Live test results](docs/LIVE_RESULTS.md) | Verified message delivery to both original desktop conversations and the remaining limits |
| [Run and test the prototype](docs/PROTOTYPE.md) | Working local browser app, phone connection, scope, and validation |
| [Claude question bridge](docs/QUESTION_BRIDGE.md) | Verified UI selection → native tool result → Claude continuation |

The companion runs on macOS, for one user with one or more Macs. Cloud sessions and general ChatGPT or Claude chats are not included.

## Develop

```bash
make test
```

```bash
make apk
```

```bash
make ipa
```

See [building the apps](docs/MOBILE.md). `make doctor` reports which desktop apps are installed without reading any chats.
