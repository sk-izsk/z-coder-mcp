# Development: desktop feasibility milestone

The first code milestone implements repeatable inventory and a bounded Codex protocol probe. It does not yet implement session synchronization, replies, notifications, or the Android UI. These tools are Python standard-library experiments; they do not change the proposed TypeScript service/Kotlin app architecture.

## Run locally

Requires Python 3.11+; inventory supports macOS only. Tests use synthetic subprocesses and temporary files and can run on macOS/Linux.

```sh
make test
make doctor
python3 -m tools.desktop_doctor --output reports/desktop-inventory.json
```

The doctor reads process executable names with `ps`, app version metadata from Info.plist, and Unix/TCP listener metadata with `lsof`. It does not inspect process arguments, environment variables, transcripts, account files, or credentials. It neither connects to sockets nor starts/stops provider processes. It redacts home/volume identities in reports, but local topology and endpoint identifiers still warrant keeping reports private. The `reports/` directory is excluded from Git.

Exit 0 means process inventory ran, not that desktop attachment works. Exit 2 means process inspection was unavailable/restricted/unsupported. A socket or listener's presence is always marked unverified. `lsof` no-match and permission ambiguity are represented explicitly.

## Probe a known Codex control endpoint

Only use a socket established to belong to the selected Codex App Server. An app-tools, browser-use, Chromium singleton, or Claude peer socket is not a Codex control endpoint.

```sh
python3 -m tools.codex_probe \
  --socket /absolute/path/to/app-server-control.sock \
  --binary /absolute/path/to/matching/codex \
  --timeout 5
```

The probe uses `codex app-server proxy --sock ...`. It sends only `initialize` and `initialized`; it never starts a daemon or requests session history. It limits runtime and response size, discards raw error/notification content, closes its connection, and terminates only its own proxy process. Exit 0 means protocol initialization succeeded. Session access and control remain explicitly unproven even after a successful handshake. Exit 2 includes missing sockets, timeout, invalid/unexpected protocol data, and proxy errors.

The wire flow follows the [Codex App Server initialization documentation](https://developers.openai.com/codex/app-server/). The proxy option was verified against the locally installed CLI's help output. Initializing a protocol connection alone cannot establish callback routing or ownership of desktop sessions.

## Live inventory findings — December 11, 2026

The user date is America/Toronto. Full machine-specific inventory is kept locally in `reports/desktop-inventory.json`, not committed.

| Component | Observation |
| --- | --- |
| Official Codex desktop host | Running from `ChatGPT.app` under a nonstandard Applications subfolder; bundle ID `com.openai.codex`; version `26.1209.21633` |
| Bundled Codex CLI | `0.177.0-alpha.2.1`, different from terminal CLI `0.177.1` |
| Codex agent processes | Two observed; anonymous Unix peers reported; no named Unix control path or TCP listener reported for these processes |
| Codex main app | Other app-tools/browser/Chromium sockets observed; these are not established App Server control endpoints |
| Default Codex control socket | Absent; the actual probe returned `status: absent`, exit 2, without launching a proxy |
| Claude Desktop | Running from a nonstandard Applications subfolder; version `19.9903.1` |
| Claude Desktop Code runtimes | Two observed; bundle versions `2.1.345`, different from terminal CLI `2.1.325` |
| Claude endpoints | Per-process `/tmp/cc-socks/…` sockets and loopback TCP listeners observed; protocol and independent control are unverified |

These observations update the earlier limited search that found neither app in the root of `/Applications`. They establish which installed apps to test and show why terminal-only version checks are insufficient.

Public Claude issue reports associate `cc-socks` with cross-session messaging, which is a possible research lead. They do not establish ordinary user chat submission, approval control, or a supported third-party connection contract. No message was sent to those sockets. [Claude issue #89401](https://github.com/anthropics/claude-code/issues/89401)

The current blocker is identifying supported independent attachment/input paths for these exact desktop hosts. No existing work session has been resumed, stopped, or modified by these experiments.

## Validation completed

`make test` passed 24 tests. Coverage includes process parsing with spaces/nested bundles; helper exclusion; blocked inventory; identity redaction; listener ambiguity; fake socket rejection; fragmented protocol messages; unrelated/private notifications; invalid JSON and schema; protocol errors; excessive output; process timeout; and missing endpoint behavior. The Codex probe's successful handshake tests use synthetic proxy subprocesses; no successful live desktop handshake has been demonstrated.

GitHub Actions is configured to run these tests on pushes to `dev` and pull requests. Local passing tests are distinct from a remotely confirmed CI run.

## Next experiment

1. Establish whether the installed Codex desktop host has an authorized external-client transport beyond its anonymous connections. Confirm any proposed endpoint is the session owner before sending anything.
2. Check the documented Claude cross-session/input surface and its desktop-specific restrictions. Distinguish peer messages from normal user turns and permission decisions.
3. If a suitable route exists, test it against an explicitly selected disposable session and capture the evidence required by [FEASIBILITY.md](FEASIBILITY.md).
4. Record blocked capabilities and revise scope if the original desktop requirement cannot be met. An independently launched replacement session will not pass the gate.
