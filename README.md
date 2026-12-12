# Z Coder — remote coding companion

Keep working in the official Codex and Claude Code desktop apps. Follow their local sessions, receive requests, and respond from Android or iPad.

**Status: 0.3.1 Android/iPad device-test build.** Chats now open at their newest content, with a return-to-latest control and an RCS-style three-dot activity bubble that respects reduced motion. The local companion now discovers past conversations, manages multiple computer profiles, pairs with QR or an address plus six-character code, pages/searches history, preserves drafts, transfers file references, displays real quota/context/token data, and supports eligible human question/approval flows. Original desktop text round trips and a physical Android Claude choice were verified previously. Current native UI checks cover pairing, real usage and chat diagnostics.

Remote access supports private VPN addresses but still needs the user's VPN setup. Push adapters are implemented; live push needs Firebase/APNs credentials, and LiveContainer cannot receive remote push. Codex's built-in question/permission owner callbacks and personalized Claude promotion detection remain provider limits. This is a testable local release, **not a claim that every original production milestone is complete**.

Updated December 12, 2026, using the user's America/Toronto date.

| Read | Purpose |
| --- | --- |
| [Current implementation and limits](docs/IMPLEMENTATION_STATUS.md) | Delivered features, verification and external/provider blockers |
| [Private remote access and push](docs/REMOTE_ACCESS.md) | VPN, Firebase/APNs configuration and reset semantics |
| [Provider integrations](docs/INTEGRATIONS.md) | Original-session dispatch, scoped hooks, portable MCP and file-reference limits |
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

Install the latest APK/unsigned IPA from the private setup page. Generate a fresh pairing QR/code for each device. The setup webpage can close after pairing; the companion must keep running. See [device instructions](docs/MOBILE_TEST.md) and [current results](docs/NATIVE_BUILD_RESULTS.md).

The current product targets macOS companions on multiple computers, one user, Android and iPad, and local coding sessions. Terminal support is secondary. Cloud sessions and general ChatGPT/Claude chats require separate integrations.

## Run the companion

Python 3.11+ is sufficient; no packages or provider API keys are required.

```sh
make test
make doctor
python3 -m tools.mobile_test start --discover --name "Home Mac"
```

The doctor reads executable/version/listener metadata and never opens provider sockets or reads conversations. macOS or the coding sandbox may restrict process inspection; it reports the restriction explicitly. Local machine reports belong under the ignored `reports/` directory.

The private setup URL is written to `reports/mobile/setup-url.txt`. Source checkouts on additional Macs generate independent computer IDs; do not copy another computer's private `reports/` directory. Optional QR rendering/push dependencies are in `requirements-optional.txt`. Core manual-code pairing and history do not need a hosted account or paid API key.

Build both clients with `sh scripts/build-apk.sh` and `sh scripts/build-ipa.sh`. To keep the companion running after login, use `python3 -m companion.desktop_agent install --address <LAN IPv4>` after initial setup. Remove it with the same module's `remove` action. The first host is macOS; other desktop OS adapters need separate validation.
