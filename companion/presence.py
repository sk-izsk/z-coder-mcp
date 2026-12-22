"""Decide whether a question goes to the desk or to the phone. The user can always choose."""
import json
from pathlib import Path
import re
import subprocess
import sys

FILE='presence.json'
MODES=('auto','phone','desk')
AWAY_AFTER=120


def mode(directory):
    try:value=json.loads((Path(directory)/FILE).read_text())['mode'];return value if value in MODES else 'auto'
    except (OSError,ValueError,KeyError,TypeError):return 'auto'


def set_mode(directory,value):
    if value not in MODES:raise ValueError('Choose auto, phone or desk.')
    from companion.question_bridge import save
    save(Path(directory)/FILE,{'mode':value})


def idle_seconds():
    """Seconds since the keyboard or pointer was used; None where that cannot be known."""
    if sys.platform!='darwin':return None
    try:text=subprocess.run(['/usr/sbin/ioreg','-c','IOHIDSystem','-d','4','-k','HIDIdleTime'],capture_output=True,text=True,timeout=2).stdout
    except (OSError,subprocess.TimeoutExpired):return None
    match=re.search(r'"HIDIdleTime"\s*=\s*(\d+)',text)
    return int(match[1])/1e9 if match else None


def at_desk(directory,waiting=False):
    """While a question already waits on the phone, only fresh activity brings it back to the desk."""
    chosen=mode(directory)
    if chosen!='auto':return chosen=='desk'
    idle=idle_seconds()
    return idle is not None and idle<(4 if waiting else AWAY_AFTER)


def report(directory):
    idle=idle_seconds()
    return {'mode':mode(directory),'answering':'desk' if at_desk(directory) else 'phone','idleSeconds':idle}
