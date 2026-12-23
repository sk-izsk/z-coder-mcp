# Set up Z Coder on your phone and iPad

## On the Mac

```bash
make install
```

This keeps the companion running: it starts at login and restarts itself. Its private files live in `~/Library/Application Support/ZCoder/`. If macOS asks whether Python may accept incoming connections, allow it, or your devices cannot reach the Mac.

```bash
make pair
```

This opens the pairing page. It only opens on the Mac itself.

## On the device

1. Get the app from the pairing page's **Get the app** section, then move the file to the device. Android installs the APK. An iPad imports the IPA into LiveContainer.
2. In the app, choose **Connect a Mac** and scan the QR code. Without a camera, turn on **Use connection code** and type the address and six-character code shown beside it.
3. Allow notifications when asked.

A code works once and expires after five minutes. Choose **New code** for the next device. An expired code never disconnects a device that is already paired.

Devices paired with a version before 0.4.0 show **Pair again** once, because connections are encrypted now.

## Let the phone answer questions and approvals

Claude asks through hooks, one project at a time. Start a new Claude chat afterwards; chats already open do not have them.

```bash
make hooks project=/path/to/project
```

To also start and stop chats in a project from the phone, approve it instead. This sets up the hooks too.

```bash
make approve project=/path/to/project
```

## Android signing key

Do this once, before installing the app for daily use. Android accepts an update only when it is signed with the same key as the installed app, so back up both files the script names. The first app signed with your key cannot replace a test build: uninstall that one first.

```bash
make android-key
```

```bash
make apk
```

After that, build a new version with `make apk`, run `make install`, and the phone offers **Update Z Coder** under Computers, Health and devices.

## Good to know

- Tap **+** in a chat to take a photo or video, choose from your gallery, or browse files. Up to 10 at a time, 100 MB each.
- Files you attach are copied to the Mac and given to the assistant as a file path. It may ask permission to read them.
- Large chats keep about 600 messages on screen and load earlier ones as you scroll.
- Costs are what the tokens would cost through the API, not what your subscription charges.
- A saved Codex reset is only used after you confirm it.
- iPad keyboard: ⌘1 to ⌘4 switch tabs, ⌘F searches chats, ⌘N starts a chat, ⌘Return sends.
- For away from home and instant alerts, see [REMOTE_ACCESS.md](REMOTE_ACCESS.md).
