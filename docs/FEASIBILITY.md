# Desktop integration: evidence and proof plan

## Decision to make

Can a separate, user-owned companion read and control the original local coding session while the official desktop app remains usable?

This is stronger than reading history, opening a second runtime with the same transcript, or creating sessions in a custom launcher. Both Codex Desktop and Claude Desktop's Code surface must pass before we call the original product requirement feasible end to end.

## Evidence gathered on December 11, 2026

| Observation | Evidence type | What it establishes | What it does not establish |
| --- | --- | --- | --- |
| Workspace initially empty | Local directory inspection | No existing app or stack to preserve | Nothing about provider access |
| `codex --version` reports `codex-cli 0.177.1` | Local command output | CLI available in this environment | Version of the runtime bundled with the desktop app |
| `claude --version` reports `2.1.325 (Claude Code)` | Local command output | CLI available in this environment | Version/features used by Claude Desktop |
| Codex app-server help lists stdio, Unix, WebSocket transports and a proxy command | Local help output | This CLI has connection tooling | An accessible endpoint belonging to the desktop session |
| `codex app-server proxy --help` accepts `--sock` | Local help output | A client can target an existing control socket if one is available | That a desktop-owned socket exists or accepts this client |
| Neither app was found at `/Applications/Codex.app` or `/Applications/Claude.app` | Limited local metadata check | Those exact standard paths were absent | That the user lacks the apps; they may be elsewhere or renamed |

The Codex help/version commands completed but printed a sandbox warning about being unable to create PATH aliases. This did not prevent inspection. No daemon was started, no live thread was resumed, no app settings were changed, and no existing conversations or credentials were collected for this proposal.

