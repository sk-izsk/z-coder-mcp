# Original-session integration boundaries

Discovery reads local Codex/Claude public messages. It filters private reasoning, unrelated tool output and subagent histories. A deleted/unavailable transcript is not fabricated. An indexed conversation can be readable while sending is unavailable.

Codex text is queued to the original thread with `codex queue --thread ... --message ...`; it does not launch a replacement coding runtime. The desktop must open/run that thread to consume queued work. Claude text uses the original live desktop inbox and verifies its session ID, workspace, PID start time and socket ownership immediately before dispatch.

The original Claude native question round trips previously passed with human Dark and Orange choices. New scoped hooks support question choices, permission review (Allow once / Deny), and activity signals. They must be installed in a project **before** its provider session loads the hooks:

```sh
python3 -m tools.install_integrations --claude-project /absolute/project/path
```

This merges only this companion's registrations into local settings and creates a machine-specific `.mcp.json`. It does not install into protected projects or grant persistent tool permissions. New permission-hook output is covered by synthetic blocking/answer tests; a live human permission approval has not been validated. The current z-coder-mcp project has these registrations; other projects remain history-capable until their owner installs the hooks. Active old dialogs cannot be intercepted retroactively.

The portable `zcoder-human-questions` MCP exposes `ask_mobile_question`. It waits for the real mobile answer and returns it as that original MCP tool's result. It is registered with the local Codex configuration and this Claude project. It requires the exact original provider/session ID and rejects protected/unknown workspaces. For Codex, the agent can read its own `CODEX_THREAD_ID` environment variable; it must never guess another conversation ID. The portable tool is **separate from Codex's built-in request_user_input callbacks**, which remain unavailable in the tested desktop session. Generic Codex permission callbacks are also unavailable.

Images, video and other files are streamed in 256 KiB chunks, checked by SHA-256, stored under the private companion attachment folder and referenced in the original user's message. Native inline image/video provider submission is not claimed: the original assistant may need its own file-reading tool/permission. Each file is limited to 100 MiB; the companion's attachment reservation quota is 500 MiB. Native draft/upload metadata is saved in the platform secure store when available. After process death, unfinished retained cache files offer retry from the server-confirmed offset; a platform-purged cache file must be picked again. Server-side upload offsets and ready files survive restart.

Codex activity uses recent task-start/task-complete signals, and Claude uses scoped lifecycle hooks. Missing/stale activity becomes unknown rather than a fake typing indicator. Usage/context counters retain unknown values; supported Claude API-equivalent estimates use request-specific models, versioned rates and cache-TTL ranges, separately from subscription billing. Codex uses the read-only account/usage RPC with the exact original thread ID when the provider exposes a thread estimate; account-wide totals are never substituted. Current test/current threads returned no estimate, so they correctly show unavailable. Model/tier guesses are not used as a fallback.

The known Z-Tube workspace remains readable and rejects remote interaction. No test in this release sends to it.

## Chats a phone starts

These chats run in the background on the Mac. The desktop apps cannot continue a chat while it runs there, so finished chats are let go within about a minute while someone is using the Mac. Sending from the phone picks the same conversation up again. While nobody is at the Mac they stay ready, which makes the next reply faster.

Codex chats share one process, so they are let go together, once none of them is working. Anything Codex left running in the background ends with it. If the Codex app has a chat open, a message from the phone goes to that app's queue instead.

The model and effort can be changed for these chats only. A chat opened in a desktop app keeps the model chosen there.
