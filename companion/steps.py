"""What an assistant did between its messages: commands, edits, reads and test results."""
from pathlib import Path
import re

SKIP={'AskUserQuestion','TodoWrite','TaskCreate','TaskUpdate','TaskList','TaskGet','ToolSearch','ExitPlanMode','EnterPlanMode'}
COUNTS=re.compile(r'(\d+)\s+(passed|passing|failed|failing|failures?|errors?)\b',re.I)


def tests(output):
    """(passed, failed) from the summary common test tools print last, or None."""
    for line in reversed(output[-20000:].splitlines()):
        found=COUNTS.findall(line)
        if found and re.search(r'passed|passing|failed|failing|test result',line,re.I):
            count=lambda words:max((int(n) for n,word in found if word.lower().startswith(words)),default=0)
            return count(('pass',)),count(('fail','error'))
        ran=re.search(r'^Ran (\d+) tests? in',line)
        if ran:
            bad=sum(int(n) for n in re.findall(r'(?:failures|errors)=(\d+)',output[-2000:]))
            return int(ran[1])-bad,bad
    return None


def _step(identifier,kind,title,detail='',status='running',output=None,at=None):
    step={'id':str(identifier),'kind':kind,'title':' '.join(str(title).split())[:200],'detail':str(detail)[:2000],'status':status,'timestamp':at if isinstance(at,str) else None}
    return {**step,**_outcome(output,status=='failed')} if output is not None else step


def _outcome(output,failed):
    found=tests(output)
    return {**({'passed':found[0],'failed':found[1]} if found else {}),**({'result':output.strip()[-400:]} if failed and output.strip() else {})}


def _claude_use(part,at):
    name,data=part.get('name') or '',part.get('input') if isinstance(part.get('input'),dict) else {}
    if name in SKIP or not part.get('id'):return None
    path=next((data[k] for k in ('file_path','notebook_path','path') if isinstance(data.get(k),str)),'')
    if name=='Bash':return _step(part['id'],'command',data.get('description') or data.get('command',''),data.get('command',''),at=at)
    if name in ('Edit','Write','MultiEdit','NotebookEdit'):return _step(part['id'],'edit',Path(path).name,path,at=at)
    if name=='Read':return _step(part['id'],'read',Path(path).name,path,at=at)
    if name in ('Grep','Glob','LS'):return _step(part['id'],'search',data.get('pattern') or path,path,at=at)
    if name in ('WebFetch','WebSearch'):return _step(part['id'],'web',data.get('query') or data.get('url',''),data.get('url',''),at=at)
    return _step(part['id'],'tool',data.get('description') or name.split('__')[-1].replace('_',' '),at=at)


def _codex(item,at):
    kind,identifier=item.get('type'),item.get('id')
    failed=item.get('status') in ('failed','declined')
    if not identifier:return None
    if kind=='CommandExecution':
        command=item.get('command');command=command[-1] if isinstance(command,list) and command else command or ''
        parsed=next((p.get('type') for p in item.get('parsed_cmd') or [] if isinstance(p,dict)),'')
        failed=failed or item.get('exit_code') not in (0,None)
        return _step(identifier,{'read':'read','search':'search','list_files':'search'}.get(parsed,'command'),command,command,'failed' if failed else 'done',str(item.get('aggregated_output') or ''),at)
    if kind=='FileChange':
        paths=list(item.get('changes') or {})
        return _step(identifier,'edit',', '.join(Path(p).name for p in paths),'\n'.join(paths),'failed' if failed else 'done',str(item.get('stderr') or ''),at)
    if kind=='Extension' and str(item.get('kind','')).startswith('web'):return _step(identifier,'web',item.get('query') or 'Web search',status='done',at=at)
    if kind=='McpToolCall':
        data=item.get('arguments') if isinstance(item.get('arguments'),dict) else {}
        return _step(identifier,'tool',data.get('title') or str(item.get('tool','')).replace('_',' '),status='failed' if failed else 'done',at=at)
    return None


def extract(provider,row,sid):
    """New steps, and results for steps seen earlier, from one transcript record."""
    at=row.get('timestamp')
    if provider=='codex':
        payload=row.get('payload') if isinstance(row.get('payload'),dict) else {}
        if payload.get('type')=='task_complete' and isinstance(payload.get('error'),dict) and payload.get('turn_id'):
            return [_step(payload['turn_id'],'error',payload['error'].get('message') or 'Unknown error',status='failed',at=at)],[]
        item=payload.get('item') if payload.get('type')=='item_completed' else None
        step=_codex(item,at) if isinstance(item,dict) else None
        return ([step] if step else []),[]
    message=row.get('message') if isinstance(row.get('message'),dict) else {}
    parts=message.get('content')
    if row.get('sessionId')!=sid or not isinstance(parts,list):return [],[]
    new=[];results=[]
    for part in parts:
        if not isinstance(part,dict):continue
        if part.get('type')=='tool_use':
            step=_claude_use(part,at)
            if step:new.append(step)
        elif part.get('type')=='tool_result' and part.get('tool_use_id'):
            content=part.get('content')
            text=content if isinstance(content,str) else '\n'.join(p['text'] for p in content if isinstance(p,dict) and isinstance(p.get('text'),str)) if isinstance(content,list) else ''
            failed=part.get('is_error') is True
            results.append({'id':part['tool_use_id'],'status':'failed' if failed else 'done',**_outcome(text,failed)})
    return new,results
