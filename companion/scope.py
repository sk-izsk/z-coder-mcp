"""One interaction boundary shared by discovery, HTTP, hooks and MCP."""
from pathlib import Path
import sys


def accepts_messages(registry):
    """Claude sessions with the message format this companion was tested with: desktop chats and background ones."""
    return registry.get("peerProtocol")==1 and (registry.get("entrypoint")=="claude-desktop" or registry.get("kind")=="bg")


def interaction_blocked(cwd,protected_workspaces=(),protected_sessions=(),provider=None,session_id=None):
    if provider and session_id and provider+':'+session_id in protected_sessions:return True
    if not isinstance(cwd,str) or not cwd:return True
    path=str(Path(cwd).resolve())
    # macOS names commonly refer to the same case-insensitive volume; conservative
    # matching also prevents an alternate spelling from weakening a project grant.
    if sys.platform=='darwin':path=path.casefold()
    for root in protected_workspaces:
        parent=str(Path(root).resolve())
        if sys.platform=='darwin':parent=parent.casefold()
        if path==parent or path.startswith(parent.rstrip('/')+'/'):return True
    return False
