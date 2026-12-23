# What works, and what does not: 0.4.0

December 22, 2026, America/Toronto. Test evidence is in [NATIVE_BUILD_RESULTS.md](NATIVE_BUILD_RESULTS.md).

## Works

- **Inbox:** every question, permission request and failure from every paired Mac in one list. Allow once or Deny, with the full command and a risk note. High-risk requests ask twice. No permanent permission is ever granted from a device.
- **Where to ask:** automatic (the Mac when you are at it, the device when you are away), or always one of them.
- **Alerts:** a switch for each kind, quiet hours and muted chats. Android can answer from the notification.
- **Chats:** formatted messages, activity steps, changed files, search across all chats, pin, rename, mute and hide, saved prompts. Attach photos and videos from the camera or the gallery, and any file.
- **Start, steer and stop:** new Claude and Codex chats in folders approved on the Mac, with a choice of model and effort.
- **Usage:** limits, whether they will last until the reset, a week by day, project and model, estimated API cost, saved Codex resets.
- **Android:** Home Screen widget and Quick Settings tile. **iPad:** split view and keyboard shortcuts.
- **Connection:** encrypted, and tied to the Mac's own certificate. Works over Wi-Fi or Tailscale, and moves between them.

## Limits

- Codex's own built-in questions and permission prompts cannot be answered remotely; it offers no way to do that. Codex can ask through the `ask_mobile_question` tool instead.
- Claude questions and approvals need the hooks in that project and a chat started after they were added.
- LiveContainer cannot receive background alerts. Those need a build signed with an Apple developer account.
- Chats indexed before 0.4.0 show no activity steps for old work, and Codex daily totals start from the update.
- Claude's personal offers cannot be read; there is a link to the official page.
- Attachments are file references, not images or video inside the prompt.
- Pairing with a typed code trusts the first Mac that answers at that address. The QR code carries the Mac's fingerprint, so prefer it on a network you do not control.

## Not tried yet

- Android on a real device or emulator since 0.4.0, including the widget, the tile and updates
- Live Firebase alerts, Tailscale on cellular, and a second Mac

## Left out on purpose

A hosted relay, a code editor or terminal, "Always allow" from a device, and spending saved resets automatically.

## User feedback

- December 12, 2026: the pairing page button touched the QR card. Fixed in 0.4.0: the code, address and button now sit beside the QR with their own spacing.
