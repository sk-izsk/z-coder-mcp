"""Read-only view of a project's uncommitted work, and of images in it."""
from pathlib import Path
import subprocess

from companion.risk import SECRET

EMPTY_TREE='4b825dc642cb6eb9a060e54bf8d69288fbee4904'
MAX_FILE,MAX_TOTAL,MAX_FILES,MAX_IMAGE=60_000,400_000,200,10*1024*1024


def git(folder,*arguments):
    # No fsmonitor, external diff, text conversion or optional locks: looking must not run or change anything.
    result=subprocess.run(['/usr/bin/git','--no-optional-locks','-C',str(folder),'-c','core.fsmonitor=false','-c','core.quotePath=false',*arguments],capture_output=True,timeout=15)
    return result.stdout.decode(errors='replace') if result.returncode==0 else None


def report(folder):
    folder=Path(folder);top=git(folder,'rev-parse','--show-toplevel') if folder.is_dir() else None
    if top is None:return {'available':False,'reason':'This project folder is not a Git repository.','files':[]}
    top=Path(top.strip());base='HEAD' if git(top,'rev-parse','--verify','-q','HEAD') else EMPTY_TREE
    options=('diff','--no-ext-diff','--no-textconv','--no-color','--no-renames',base)
    counts=[line.split('\t',2) for line in (git(top,*options,'--numstat','-z') or '').split('\0') if line]
    status=(git(top,*options,'--name-status','-z') or '').split('\0');kinds=dict(zip(status[1::2],status[0::2]))
    untracked=[p for p in (git(top,'ls-files','--others','--exclude-standard','-z') or '').split('\0') if p]
    files=[];used=0
    for added,removed,path in counts[:MAX_FILES]:
        text='' if added=='-' else git(top,*options,'--',path) or ''
        files.append({'path':path,'status':{'A':'added','D':'deleted'}.get(kinds.get(path),'changed'),'added':int(added) if added!='-' else 0,'removed':int(removed) if removed!='-' else 0,
            'binary':added=='-','diff':text[text.find('@@'):] if '@@' in text else ''})
    for path in untracked[:max(0,MAX_FILES-len(files))]:
        target=top/path;data=b''
        if target.is_file() and not target.is_symlink():
            with target.open('rb') as handle:data=handle.read(MAX_FILE+1)
        binary=b'\0' in data;lines=[] if binary else data.decode(errors='replace').splitlines()
        files.append({'path':path,'status':'new','added':len(lines),'removed':0,'binary':binary,'diff':'\n'.join('+'+line for line in lines)})
    for file in files:
        if SECRET.search('/'+file['path']):file.update(diff='',note='Hidden because it may hold secrets.')
        elif file['binary']:file['note']='Binary file.'
        elif len(file['diff'])>MAX_FILE or used+len(file['diff'])>MAX_TOTAL:file.update(diff='',note='Too large to show here.')
        used+=len(file['diff'])
    return {'available':True,'branch':(git(top,'branch','--show-current') or '').strip(),'files':sorted(files,key=lambda f:f['path']),'truncated':len(counts)+len(untracked)>MAX_FILES}


def image(path,folders):
    """(bytes, type) of an image inside one of these folders, or None."""
    try:
        target=Path(path).resolve(strict=True)
        if not any(target.is_relative_to(Path(f).resolve()) for f in folders if f) or not target.is_file() or target.stat().st_size>MAX_IMAGE:return None
        data=target.read_bytes()
    except (OSError,ValueError):return None
    kind='image/png' if data.startswith(b'\x89PNG\r\n') else 'image/jpeg' if data.startswith(b'\xff\xd8\xff') else 'image/gif' if data.startswith((b'GIF87a',b'GIF89a')) else 'image/webp' if data[:4]==b'RIFF' and data[8:12]==b'WEBP' else None
    return (data,kind) if kind else None
