# Quick local prototype

The user requested a quick working test before investing in the full Android application. This prototype uses Python's standard library and a plain HTML/CSS/JavaScript browser interface so it can run immediately without Android Studio or a Java SDK. It is separate from the proposed production TypeScript/Kotlin architecture.

## Working now

- One inbox for the two explicitly enrolled desktop test conversations.
- Read user/assistant text from selected local conversation files; no hidden reasoning, raw account metadata, or tool outputs are returned.
- Poll for new messages every three seconds while the page is visible.
- Display native option-question text and choices. Claude's enrolled question hook now provides selectable options and Submit answer; the user's Dark selection was verified in the native tool result and continuation. Older unhooked questions require the desktop. Codex native form resolution remains unverified.
- Send follow-up messages through the official Codex queue and Claude's experimental local inbox.
- Preserve drafts for the tab's lifetime and store command receipts to avoid blind retries.
- Authenticate browser requests with a generated local connection key.
- Reject unknown hosts, cross-site origins, and unenrolled sessions.
- Stable computer UUID on the host; every listed session includes computer identity. This is the starting boundary for multiple computers, not a completed multi-computer feature.

Only the two user-created test sessions are enrolled. Automatic discovery and attachment to all conversations are later work.

## Run

Requires Python 3.11+ on the host. No pip packages are needed for the service.

```sh
python3 -m prototype.server
```

The first start creates `reports/prototype/config.json` with a random connection key, stable computer identity, and an empty session list. On this machine, that private file has already been populated with the two selected test sessions. A fresh clone must enroll sessions in that local file before they appear.

For same-network phone testing, use the Mac's current private IPv4 address:

```sh
python3 -m prototype.server --lan-address YOUR_MAC_PRIVATE_IP
```

Open `http://YOUR_MAC_PRIVATE_IP:47931/` on the phone and enter the generated connection key, or use a privately generated link ending in `/#key=...`. The browser removes the key from the address bar and keeps it in session storage. The current machine's QR image is stored privately at `reports/prototype/phone-connection.png`. It contains the connection key; do not commit or publicly share it.

This local HTTP prototype is for the user's trusted network. Internet access, TLS, per-device pairing/revocation, background notifications, and a native Android app remain separate milestones. Do not expose the prototype by forwarding its port to the internet. Keep the Mac awake and both desktop sessions open.

Stop with Ctrl+C. The service is a foreground development process, not an installed background service. Provider restarts may require updating the enrolled registry/transcript paths. The connection link also changes if the Mac's LAN address changes.

## Local configuration

Private configuration contains `computer: {id, name}`, `token`, and `sessions`.

Each enrolled session has `id` (provider UUID), `provider` (`codex`/`claude`), `title`, `workspace` (absolute path), and `transcript` (absolute path). Codex also has `binary`, pointing to its tested bundled executable. Claude has `registry`, pointing to the selected live session's metadata file. The service checks conversation identity before dispatch; Claude also checks runtime identity and the inbox's owner/type.

Keys, receipt records, actual session UUIDs, transcript paths, generated QR images, and screenshots stay under the Git-ignored `reports/` directory. Only public source, tests, and documentation are published.

## Verification completed

61 local automated tests pass, including transcript filtering, partial records, session identity, duplicate commands, uncertain delivery, native-question detection, and the question-hook response flow. The human's Dark selection also passed the live native-tool test described in [QUESTION_BRIDGE.md](QUESTION_BRIDGE.md). HTTP checks returned 401 without authentication, 200 with authentication, and 403 for a foreign Origin.

A temporary Chromium browser submitted a harmless marker through the actual web composer to **each** test conversation. Exact assistant replies appeared in the browser from both original desktop sessions. The browser also verified that the connection key was removed from the URL.

Rendered screenshots were captured and inspected at 390×844 (phone), 360×800 (small phone), and 1280×900 (desktop). Neither phone nor desktop layouts had horizontal overflow. The final Claude view includes both incoming messages and replies, with internal peer-routing instructions removed from the displayed content. Dark theme, screen-reader operation, largest font scaling, and full failure-state rendering have not yet passed a complete design finish gate; this is a functional prototype for user feedback.

## Test it

1. Open the prototype on the Mac or scan the private QR with your phone on the same network.
2. Open Codex test chat and send “Reply HELLO FROM CODEX. Do not run tools or change files.”
3. Confirm the reply appears in the prototype and original desktop chat.
4. Repeat with Claude test chat and “HELLO FROM CLAUDE.”
5. Check reading, switching conversations, drafting, and returning from another tab.

The displayed send status indicates queue/inbox submission, not guaranteed completion. The assistant's reply in the timeline is the useful confirmation. Tool approval decisions still happen in the desktop app. No automatic “yes” or inferred consent is implemented.

## After user feedback

If the shared inbox/reply workflow is useful, build the native Android vertical slice, typed service contracts, automatic project/session discovery, and robust event replay. Keep the current host identity model; add a device registry and independent pairing for each computer. A client identifies a session by `(computerId, provider, sessionId)` and never assumes a project name or provider UUID identifies it across machines.

Remote-network choice is deferred until the local prototype is evaluated, per the user. Google Play services are available on the user's phone, so FCM remains a viable notification candidate. Questions and approvals need separately verified adapters before either is enabled in the UI.
