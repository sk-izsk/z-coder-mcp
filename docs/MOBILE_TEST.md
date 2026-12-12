# Test live desktop chats on Android and iPad

This is the 0.2.0 local-network vertical slice. It connects the native apps to the existing Python desktop bridge. It is not the full remote-access/push release.

## What works in this milestone

- Authenticate using the Mac's private connection link; supported installed apps can open it through the `zcoder` URL scheme.
- Load the real computer and the explicitly enrolled Codex/Claude test conversations, with project/provider search and filters.
- Read public user/assistant messages, refresh the active conversation while foregrounded, and load earlier pages.
- Send text/emoji into the original desktop conversation. Show queue/inbox submission separately from an actual assistant reply.
- Answer eligible Claude hook questions with explicit single/multiple choices. Unconnected native forms remain visibly desktop-only; no permission approvals are inferred.
- Hide/restore chats locally, with computer-scoped persistent visibility markers.
- Block conversation entry/sending when the bridge is unreachable or rejects the key. Preserve in-memory drafts during disconnects.
- Guard uncertain message delivery: keep the draft, persist a warning marker, and require the user to check the desktop before sending again. Never automatically retry a POST.
- Use messaging-oriented glass navigation/composer controls, readable solid message surfaces and true-black dark backgrounds. iPad uses native Liquid Glass where available; older iOS falls back to material. Android uses restrained backdrop blur in chrome, with translucent control surfaces and dark message bubbles.

## Start the bridge on the Mac

Keep the two enrolled desktop test chats open and the Mac awake. The helper follows only their existing session IDs when Claude assigns a fresh process registry. It does not enroll or send to unrelated project conversations.

```sh
python3 -m tools.mobile_test start
```

The bridge runs as a detached development process, so the terminal/setup webpage can close. It does not automatically start after a Mac reboot. Restart it with the command above after a reboot or a LAN address change. Stop it with `python3 -m tools.mobile_test stop`.

Private handoff files are under the ignored `reports/mobile/` folder:

| File | Purpose |
| --- | --- |
| `setup-qr.png` | Scan to open the authenticated download/setup page |
| `setup-url.txt` | Private setup URL if scanning is unavailable |
| `connection.txt` | Full connection link for the native Add computer field |
| `bridge.log` | Development bridge log, without credentials/message bodies |

The QR contains the prototype's reusable connection key. It is not the future single-use pairing QR and has no enrollment countdown. Keep it private. The helper reuses the earlier prototype's private `qrcode` encoder when present; QR PNG serialization uses Python's standard library. Without that encoder, the text links still work.

## Install and connect

1. Put the phone/iPad and Mac on the same trusted local network.
2. Scan `setup-qr.png` with the device camera, or open the private setup URL on the device.
3. Download the Android APK or unsigned iPad IPA from that page. These downloads require the private connection key; unauthenticated requests are rejected.
4. Android: install the APK, returning to the setup page afterward. Tap Open in Z Coder, accept the system prompt, and let it connect. Alternatively, copy the connection link and paste it into Add computer.
5. iPad/LiveContainer: import the IPA into LiveContainer, open Z Coder, and paste the copied connection link into Add computer. A guest app may not receive its own custom URL scheme through LiveContainer; manual paste is the supported fallback. For a normal installed app, Open in Z Coder can be used.
6. Allow local-network access on iPad when asked. The Mac should show Online with its enrolled conversations.
7. Open Claude question test or Codex test chat. Send `Reply HELLO FROM MY PHONE. Do not run tools or change files.` Confirm the assistant response appears in both the native app and the original desktop chat.
8. To test a Claude choice, ask that same enrolled desktop conversation to call AskUserQuestion with two or three choices. Choose an answer in Z Coder and submit. Do not substitute an ordinary chat reply for an unsupported native form.

Android stores remembered connection links encrypted with an OS Keystore key. iOS uses Keychain. If an unsigned/LiveContainer environment cannot access Keychain, the app continues with a session-only connection and reports that it must be pasted again after closing. It does not silently save the key as plaintext.

Dark appearance follows the device setting. Check both appearances, the compact phone layout, larger text, scrolling older messages, the keyboard/composer, switching chats, and airplane mode/reconnection. Hiding a chat must survive an app restart and must not delete the original desktop conversation.

## Current limits

Only the two explicitly enrolled test conversations are listed. Automatic project discovery, multiple live computer connections, internet relay, device-bound QR pairing, notifications, attachments, authoritative typing state and usage telemetry are not part of this build. History is paged at 50 messages, bounded to 600 messages in the client window; the reference bridge still limits a transcript to 8 MB and scans that bounded file. This is not the final large-history storage implementation.

Use this HTTP prototype only on the trusted local network; do not forward its port or expose it through a public tunnel. The production trust/relay protocol remains separate. LiveContainer cannot receive remote push; the foreground test does not change that limitation.
