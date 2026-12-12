"""Locate a compatible Codex executable without starting a coding session."""
import os
from pathlib import Path
import shutil
import subprocess


def codex_binary(config):
    explicit=config.get('codexBinary') or next((s.get('binary') for s in config.get('sessions',[]) if s.get('provider')=='codex' and s.get('binary')),None)
    if explicit and Path(explicit).is_file() and os.access(explicit,os.X_OK):return explicit
    candidates=[]
    installed=shutil.which('codex')
    if installed:candidates.append(Path(installed))
    bundles=list(Path('/Applications').glob('*.app'))+list(Path('/Applications').glob('*/*.app'))+list((Path.home()/'Applications').glob('*.app'))
    for app in bundles:
        candidates.extend([app/'Contents/Resources/codex',app/'Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex'])
    for path in dict.fromkeys(candidates):
        if not path.is_file() or not os.access(path,os.X_OK):continue
        try:
            result=subprocess.run([str(path),'queue','--help'],capture_output=True,text=True,timeout=3)
            if result.returncode==0 and '--thread' in result.stdout:return str(path)
        except (OSError,subprocess.TimeoutExpired):pass
    return None
