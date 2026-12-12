# Test Android and iPad 0.3.1

The private setup URL is in `reports/mobile/setup-url.txt`. Open that link on the computer or phone to download the APK or unsigned IPA. The companion must remain running; its setup webpage does not need to stay open. This Mac now runs it as a login agent. The installed runtime, private state and logs live under `~/Library/Application Support/ZCoder/`; the private setup URL file stays in this checkout's `reports/mobile/`.

1. Install the APK on Android, or import the unsigned IPA into LiveContainer on iPad. Existing private local prototype connections remain compatible.
2. Open the setup page on the computer. It displays **Computer online/offline**, a fresh pairing QR, the **six-character letter/number code below it**, the computer address and a separate five-minute code countdown.
3. In the app choose Add computer → Scan QR. If the camera/scanner is unavailable, choose **Use connection code** and enter the displayed computer address plus code. Paste is allowed. Successful enrollment consumes the code; generate another for a second device.
4. QR expiry means Generate a new code. It does not mean Mac offline and does not disconnect an already paired phone. Device trust expiry/revocation shows Pair again; a failed heartbeat shows Offline. Sending and chat entry pause while offline.
5. Select the computer, search projects/titles/descriptions and filter Claude/Codex. Locally available main-session history is discovered automatically. Hide/restore affects this app's list rather than deleting original provider transcripts. Large lists and messages use lazy rendering and cursor pages; the chat window retains a view bounded by 600 messages and about 4 MiB of text and can continue loading earlier pages. Large messages collapse with an explicit expand/copy control.
6. Open a conversation to read/reply. Eligible Claude choices have explicit options and Submit answer. Scoped permission requests show the full bounded tool input and Allow once / Deny. Unsupported native Codex forms show status unknown/desktop-only; portable MCP questions have their own resolvable forms.
7. Attach an image, video or file with Attach/paperclip. Uploads show progress and offer retry/removal. Send delivers a verified local file reference with your text to the original assistant; it may need its own file-reading permission. Native inline image/video submission is not claimed.
8. Open Chat details for context/token/model information and Usage for actual quota windows/reset times. Unknown counters remain unavailable. API-equivalent cost estimates are separate from subscription billing. Saved Codex resets have an explicit review/confirmation; no reset is redeemed automatically.
9. Allow notification permission. Foreground event alerts are available. Android's unconfigured background fallback is deferred WorkManager LAN/VPN polling, not immediate push. For live background push/remote access, follow [configuration](REMOTE_ACCESS.md). LiveContainer remote push is unsupported.

For deliberate provider send tests, use only your explicitly enrolled test conversations. The protected Z-Tube project remains read-only. The current source pass did not send test prompts to any unrelated chat and did not redeem banked resets.

## Desktop operation

```sh
python3 -m tools.mobile_test start --discover --name "Home Mac"
python3 -m tools.mobile_test stop
```

Optional VPN endpoint: add `--vpn-address <Tailscale IPv4>`. New machines need their own source checkout, compatible provider installation, and independent pairing. The companion can locate supported installed Codex executables; unsupported provider surfaces remain read-only.

Project-scoped Claude hooks/MCP are installed with `python3 -m tools.install_integrations --claude-project /absolute/project/path`; a fresh provider session must load them. They are installed for this z-coder-mcp project, not for every project on the Mac. The portable Codex question MCP has been registered locally; it is separate from built-in native callbacks. See [integration boundaries](INTEGRATIONS.md).