Official Codex documentation describes local control transports and thread operations. It does not, by itself, prove the installed desktop host accepts an independent client with shared ownership. [App Server documentation](https://developers.openai.com/codex/app-server/)

A public issue contains reports about separate servers failing to synchronize with Desktop and requests for a supported attachment contract. Treat these as evidence of a real integration risk, not an authoritative statement about all current versions or platforms. [Codex issue #40134](https://github.com/openai/codex/issues/40134)

Claude Desktop documents remote access for local Code sessions through Claude's interfaces. The reviewed material does not establish an independent third-party transport for general message submission into those live sessions. [Claude Desktop documentation](https://code.claude.com/docs/en/desktop)

Claude hooks document permission decisions and answering `AskUserQuestion` with structured input. They also describe races with the permission host and exclusions such as sandbox network approval requests. This makes hooks promising for specific interactions, but not proof of universal approval coverage or arbitrary follow-up chat. [Claude hooks reference](https://code.claude.com/docs/en/hooks)

## Current capability matrix

“Candidate” means a mechanism to investigate, not a working implementation.

| Existing session | History | Live activity | Questions | Approvals | General follow-up |
| --- | --- | --- | --- | --- | --- |
| Codex desktop | Selected local transcript observed | Event subscription untested | Routing/ownership untested | Routing/ownership untested | Official queue delivered marker in existing idle desktop session |
| Claude Desktop Code | Selected local transcript observed | Hooks candidate | Hooks candidate; desktop behavior untested | Hooks candidate; coverage and races untested | Experimental peer input delivered marker in existing idle desktop session |
| Codex terminal | Separate future compatibility test | Untested here | Untested here | Untested here | Untested here |
| Claude terminal | Separate future compatibility test | Hooks documented; untested here | Untested here | Untested here | Running-session input path untested |

Do not mark a cell supported because another surface from the same provider passes. Authentication, host callbacks, and process ownership can differ.

## Experiment 0: inventory the actual desktop hosts

Locate the running app bundles and record app versions, bundled runtime versions, operating system, and whether the chosen session is local, worktree-based, SSH, or cloud. Discover documented connection endpoints without dumping environment variables, credentials, or arbitrary chat history.

Identify the process that owns the chosen disposable session and whether it exposes an authorized API/socket for additional clients. Record the relationship between installed CLI and bundled runtime. Global CLI version checks are insufficient.

Create a disposable workspace with one harmless fixture file and one test session in each official desktop app. Select those sessions explicitly. Keep this planning conversation and real project work out of the test.

Deliverable: a small machine-readable inventory with sanitized identifiers, plus a compatibility table that names the tested versions and surface. Record setup changes and how to undo them.

## Experiment 1: Codex attachment

Also test the official CLI queue as a narrower input-only route; see [the runnable queue experiment](DEVELOPMENT.md#queue-delivery-experiment). That route might work without a shared control socket, but cannot by itself prove observation or approval support.

1. Start a session normally in the official desktop application.
2. Locate the actual owner and a supported way for a second client to connect. Use the installed protocol schema/version and perform its documented initialization.
3. Find the selected desktop session through that same owner. Inspect history without accidentally starting a new runtime or resuming a busy thread elsewhere.
4. Send a harmless message from Desktop and observe incremental activity and completion through the probe.
5. Send a harmless follow-up through the probe. Verify it appears immediately in Desktop and that work continues in the same provider session.
6. Trigger a structured question and a harmless operation requiring approval under the existing permission settings. Reply through the probe and observe the authoritative resolution in both clients.
7. Answer another request from Desktop first; the probe must reject or reconcile its now-stale answer.
8. Disconnect/reconnect the probe while the desktop session remains active. Confirm continuity, history catch-up, and correct pending requests.

Fail if attachment requires starting a second owner, mutating the desktop's private state, losing desktop-only tools, or changing permissions. If no supported endpoint is exposed, report that early; the presence of an app-server binary is not a substitute.

Do not change app launch internals or kill/restart a real session to manufacture a passing result. A shared-server configuration may be evaluated as a distinct experimental mode only if it preserves the user's normal app workflow and its limitations are explicit.

## Experiment 2: Claude Desktop interaction

Prioritize free-form message submission early. It is the largest gap; do not spend days polishing hook notifications while leaving it unanswered.

1. Start a local Code session in Claude Desktop and identify the actual runtime/configuration source.
2. Find a supported mechanism for an independent client to submit text to that original live session. First-party Remote Control availability alone does not pass this step. Do not reuse private cloud credentials or pretend to be an official client.
3. If no mechanism is established, record general follow-up as blocked and bound further research. Continue only the small observation/interaction tests needed to characterize a possible reduced scope.
4. Using isolated project-local configuration where supported, register minimal lifecycle and interaction hooks. Preserve existing hooks and record cleanup. Verify whether the desktop host actually loads them and whether an already-running session needs restarting.
5. Observe a desktop prompt, assistant activity, and completion; verify stable session/turn identity and usable transcript/event access.
6. Trigger a choice question with a free-text alternative. Capture its schema and answer through the hook/probe while the original desktop session continues.
7. Trigger a harmless approval. Capture exact operation/context and test allow-once and rejection without widening persistent permissions.
8. Test desktop-first resolution, hook timeout, cancellation, provider restart, and a prompt type outside hook coverage. Do not infer approval state from the absence of a hook event.
9. If step 2 succeeds, send text while idle and while busy; verify documented queue/rejection/steering behavior and desktop visibility.

MCP or a next-tool-call context injection is not equivalent to arbitrary follow-up chat: it can depend on the agent taking another step and may fail when idle. A second Agent SDK process resuming a transcript is also not a passing attachment result.

## Experiment 3: lifecycle and delivery failures

| Test | Required result |
| --- | --- |
| Two sessions ask identical questions | Correct identity routes each reply |
| Desktop and probe answer together | One effective resolution; other client learns it is stale |
| Provider resolves request before phone opens alert | Show resolution; do not offer stale controls |
| Network drops after a message is sent | Receipt/history reconciliation or explicit unknown outcome; no blind resend |
| Companion crashes after provider dispatch | No automatic replay of ambiguous work |
| Provider process restarts | Old approval handles invalidated; history reconciled |
| Desktop changes selected conversation | Probe continues targeting the recorded session |
| Session ends or is deleted | Further input rejected; cached history marked appropriately |
| Host sleeps | Connection becomes unavailable; no fabricated running/completed state |
| Unsupported message/event type | Preserve supported data; mark partial state; no crash or guessed action |

## Evidence required for a pass

For each provider, collect a redacted event timeline, exact app/runtime versions, tested setup, session identity mapping, question/approval resolution evidence, and a short screen recording or screenshots showing both clients reflecting the same messages. Keep private content and credentials out of fixtures.

A new synthetic session launched exclusively by our service may test the transport library, but cannot count toward the desktop acceptance criteria.

## Gate and time box

Spend roughly 3–5 working days on the first investigation across both apps, checking the hardest attachment/input questions first. This is a research limit, not a promise to discover a missing API.

| Outcome | Decision |
| --- | --- |
| Both providers pass existing-session control | Proceed with the full implementation plan |
| One provider passes, the other supports monitoring only | Report the asymmetry; propose a reduced release for user review |
| Both support observation but no reliable input | A notification/history app is possible; it does not fulfill the original requirement |
| Only service-launched sessions work | The technical demo passes a different requirement; do not silently adopt it |
| Only private protocols or UI automation work | Record as fragile experimental options; do not call them supported integration |
| No reliable discovery | Stop full UI investment and report the blocking interface |

Accessibility automation can sometimes manipulate desktop controls, but focus changes, hidden windows, locked sessions, and app updates make it a poor default for approvals and unattended replies. Evaluate it only as an explicit fallback with separate reliability expectations.

The initial inventory and local text input/reply experiments have now passed for the selected desktop-created test sessions; see [live results and limits](LIVE_RESULTS.md). Question/approval and reliability experiments remain open. The deliverable of this phase is a decision supported by evidence, not a visually convincing mock application.
