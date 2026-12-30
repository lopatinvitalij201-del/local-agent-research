"""Replay real model decisions and verify admission and service separately."""
import sys,json,statistics
import stage84 as exp
import analyze83
from sim82 import p95,table,export
OUT=analyze83.OUT.with_name("pilot84")

def audit(doc):
    rows={x["seq"]:x for x in doc["rows"]}
    reserved=doc["policy"]=="A6.4"
    def hard(i):return rows[i]["preferred"]=="35B"
    if reserved:
        live=set()
        seen=[]
        last=0
        for t,i,event,n in doc["admissions"]:
            r=rows[i]
            assert last<=t<=r["end"] and t>=r["arrival"]
            last=t
            if event=="release":
                assert r["start"]<=t
                live.remove(i)
            else:
                seen.append(i)
                assert t<=r["start"]
                limit=24 if hard(i) or r["urgent"] else 18
                if len(live)<limit:
                    assert event=="accept" and r["target"]!="reject"
                    live.add(i)
                else:
                    assert event=="reject" and r["target"]=="reject"
            assert n==len(live)<=24
        assert not live and seen==[i for i in sorted(rows) if rows[i]["target"] not in ("L0","field")]
    skips=streak=peak=due=breaches=0
    for d in doc["decisions"]:
        if d["target"]!=d["resident"]:continue
        i=d["chosen"]
        if rows[i]["status"]=="expired":continue
        candidates=[j for j in d["pending"] if hard(j)]
        if candidates and skips>=2:
            due+=1
            if i!=min(candidates,key=lambda j:(rows[j]["arrival"],j)):breaches+=1
        skips=0 if hard(i) else skips+1
        streak=streak+1 if candidates and not hard(i) else 0
        peak=max(peak,streak)
    if reserved or doc["policy"] in ("A6.5","A6.6","A6.7","A6.8","A6.9"):assert not breaches and peak<=2
    return dict(max_skip=peak,due=due,breaches=breaches,
                peak=max(len(d["pending"]) for d in doc["decisions"]))

def metrics(rows):
    def hits(xs):return sum(int(x["hit"]) for x in xs)
    hard=[x for x in rows if x["preferred"]=="35B"]
    cpu=[x for x in rows if x["cpu"]=="1"]
    urg=[x for x in rows if x["urgent"]=="1"]
    model_urg=[x for x in urg if x["cpu"]=="0"]
    def served(x):return x["reason"] not in ("OVERLOAD","EXPIRED")
    def reject(xs):return sum(x["reason"]=="OVERLOAD" for x in xs)
    def expired(xs):return sum(x["reason"]=="EXPIRED" for x in xs)
    waits=[float(x["wait"]) for x in hard if served(x)]
    moe=[x for x in hard if served(x) and x["target"]=="35B"]
    return dict(n=len(rows),hit=hits(rows),hard=len(hard),hard_hit=hits(hard),hard_started=len(waits),
        hard_reject=reject(hard),hard_expired=expired(hard),wait95=round(p95(waits),3) if waits else None,
        hard_moe=len(moe),moe_hit=hits(moe),urgent=len(urg),urgent_hit=hits(urg),
        urgent_model=len(model_urg),urgent_model_hit=hits(model_urg),cpu=len(cpu),cpu_hit=hits(cpu),
        reject=reject(rows),expired=expired(rows),late=sum(served(x) and float(x["latency"])>float(x["ttl"]) for x in rows))

def paired(events):
    indexed={(r["profile"],r["seq"],r["mode"]):r for r in events}
    groups={}
    for a in events:
        if a["mode"]!="A6.3":continue
        b=indexed[a["profile"],a["seq"],"A6.4"]
        for key in ("arrival","ttl","urgent","task","preferred"):assert a[key]==b[key]
        def started(r):return r["reason"] not in ("OVERLOAD","EXPIRED")
        for name,match in (("all",True),("rejected",b["reason"]=="OVERLOAD"),
                           ("both_started",started(a) and started(b)),
                           ("hard",a["preferred"]=="35B"),
                           ("hard_started",a["preferred"]=="35B" and started(a) and started(b)),
                           ("urgent",a["urgent"]=="1")):
            if match:groups.setdefault(name,[]).append((a,b))
    for name,pairs in groups.items():
        def counts(i,j):return sum(int(a["hit"])==i and int(b["hit"])==j for a,b in pairs)
        def wait(k):return p95([float(pair[k]["wait"]) for pair in pairs])
        yield dict(group=name,n=len(pairs),both=counts(1,1),only63=counts(1,0),
            only64=counts(0,1),neither=counts(0,0),
            p95_63=round(wait(0),3) if name.endswith("_started") else None,
            p95_64=round(wait(1),3) if name.endswith("_started") else None)

def main(folder,cases=exp.cases,out=OUT,*,predictive=False,long_stream=False,diagnostic=False,residency=False,workload=None):
    if workload:
        schedule,generate=workload.schedule,workload.generate
    elif residency:
        from stage88 import schedule,generate
    elif diagnostic:
        from stage87 import schedule
    elif long_stream:
        from stage86 import schedule
    else:schedule=exp.schedule
    analyze83.main(folder,cases,schedule,out,paired=True,projected=predictive,calibrated=long_stream,diagnostic=diagnostic,residency=residency)
    events=table(out/"events.csv")
    servers=table(out/"servers.csv")
    results=[]
    recovery=[]
    admissions=[]
    for p,m,_ in cases():
        doc=json.loads((folder/f"{p}_{m}.json").read_text("utf8"))
        subset=[x for x in events if x["profile"]==p and x["mode"]==m]
        ss=[x for x in servers if x["profile"]==p and x["mode"]==m]
        for t,i,action,depth in (doc.get("admissions",[]) if m=="A6.4" else []):
            admissions.append(dict(profile=p,mode=m,at=t,seq=i,action=action,depth=depth))
        results.append(dict(profile=p,mode=m,**metrics(subset),**audit(doc),switches=len(ss)-1,
            temp=max(float(x["peak"]) for x in ss),min_ram=min(float(x["min_free"]) for x in ss),
            thermal=sum(int(x["thermal"]) for x in ss),duration=round(doc["duration"],3),commit=doc["commit"]))
        windows=generate(p)[1] if residency else [dict(begin=t-20,end=t) for t in range(120,1800 if long_stream else 600,200)]
        for window in windows:
            stop=window["end"]
            pre=[x for x in subset if float(x["arrival"])<stop and x["cpu"]=="0"]
            burst=[x for x in subset if window["begin"]<=float(x["arrival"])<stop]
            recovery.append(dict(profile=p,mode=m,stop=stop,
                recovery=round(max(0,max(float(x["end"]) for x in pre)-stop),3),
                open=sum(float(x["end"])>stop for x in pre),**metrics(burst)))
    if admissions:export("admissions.csv",admissions,out)
    export("runs.csv",results,out)
    export("recovery.csv",recovery,out)
    totals=[]
    for mode in sorted({x["mode"] for x in events}):
        a=[x for x in recovery if x["mode"]==mode]
        totals.append(dict(mode=mode,**metrics([x for x in events if x["mode"]==mode]),
            median_recovery=round(statistics.median(x["recovery"] for x in a),3)))
    export("totals.csv",totals,out)
    if not predictive and len(results)==4:export("paired.csv",list(paired(events)),out)
    for row in totals:print(row)
if __name__=="__main__":main(exp.x.ROOT/"08_results"/sys.argv[1])
