"""Local version of notebook 09. Strict catalogue, opt-in upper bounds or explicit edits."""
from datetime import datetime, timedelta
from itertools import combinations
from pathlib import Path
import hashlib
import pandas as pd

DATA=Path(__file__).with_name("12_runtime_catalogue_v2.parquet")
if hashlib.sha256(DATA.read_bytes()).hexdigest()!="71fb9dc67a3ead2a173c0cdf4987974953172ffae20c8538088a3a6727dd3dac":
    raise ValueError("Missing or changed Notebook 09 runtime data. Extract the ZIP again.")
pilot=pd.read_parquet(DATA)
CAT={int(r.movieId):(r.runtime_mode,int(r.reserve_min)) for r in pilot.itertuples()
     if r.runtime_mode in ("strict","estimated")}

def integer(v,lo=0,hi=1440):
    if type(v)!=int or not lo<=v<=hi:raise ValueError(f"Use a whole number between {lo} and {hi}.")
    return v

def plan(p,titles):
    rows=p.get("queue")
    windows=p.get("windows")
    estimates=p.get("estimates",False)
    if not isinstance(rows,list) or not 1<=len(rows)<=30:raise ValueError("Choose 1–30 watchlist films.")
    if not isinstance(windows,list) or len(windows) not in (1,2) or type(estimates)!=bool:raise ValueError("Choose one or two sessions.")
    gap=integer(p.get("gap",10),0,180); margin=integer(p.get("buffer",5),0,180)
    missing=[]; timed={}; used=set()
    for row in rows:
        if type(row)!=dict:raise ValueError("Invalid selection.")
        m=row.get("movieId")
        if type(m)!=int or m not in titles or m in used:raise ValueError("Unknown or duplicate film.")
        used.add(m)
        priority=integer(row.get("priority",3),1,5)
        mode,minutes=CAT.get(m,("unknown",None))
        if row.get("manual") is not None:
            minutes=integer(row["manual"],1,1440)
            mode="entered"
        if mode=="unknown" or (mode=="estimated" and not estimates):
            missing.append(m)
        else:timed[m]=(minutes,priority,mode)
    options=[]; last=None
    for w in windows:
        if type(w)!=dict:raise ValueError("Invalid time window.")
        count=integer(w.get('count'),1,2)
        budget=integer(w.get('minutes'),1,1440)
        try:
            start=datetime.strptime(str(w.get('start')),"%Y-%m-%dT%H:%M")
            if not 1900<=start.year<=2100:raise ValueError()
        except ValueError:raise ValueError("Set each start date and time.") from None
        if last is not None and last>start:raise ValueError("Session 2 must start after the first window ends.")
        last=start+timedelta(minutes=budget)
        group=[]
        for ids in combinations(sorted(timed),count):
            total=sum(timed[i][0] for i in ids)+(count-1)*gap+margin
            if total<=budget:
                group.append((-sum(timed[i][1] for i in ids),sum(timed[i][2]=='estimated' for i in ids),total,ids))
        options.append((start,budget,sorted(group)))
    if any(not o[2] for o in options):
        return dict(steps=[],skipped=missing,reason="Session %d has no fit. Check runtimes, reduce the film count or add minutes."%next(i for i,o in enumerate(options,1) if not o[2]))
    if len(options)==1:
        best=[options[0][2][0]]
    else:
        pairs=((a[0]+b[0],a[1]+b[1],a[2]+b[2],a[3],b[3],a,b)
               for a in options[0][2] for b in options[1][2] if set(a[3]).isdisjoint(b[3]))
        result=min(pairs,default=None)
        if not result:return dict(steps=[],skipped=missing,reason="Each window works separately, but not without repeating a film.")
        best=result[-2:]
    steps=[]
    for k,((start,budget,_),(_,_,total,ids)) in enumerate(zip(options,best),1):
        t=start
        def event(label,mins,m=None,mode=None):
            nonlocal t
            end=t+timedelta(minutes=int(mins))
            if mins:steps.append(dict(session=k,begin=t.isoformat(timespec='minutes'),end=end.isoformat(timespec='minutes'),
                                      movieId=m,label=label,minutes=mins,policy=mode))
            t=end
        for j,m in enumerate(sorted(ids,key=lambda i:(-timed[i][1],i))):
            if j:event('Break',gap)
            event(titles[m]['title'],timed[m][0],m,timed[m][2])
        event("Buffer",margin)
        event("Free time",budget-total)
    return dict(steps=steps,skipped=missing,reason="",points=-sum(o[0] for o in best))

