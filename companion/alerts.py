"""Which events may interrupt a device. Everything still reaches the inbox."""
from datetime import datetime
import json
import re
from zoneinfo import ZoneInfo

DEFAULTS={'questions':True,'approvals':True,'failures':True,'finished':True,'messages':False,'quota':True,'summary':False,
          'quiet':False,'quietFrom':'22:00','quietTo':'08:00','timezone':''}
SWITCH={'question':'questions','approval':'approvals','failed':'failures','finished':'finished','message':'messages','summary':'summary'}
CLOCK=re.compile(r'([01]\d|2[0-3]):[0-5]\d')


def changed(current,changes):
    """Current settings with the user's changes, or ValueError."""
    if not isinstance(changes,dict) or not changes or set(changes)-set(DEFAULTS):raise ValueError('Unknown alert setting.')
    for name,value in changes.items():
        if isinstance(DEFAULTS[name],bool):valid=isinstance(value,bool)
        elif name=='timezone':
            try:ZoneInfo(value);valid=True
            except Exception:valid=False
        else:valid=isinstance(value,str) and bool(CLOCK.fullmatch(value))
        if not valid:raise ValueError('Invalid value for '+name+'.')
    return {**current,**changes}


def quiet(settings,now=None):
    if not settings['quiet']:return False
    zone=ZoneInfo(settings['timezone']) if settings['timezone'] else None
    clock=(datetime.fromtimestamp(now,zone) if now else datetime.now(zone)).strftime('%H:%M')
    start,end=settings['quietFrom'],settings['quietTo']
    return start<=clock<end if start<end else start!=end and (clock>=start or clock<end)


def wanted(settings,event,muted=(),now=None):
    return settings[SWITCH.get(event['kind'],'quota')] and event.get('sessionKey') not in muted and not quiet(settings,now)
