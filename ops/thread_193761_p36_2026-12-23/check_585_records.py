"""Independent structural check of the public sample: our own code, not the author's validator. Reads only.

The records are not included here; their licence does not allow it. Save the dataset viewer's rows for
changhunshin/cs-nrrm-observation-sample next to this file as r0.json, r100.json ... r500.json, 100 rows each.
"""
import collections, datetime as dt, json, os, re, sys
H=os.path.dirname(os.path.abspath(__file__))
def load():
    R=[]
    for o in range(0,600,100): R+=[x["row"] for x in json.load(open(os.path.join(H,"r%d.json"%o),encoding="utf-8"))["rows"]]
    return R
def span(d):
    if re.fullmatch(r"\d{4}",d): return dt.date(int(d),1,1),dt.date(int(d),12,31)
    if re.fullmatch(r"\d{4}-\d{2}",d):
        y,m=map(int,d.split("-")); a=dt.date(y,m,1); return a,(dt.date(y+m//12,m%12+1,1)-dt.timedelta(1))
    x=dt.date.fromisoformat(d); return x,x
def check(R):
    bad=collections.OrderedDict((k,[]) for k in ("dup id","sequence not 1..n","link broken","bad date","bad time","order conflict (dates)","order conflict (same day, times)","blank field"))
    R=sorted(R,key=lambda r:r["sequence_order"]); ids=[r["observation_id"] for r in R]
    bad["dup id"]=[i for i,c in collections.Counter(ids).items() if c>1]
    if [r["sequence_order"] for r in R]!=list(range(1,len(R)+1)): bad["sequence not 1..n"].append(1)
    latest=None
    for i,r in enumerate(R):
        n=r["observation_id"]
        if r["previous_observation_id"]!=(ids[i-1] if i else "none") or r["next_observation_id"]!=(ids[i+1] if i+1<len(R) else "none"): bad["link broken"].append(n)
        for k,v in r.items():
            if v is None or str(v).strip()=="" : bad["blank field"].append((n,k))
        t=r["observation_time"]
        if t!="unknown" and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?",t or ""): bad["bad time"].append((n,t))
        try: a,b=span(r["observation_date"])
        except Exception: bad["bad date"].append((n,r["observation_date"])); continue
        if latest and b<latest: bad["order conflict (dates)"].append(n)
        latest=max(latest or a,a)
        if i and a==b and R[i-1]["observation_date"]==r["observation_date"] and "unknown" not in (t,R[i-1]["observation_time"]) and (t or "")<(R[i-1]["observation_time"] or ""): bad["order conflict (same day, times)"].append(n)
    return bad
if __name__=="__main__":
    R=load(); y=[r for r in R if re.fullmatch(r"\d{4}",r["observation_date"])]
    print(len(R),"records;",len(y),"year-only;",len(R)-len(y),"other")
    for k,v in check(R).items(): print("  %-34s %d %s"%(k,len(v),v[:4]))
    C=lambda:[dict(r) for r in R]
    def plant(n,f,key):
        X=C(); f(X); print("  planted %-26s caught=%s"%(n,bool(check(X)[key])))
    plant("duplicate id",lambda X:X[9].update(observation_id=X[8]["observation_id"]),"dup id")
    plant("broken link",lambda X:X[9].update(next_observation_id="x"),"link broken")
    plant("impossible date",lambda X:X[99].update(observation_date="2016-02-30"),"bad date")
    plant("year moved back",lambda X:X[20].update(observation_date="2012"),"order conflict (dates)")
    plant("sequence gap",lambda X:X[9].update(sequence_order=700),"sequence not 1..n")
    plant("bad time",lambda X:X[99].update(observation_time="25:00"),"bad time")
    same=collections.Counter(r["observation_date"] for r in R if r not in y)
    unk=[r["observation_id"] for r in R if r not in y and r["observation_time"]=="unknown"]
    print("  day-level with no time:",unk,"| days holding several records:",sum(1 for v in same.values() if v>1),"max on one day",max(same.values()))
    pairs=[(a,b) for a,b in zip(R,R[1:]) if a["observation_date"]==b["observation_date"] and a["observation_time"]==b["observation_time"]]
    print("  neighbours whose order rests on sequence alone:",len(pairs),"of",len(R)-1,"| of these year-only",sum(1 for a,_ in pairs if a in y),"same day+time",sum(1 for a,_ in pairs if a not in y))
    print("  year change with only years:",[(a["observation_date"],b["observation_date"]) for a,b in zip(y,y[1:]) if a["observation_date"]!=b["observation_date"]])
