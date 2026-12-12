# Claude option-question bridge

## Verified human selection

On December 12, 2026, the user selected **Dark** in the prototype's live question form and pressed **Submit answer**. The bridge recorded that selection. Claude Desktop's original session then wrote the matching `AskUserQuestion` tool result with the answer Dark and continued with `QUESTION_BRIDGE_SELECTED:Dark`.

This is a verified native question-response round trip. It is distinct from the earlier peer-message experiment, which could not answer the pending tool call. No option was preselected or chosen by the agent in this human test.

## Mechanism

The project-local `PreToolUse` hook matches only `AskUserQuestion` and verifies the enrolled session and workspace. It stores the question in a private mailbox and waits for up to nine minutes. The prototype shows radio buttons or multi-select checkboxes and **Submit answer**. It validates the actual option labels, required answers, session identity, request ID, expiry, and duplicate submissions.

The hook returns the original tool input plus `answers` using `updatedInput`, following the [documented AskUserQuestion hook mechanism](https://code.claude.com/docs/en/hooks#tools-that-require-user-interaction). Claude then executes the answered question tool and continues in the same conversation. The native tool result confirms completion; the API's `answer_submitted` receipt alone does not.

`permissionDecision: allow` applies only to this answered **AskUserQuestion** call. The integration ignores other tools and permission events. It does not approve shell/file operations, modify permission rules, or grant future access.

## Installation and scope

- `prototype/claude_question_hook.py`: enrolled-session routing and waiting hook.
- `prototype/question_bridge.py`: request/answer mailbox and schema validation.
- `prototype/server.py`: authenticated answer endpoint and live question projection.
- `prototype/web/app.js`: human-selectable form and submission feedback.
- `.claude/settings.local.json`: machine-local registration, ignored by Git.
- `reports/prototype/questions/`: private request/answer records, ignored by Git.

The hook is installed in this workspace using quoted absolute interpreter/script paths. Existing hook groups are preserved. Hook loading must be verified in the desktop host; the successful test used a fresh Claude Desktop session with runtime 2.1.345. Only the explicitly enrolled Claude session is handled.

The hook must be active before a question is issued. A question already routed to an ordinary desktop dialog cannot be retroactively intercepted. If the hook fails or the phone does not answer before expiry, no answer is invented: the hook returns no decision and the normal desktop interaction remains the fallback.

Remove only this hook's `AskUserQuestion` registration to uninstall; preserve unrelated entries. The service itself stops with Ctrl+C.

## Limits and validation

The prototype supports displayed single/multiple option labels. Free-text alternatives, cancellation, host sleep, reconnection, and competing desktop/phone answers need further work. The hook waits before the normal native dialog executes; this is not yet a synchronized dual-dialog system. Codex native form resolution and general tool approvals remain separate tasks.

61 local automated tests pass, including a waiting-hook test that produces its native response only after a UI-style submission. Other checks cover invalid labels, cardinality, wrong sessions, duplicate submissions, expiry, digest mismatch, and ignoring permission events/other tools. The actual live form was rendered and inspected on phone and desktop viewports, then answered by the human.
