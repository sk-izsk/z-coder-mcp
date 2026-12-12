"""One private state location shared by installed daemon, hooks and MCP tools."""
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
INSTALL=Path.home()/'Library/Application Support/ZCoder'


def state_directory():
    override=os.environ.get('ZCODER_STATE_DIR')
    if override:return Path(override).expanduser().resolve()
    installed=INSTALL/'state'
    return installed if (installed/'config.json').is_file() or (INSTALL/'installed.json').is_file() else ROOT/'reports/prototype'
