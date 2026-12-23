"""Install project-scoped Claude hooks/MCP and the optional user Codex MCP registration."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys

from companion.paths import state_directory,INSTALL
ROOT=Path(__file__).resolve().parent.parent


def install_claude(project):
    project=Path(project).resolve()
    config=json.loads((state_directory()/'config.json').read_text())
    if any(project==Path(p).resolve() or project.is_relative_to(Path(p).resolve()) for p in config.get('protectedWorkspaces',[])):
        raise ValueError('Cannot install interaction hooks in a protected project')
    target=project/'.claude/settings.local.json';target.parent.mkdir(parents=True,exist_ok=True)
    data=json.loads(target.read_text()) if target.exists() else {}
    hooks=data.setdefault('hooks',{})
    runtime=INSTALL/'runtime' if (INSTALL/'runtime/companion/claude_hooks.py').is_file() else ROOT
    command=shlex.join([sys.executable,str(runtime/'companion/claude_hooks.py')])
    question=command+' --question'
    scripts={str(base/name) for base in (ROOT,runtime) for name in ('companion/claude_hooks.py','prototype/claude_question_hook.py')}
    # Whichever Python installed it: a second copy would ask the phone everything twice.
    def owned(text):
        try:return any(part in scripts for part in shlex.split(text or '')[:2])
        except ValueError:return False
    for event,groups in hooks.items():
        for group in groups:group['hooks']=[h for h in group.get('hooks',[]) if not owned(h.get('command'))]
        hooks[event]=[group for group in groups if group.get('hooks')]

    registrations=[('PreToolUse','AskUserQuestion',question,600),('PermissionRequest','*',command,600)]
    registrations.extend((event,'*',command,5) for event in ('UserPromptSubmit','PreToolUse','PostToolUse','Stop','StopFailure','SessionEnd'))
    for event,matcher,script,timeout in registrations:
        groups=hooks.setdefault(event,[])
        if not any(g.get('matcher')==matcher and any(h.get('command')==script for h in g.get('hooks',[])) for g in groups):
            groups.append({'matcher':matcher,'hooks':[{'type':'command','command':script,'timeout':timeout}]})
    # Installing it here is the approval; otherwise Claude stops to ask about it in every new chat.
    trusted=data.setdefault('enabledMcpjsonServers',[])
    if 'zcoder-human-questions' not in trusted:trusted.append('zcoder-human-questions')
    target.write_text(json.dumps(data,indent=2));target.chmod(0o600)
    # Generated local MCP configuration, excluded from Git because paths are machine-specific.
    mcp=project/'.mcp.json';data=json.loads(mcp.read_text()) if mcp.exists() else {}
    data.setdefault('mcpServers',{})['zcoder-human-questions']={'command':sys.executable,'args':[str(runtime/'companion/question_mcp.py')]}
    mcp.write_text(json.dumps(data,indent=2));mcp.chmod(0o600)
    print('Claude project hooks and portable question MCP installed. Fresh provider sessions must load them.')


def install_codex(binary):
    runtime=INSTALL/'runtime' if (INSTALL/'runtime/companion/question_mcp.py').is_file() else ROOT
    subprocess.run([binary,'mcp','add','zcoder-human-questions','--',sys.executable,str(runtime/'companion/question_mcp.py')],check=True)
    # Extend only this newly owned section; leave unrelated TOML and comments intact.
    target=Path.home()/'.codex/config.toml';text=target.read_text();header='[mcp_servers.zcoder-human-questions]'
    if header not in text:raise RuntimeError('Codex did not persist the expected server section')
    start=text.index(header)+len(header);end=text.find('\n[',start)
    if end<0:end=len(text)
    if 'tool_timeout_sec' not in text[start:end] and 'tool_call_timeout_sec' not in text[start:end]:
        text=text[:start]+'\ntool_timeout_sec = 600'+text[start:]
        target.write_text(text)
    print('Codex portable question tool registered; restart/reload MCP in future chats. Built-in form callbacks are separate.')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--claude-project',type=Path);parser.add_argument('--codex-binary');args=parser.parse_args()
    if args.claude_project:install_claude(args.claude_project)
    if args.codex_binary:install_codex(args.codex_binary)
