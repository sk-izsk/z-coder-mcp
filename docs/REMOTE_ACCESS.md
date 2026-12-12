# Private remote access and notification configuration

The native 0.3 client supports trusted LAN IPv4 and Tailscale's `100.64.0.0/10` addresses. Coding, files and provider credentials stay on the computer. The companion must stay running; closing the setup webpage is safe. Each computer runs its own companion and pairs separately.

For the first remote deployment, use a private VPN rather than exposing the LAN HTTP service publicly. This replaces the earlier mandatory hosted-relay proposal for this device-test release. It avoids a third service handling conversation traffic and is sufficient for the user's anywhere-access goal once the VPN is installed and signed in on both devices. A hosted opaque relay remains a future alternative, not an implemented feature.

1. Install/sign in to Tailscale on the computer and phone/iPad. Restrict tailnet access to your devices.
2. Obtain the computer's Tailscale IPv4 address. Start the companion with both `--lan-address <LAN IPv4>` and `--vpn-address <Tailscale IPv4>`.
3. Open its private setup page using the VPN address. Pair with the QR, or enter that address and the six-character code.
4. Test on cellular with Wi-Fi off. This has not been validated on the user's devices because Tailscale is not installed/configured here.

The six-character code is an enrollment secret, not a global computer-discovery address. Manual entry needs the displayed computer address as well. Codes expire in five minutes, permit one enrollment, and are globally throttled to ten attempts per five minutes. The QR and code expire together. Paired-device trust lasts 90 days and can be revoked independently; QR expiry does not indicate that the computer is offline. Legacy private links remain supported for existing local prototype installations and do not have the new per-device expiration semantics.

## Android push

The app initializes Firebase at runtime from public project settings returned by its authenticated companion; no service-account key goes into the APK. Export the Firebase fields listed in `.env.example` into your shell, then install/reinstall the login agent so it copies only these specific settings into its private plist. Install `requirements-optional.txt`, and give `GOOGLE_APPLICATION_CREDENTIALS` the private service-account JSON path. Use that same Firebase Android application ID/package. Reconnect the app after configuring, allow Android notification permission, and pair through a code so delivery can be bound to a revocable device grant.

FCM sends only generic activity/routing data; the phone fetches chat text from the authenticated computer. Pending notifications open the exact computer/conversation where available. Eligible single-question choices and text replies have native notification actions; permission approvals require opening the full review screen. WorkManager provides deferred LAN/VPN checks without Firebase; Android chooses their timing (minimum periodic interval is 15 minutes), so this fallback is not immediate push. Foreground polling runs only while the app is visible.

The server adapter and Android receiver compile, but **live FCM delivery is not validated**: no Firebase project credentials are present. Remote connection-loss notifications are detected by the phone's checks; a powered-off computer cannot send its own last-minute push.

## Apple push

Configure APNs key/team/topic environment variables, sign a normal app build with the Push Notifications capability and appropriate entitlement, and set `ZCoderRemotePushEnabled` to true in its Info.plist. The optional server uses provider-token authentication over HTTP/2. Apple registration status is visible in the app.

**LiveContainer cannot receive remote push.** Its build still supports foreground chat, local activity notifications while running, usage, pairing, files and question forms. Signing and an APNs account are external requirements, not features a source change can provision. No live APNs delivery is claimed.

## Usage resets and offers

The companion reads real Codex reset-credit summaries using `account/rateLimits/read`. Newly reported banked reset IDs/count increases create deduplicated availability events. A confirmed app action calls `account/rateLimitResetCredit/consume` with one persisted idempotency key bound to the reviewed account. The active account is rechecked in the same RPC process before consumption. Transport retries retain that key; successful outcomes are durable receipts. No collector auto-redeems or buys a reset.

Usage reductions and scheduled window resets are reported as observed recovery. A deadline passing alone does not prove that the provider restored access. Stale readings do not generate recovery notifications. Claude quota windows are read through the optional SessionWatcher MCP; its current schema does not expose personalized claimable promotions. The app links to official Usage for those offers and does not invent eligibility or automate terms acceptance.

Provider references: [Codex resets](https://help.openai.com/en/articles/20001498-how-resets-work-in-codex), [Tailscale addresses](https://tailscale.com/docs/concepts/tailscale-ip-addresses), [Firebase Android release notes](https://firebase.google.com/support/release-notes/android).
