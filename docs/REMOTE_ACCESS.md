# Away from home, and instant alerts

Your chats, files and provider logins stay on your Mac. The phone talks to the companion on the Mac directly: over your Wi-Fi at home, and over Tailscale everywhere else. Never open the companion's port to the internet.

## Anywhere, with Tailscale

1. Install [Tailscale](https://tailscale.com/download) on the Mac and on the phone or iPad. Sign in to both with the same account.
2. Pair as usual, on the same Wi-Fi. There is nothing else to enter: the companion tells the app every address the Mac has, including its Tailscale one.
3. Turn Wi-Fi off on the phone and open Z Coder. It moves to the Tailscale address by itself, and back again at home.

If the Mac gets its Tailscale address after you paired, open the app once at home so it learns the new address.

## Instant Android alerts

Without this, Android checks for alerts in the background about every 15 minutes. With it, they arrive at once. Google only ever sees that something happened (for example "a question is waiting") and which chat ID it belongs to. The phone fetches the text from your Mac.

1. In the [Firebase console](https://console.firebase.google.com), create a project. Google Analytics is not needed.
2. Add an Android app with the package name `com.izsk.zcoder` and download `google-services.json`.
3. Under Project settings, Service accounts, choose Generate new private key.
4. On the Mac:

   ```bash
   make push services=~/Downloads/google-services.json key=~/Downloads/your-key.json
   ```

   This checks both files, keeps what it needs in the companion's private folder and confirms that Google accepts the key. Delete both downloads afterwards.
5. Open Z Coder on the phone. Computers, Settings shows "Instant alerts are on."

## Choosing alerts

Computers, Settings has a switch for each kind of alert and for quiet hours, per device. Muting a chat (hold it on iPad, or its menu on Android) applies to all your devices. Muted and quiet alerts still appear in the Inbox.

Answers, replies and low- or medium-risk permissions can be sent from an Android notification after unlocking. High-risk permissions have to be opened first. The lock screen shows a generic line unless you allow Android to show private notification content.

## iPhone and iPad

Alerts show while the app is open. Background alerts need a build signed with an Apple developer account, the Push Notifications capability and the `APNS_*` values from `.env.example`. An app installed through LiveContainer cannot receive them.

## Pairing and trust

Everything between a device and the Mac is encrypted. The Mac makes its own certificate, and the pairing QR code carries that certificate's fingerprint, so a device refuses any other computer that answers in its place. A typed code cannot carry it: the app then trusts the first Mac that answers at that address. Devices use port 47932. Port 47931 is unencrypted and only answers on the Mac itself.

To replace the certificate, delete `tls-cert.pem` and `tls-key.pem` from the companion's `state` folder, run `make install` and pair every device again.

A pairing code works once, for five minutes, and at most ten codes can be tried in that time. A paired device stays trusted for 90 days after it was last used and can be revoked under Computers, Settings.
