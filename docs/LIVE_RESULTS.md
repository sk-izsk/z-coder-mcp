# Live desktop test results — December 12, 2026

## What passed

The user opened a new local Code conversation in each official desktop app in this repository and asked for `READY` without tool use. Each test session was identified by its provider UUID, workspace, and initial prompt/reply before sending another message.

| Test | Codex desktop | Claude Desktop Code |
| --- | --- | --- |
| Find the selected desktop-created session | Passed via desktop metadata | Passed via local session registry |
| Confirm the initial READY conversation | Passed | Passed |
| Send a unique harmless marker into that running session | Passed using bundled official CLI `queue` | Passed using the session's local peer inbox |
| Observe the assistant's exact marker reply | Passed in the original desktop thread and local transcript | Passed in that session's local transcript |
| Match transcript session identity and inbound/outbound marker | Passed | Passed |
| Resolve structured questions | Not tested | Not tested |
| Resolve tool approval prompts | Not tested | Peer messages cannot grant approval; other route needed |
| Phone notification delivery | Not implemented | Not implemented |
| Remote operation over mobile data | Not tested | Not tested |

Both delivery receipts are stored privately under the ignored `reports/` directory. Each receipt includes the selected session ID, unique marker, submission outcome, and independent transcript verification. Unrelated project conversations were not used as message targets.

Codex ran a new completed turn in the same persistent desktop thread after an external queue submission, without requesting `--resume`. The desktop's own thread reader and an independent read of its local conversation file both showed the marker. The desktop reader was used only to validate the experiment; it is not assumed to be available to an external Android companion.

Claude received the message as peer-originated content, retained its own permission boundary, and replied in its original conversation. The experiment used an explicitly named feasibility probe rather than claiming to be the human or granting permission. Its temporary reply socket was removed after the experiment. The transcript records the peer-origin warning, confirming that this is a distinct kind of input from a human-typed message.

## Compatibility and limits

Tested desktop versions: Codex host `26.1209.21633`, bundled Codex CLI `0.177.0-alpha.2.1`; Claude Desktop `19.9903.1`, Claude Code `2.1.345`; macOS on the user's machine. This is evidence for these versions and idle test sessions. Busy-session behavior, cancellation, repeated delivery, process restart, and future versions still need testing.

The Claude message envelope was informed by a public, unofficial protocol description and then verified against the installed runtime. It is an experimental adapter boundary; do not describe its exact wire format as a stable supported API. Official documentation describes peer messaging and script/socket access, and explicitly distinguishes peer messages from approval. [Claude peer messaging](https://code.claude.com/docs/en/cross-session-messaging), [unofficial protocol reference](https://github.com/mikekelly/cc-peer/blob/main/docs/PROTOCOL.md)

Codex's supported queue command is the preferred input path discovered so far. It does not provide arbitrary tool callback resolution or a complete live event subscription. [Codex queue documentation](https://learn.chatgpt.com/docs/developer-commands#codex-queue)

Reading selected local conversation files proves basic reply observation. A production reader still needs pagination, incomplete-write handling, schema/version checks, rotation/reconnect behavior, private-content filtering, and supported status mapping.

## What this means for the Android product

The experiment establishes an end-to-end local text input/reply path for both existing desktop apps. It justifies continuing development of a shared monitoring/chat companion. It does not satisfy the full feasibility gate for questions, approvals, reliability, or universal surface support. Keep those capabilities disabled until verified.

Remote use is an architectural next step, not a result of this local test. The intended app should work wherever the phone has internet while the host stays awake, online, and running the sessions. A private authenticated network connection can carry live chat; background notifications use a separate push path. The phone and host do not need to share Wi-Fi. A sleeping/offline host cannot continue local coding work on demand.

## Next milestones

1. Turn the verified input and selected-file observation paths into adapters with explicit capabilities and repeatable tests.
2. Investigate structured questions and approval callbacks independently; peer text or a queued “yes” is not consent for a pending tool call.
3. Build a small authenticated companion service and connect an Android vertical slice.
4. Pair the phone over a private network, then verify live messages and notifications on cellular with Wi-Fi disabled.
5. Test stale prompts, simultaneous answers, retries, host sleep, provider restarts, and unsupported runtime versions before calling the app reliable.
