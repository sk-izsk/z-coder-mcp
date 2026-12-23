"""Describe what an approval would allow. A label to help the user decide, never a decision."""
import re
from pathlib import Path

DANGER=[(r'\bsudo\b|\bdoas\b','Runs as administrator'),
    (r'\brm\s+(-\w*\s+)*-\w*[rf]|\brm\s+--(recursive|force)|\bfind\b.*\s-delete\b|\bshred\b|\btrash\b','Deletes files'),
    (r'\bgit\s+push\b.*(\s-f\b|--force|--mirror|--delete|\s\+\S)','Overwrites or deletes a remote branch'),
    (r'\bgit\s+(reset\s+--hard|clean\s+-\w*f|checkout\s+--\s|restore\s|branch\s+-D|stash\s+(drop|clear))','Discards uncommitted or local work'),
    (r'(curl|wget)\b[^|;]*\|\s*(sudo\s+)?(ba|z|da)?sh\b|\beval\b|base64\s+(-d|--decode)','Runs code from elsewhere'),
    (r'\b(mkfs|dd|diskutil|fdisk)\b|>\s*/dev/(disk|sd|r)','Writes to a disk directly'),
    (r'\bch(mod|own)\s+(-\w+\s+)*-R|\bchmod\s+(-\w+\s+)*777','Changes permissions widely'),
    (r'\b(drop|truncate)\s+(table|database|schema)\b|\bdelete\s+from\b(?!.*\bwhere\b)','Deletes database contents'),
    (r'\b(npm|yarn|pnpm|cargo|gem|twine|poetry)\s+publish\b|\b(kubectl|terraform|helm)\s+(delete|destroy|apply|uninstall)\b|\bgh\s+(pr\s+merge|release|repo\s+delete)\b','Changes something other people use'),
    (r'\blaunchctl\b|\bcrontab\b|\bdefaults\s+write\b|\bsecurity\s|\bkillall\b|\bkill\s+-9','Changes this Mac outside the project')]
SECRET=re.compile(r'(^|[/\s"\'])(\.env(\.\w+)?|\.netrc|\.npmrc|id_(rsa|ed25519|ecdsa)|credentials(\.json)?|\.ssh/|\.aws/|\.gnupg/|\S+\.(pem|p12|keystore|jks))',re.I)
READS=re.compile(r'^(ls|pwd|cat|head|tail|wc|grep|rg|which|file|stat|du|df|tree|echo|date|uname|git\s+(status|log|diff|show|blame|rev-parse|ls-files))\b')


def assess(tool,data,cwd):
    """(level, reason): 'high', 'medium' or 'low'."""
    command=data.get('command')
    if isinstance(command,str):
        text=' '.join(command.split())
        for pattern,reason in DANGER:
            if re.search(pattern,text,re.I):return 'high',reason
        if SECRET.search(text):return 'high','Touches a file that may hold secrets'
        # Anything that could chain or redirect is judged as more than a read.
        if READS.match(text) and not re.search(r'[;&|<>`$\n]',command.strip()):return 'low','Only reads'
        if re.search(r'\b(curl|wget|ssh|scp|rsync|git\s+(push|pull|clone|fetch)|(npm|pnpm|yarn|pip3?|brew|cargo|gem)\s+(i|install|add|ci))\b',text):return 'medium','Uses the network'
        return 'medium','Runs a command'
    path=data.get('file_path') or data.get('notebook_path') or data.get('path')
    if isinstance(path,str):
        if SECRET.search(path):return 'high','Touches a file that may hold secrets'
        base=Path(cwd or '/').resolve();target=Path(path) if Path(path).is_absolute() else base/path
        if not target.resolve().is_relative_to(base):return 'high','Outside the project folder'
        return ('low','Only reads') if tool in ('Read','Glob','Grep','LS') else ('medium','Changes a file in the project')
    if isinstance(data.get('url'),str):return 'medium','Uses the network'
    return 'medium','Uses a tool'


def describe(tool,data,cwd):
    level,reason=assess(tool,data,cwd)
    main=next((data[k] for k in ('command','file_path','notebook_path','url','path') if isinstance(data.get(k),str)),'')
    return {'tool':tool,'command':main,'note':data.get('description') if isinstance(data.get('description'),str) else '','folder':cwd or '','risk':level,'riskReason':reason}
