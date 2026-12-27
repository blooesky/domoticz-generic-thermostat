import math

from datetime import datetime
from statistics import mean

def number(value, low, high):
    x = float(str(value).strip().replace(',', '.'))
    if not math.isfinite(x) or not low <= x <= high:
        raise ValueError(str(value))
    return x

def settings(p):
    ids = list(dict.fromkeys(int(i) for i in p['Address'].split(',')))
    relay = int(p['Port'])
    target = int(p['Username'] or 0)
    if min(ids + [relay]) < 1 or target < 0 or relay in ids or target in ids+[relay]:
        raise ValueError('IDX')
    return dict(ids=ids, relay=relay, target=target,
                cold=number(p['Mode1'],0,20), hot=number(p['Mode2'],0,20),
                minimum=[number(p['Mode4'],0,1440)*60,number(p['Mode3'],0,1440)*60],
                timeout=number(p['Mode5'],0,525600)*60)

def available(d):
    return str(d.get('HaveTimeout',False)).lower() in ('0','false','no') and not d.get('_error')

def average(rows,c,now):
    values=[]
    for i in c['ids']:
        d=rows.get(str(i),{})
        try:
            if not available(d):
                continue
            if c['timeout']:
                stamp=datetime.strptime(d['LastUpdate'],'%Y-%m-%d %H:%M:%S').timestamp()
                if not -60 <= now-stamp <= c['timeout']:
                    continue
            values.append(number(d['Temp'],-60,80))
        except (ValueError,TypeError,KeyError,OverflowError):
            continue
    return (round(mean(values),6) if values else None,len(values))

def decide(c,enabled,on,temp,target,elapsed):
    if not enabled:
        return False,'disabled'
    if temp is None:
        return False,'sensor'
    if target is None:
        return False,'target'
    if on is None:
        return False,'relay'
    delta=round(temp-target,6)
    want=on
    if delta==0 and c['cold']==c['hot']==0:
        want=False
    elif on and delta>=c['hot']:
        want=False
    elif not on and delta<=-c['cold']:
        want=True
    if want!=on and elapsed<c['minimum'][int(on)]:
        return on,'minon' if on else 'minoff'
    return want,'heat' if want else 'idle'
