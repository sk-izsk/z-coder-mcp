"""Start/stop the local mobile-test bridge and prepare private device setup files."""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
from companion.paths import state_directory
DIRECTORY = state_directory()
MOBILE = ROOT / "reports/mobile"


def private_file(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(text)
    os.chmod(path, 0o600)


def stop():
    record = MOBILE / "service.json"
    if not record.exists():
        return
    saved = json.loads(record.read_text())
    if saved.get("managedByLaunchd"):
        subprocess.run(["launchctl","bootout",f"gui/{os.getuid()}/com.izsk.zcoder.companion"],capture_output=True)
        record.unlink(missing_ok=True);return
    command = subprocess.run(["/bin/ps", "-p", str(saved["pid"]), "-o", "command="], capture_output=True, text=True).stdout
    if ("companion.server" in command or "prototype.server" in command) and str(DIRECTORY) in command:
        os.kill(saved["pid"], signal.SIGTERM)
        for _ in range(30):
            try:
                os.kill(saved["pid"], 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
    record.unlink(missing_ok=True)


def start(address, port, enable_discovery=True, protect=(), computer_name=None):
    MOBILE.mkdir(parents=True, exist_ok=True, mode=0o700)
    from companion.health import addresses, reachable
    address = address or next(iter(addresses()), "127.0.0.1")
    if not reachable(address):
        raise ValueError("A private LAN address is required.")
    config_path = DIRECTORY / "config.json"
    from companion.app import load_config
    was_new=not config_path.exists()
    config=load_config(DIRECTORY)
    if was_new:config["computer"]["name"]=socket.gethostname().split(".")[0]
    if computer_name:
        if len(computer_name.strip())>80 or any(ord(c)<32 for c in computer_name):raise ValueError("Use a computer name of 1–80 visible characters.")
        config["computer"]["name"]=computer_name.strip()
    config["discoveryEnabled"]=enable_discovery
    if protect:
        config["protectedWorkspaces"] = sorted(set(config.get("protectedWorkspaces", [])) | {str(Path(p).resolve()) for p in protect})
    # Follow only explicitly enrolled session identities after a desktop restart.
    for session in config["sessions"]:
        if session["provider"] != "claude":
            continue
        for registry in (Path.home() / ".claude/sessions").glob("*.json"):
            try:
                metadata = json.loads(registry.read_text())
                if metadata.get("sessionId") == session["id"] and metadata.get("cwd") == session["workspace"]:
                    session["registry"] = str(registry)
                    break
            except (OSError, ValueError):
                continue
    private_file(config_path, json.dumps(config, indent=2))
    managed=(Path.home()/"Library/LaunchAgents/com.izsk.zcoder.companion.plist").exists()
    if managed:
        from companion.desktop_agent import install
        install(port)
        process=None
    else:
        stop()
    with (MOBILE / "bridge.log").open("ab") as log:
        command=[sys.executable,"-u","-m","companion.server","--directory",str(DIRECTORY),"--port",str(port),"--lan"]
        if not managed: process = subprocess.Popen(command, cwd=ROOT,
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    if not managed: private_file(MOBILE / "service.json", json.dumps({"pid": process.pid, "address": address, "port": port}))
    for _ in range(50):
        if process is not None and process.poll() is not None:
            raise RuntimeError("The bridge could not start. Check reports/mobile/bridge.log.")
        try:
            request = urllib.request.Request(f"http://127.0.0.1:{port}/api/sessions", headers={"Authorization": "Bearer " + config["token"]})
            with urllib.request.urlopen(request, timeout=1) as response:
                if json.load(response)["computer"]["id"] == config["computer"]["id"]:
                    break
        except OSError:
            time.sleep(0.1)
    else:
        raise RuntimeError("The bridge did not become ready.")
    from companion.tls import identity
    link = f"https://{address}:{port + 1}/#key={config['token']}&fp={identity(DIRECTORY)[2]}"
    setup = f"http://127.0.0.1:{port}/mobile#key={config['token']}"
    private_file(MOBILE / "connection.txt", link)
    private_file(MOBILE / "setup-url.txt", setup)
    print(f"Mobile bridge ready on {address}:{port + 1}; {len(config['sessions'])} enrolled chats.")
    print("Pair a device with: make pair. The private link is in reports/mobile/; no key is printed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "stop"), default="start", nargs="?")
    parser.add_argument("--address")
    parser.add_argument("--name",help="Display name of this computer")
    parser.add_argument("--port", type=int, default=47931)
    parser.add_argument("--discover", action=argparse.BooleanOptionalAction, default=True, help="Read-only discovery of all locally available provider conversations")
    parser.add_argument("--protect", action="append", default=[], help="Project path to exclude from remote interaction (history remains readable)")
    args = parser.parse_args()
    if args.action == "stop":
        stop()
    else:
        start(args.address, args.port, args.discover, args.protect,args.name)


if __name__ == "__main__":
    main()
