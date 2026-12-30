"""Matched analysis of two orders with exact phase markers and delayed outcomes."""
import json,sys,re
from statistics import mean,median
import stage87 as exp
import analyze84,analyze85,analyze86
from router87 import anomaly,phases,WORK
from sim82 import table,export,p95
OUT=analyze84.OUT.with_name("pilot87")

def startup_gap(folder):
    stamps=[]
    with (folder/"server.log").open(encoding="utf8",errors="replace") as stream:
        for line in stream:
            m=re.match(r"(\d+)\.(\d+)\.(\d+)\.(\d+)",line)
            if m:
                t=sum(int(i)*k for i,k in zip(m.groups(),(60,1,.001,.000001)))
                stamps.append((t,line[m.end():].strip()[:50]))
            if "listening on" in line:break
    if len(stamps)<2:return dict(gap=None,before="",after="")
    a,b=max(zip(stamps,stamps[1:]),key=lambda z:z[1][0]-z[0][0])
    return dict(gap=b[0]-a[0],before=a[1],after=b[1])

def timings(doc):
    last=None
    prev={"8B":[],"35B":[]}
    for i,s in enumerate(doc["servers"]):
        assert s["ready"]<=s["stop"]<=s["exited"]<=s["released"]
        d=phases(s,last)
        m=s["model"]
        flag=anomaly(prev[m],d["total"])
        if doc["policy"] in ("A6.7","A6.8","A6.9"):
            assert s["diagnostic"]==d and flag==s["alert"]
        yield dict(profile=doc["profile"],mode=doc["policy"],index=i,model=m,
            at=s["begin"],ready=s["ready"],flag=int(flag),**d,
            folder=s["folder"],**startup_gap(exp.x.ROOT/"08_results"/s["folder"]))
        prev[m].append(d["total"])
        last=s

def scores(fs):
    for f in fs:
        t=f["arrival"]
        if t>1790:continue
        work=sum(WORK[x["category"]] for x in fs if t<x["arrival"]<=t+10)
        past=sum(WORK[x["category"]] for x in fs if t-10<x["arrival"]<=t)
        assert abs(past-f["previous_work"])<1e-6
        yield dict(profile=f["profile"],seq=f["seq"],at=t,work=work,prior=past,
            baseline=int(past>10+1e-8),forecast=f["overload"],actual=int(work>10+1e-8))

def performance(rows,key):
    tp=sum(x[key]>=.5 and x["actual"]==1 for x in rows)
    pred=sum(x[key]>=.5 for x in rows)
    actual=sum(x["actual"] for x in rows)
    return dict(method=key,n=len(rows),tp=tp,fp=pred-tp,fn=actual-tp,
        brier=mean((x[key]-x["actual"])**2 for x in rows),
        precision=tp/pred if pred else None,recall=tp/actual if actual else None)

def common(events):
    rows={}
    for r in events:
        rows.setdefault(int(r["seq"]),{})[r["profile"],r["mode"]]=r
    assert len(rows)==1421
    for g in rows.values():
        assert len(g)==8
        for k in ("task","ttl","arrival","preferred","urgent"):
            assert len({r[k] for r in g.values()})==1
    shared=[g for g in rows.values() if all(r["preferred"]=="35B" and analyze86.started(r) for r in g.values())]
    for p,m,_ in exp.cases():
        matched=[g[p,m] for g in shared]
        rejected=[g for g in rows.values() if g[p,m]["reason"]=="OVERLOAD"]
        yield dict(profile=p,mode=m,n=len(matched),hit=sum(int(r["hit"]) for r in matched),
            wait95=p95([float(r["wait"]) for r in matched]),reject=len(rejected),
            served_elsewhere=sum(any(int(g[p,other]["hit"]) for other in exp.MODES) for g in rejected))

def main(folder,cases=exp.cases,out=OUT):
    analyze84.main(folder,cases,out,predictive=True,long_stream=True,diagnostic=True)
    events=table(out/"events.csv")
    loads=[]
    preds=[]
    forecasts=[]
    summary=[]
    for p,m,_ in cases():
        doc=json.loads((folder/f"{p}_{m}.json").read_text("utf8"))
        loads.extend(timings(doc))
        if m=="A6.3":continue
        fs=analyze86.inspect_gate(doc)
        summary.extend(dict(profile=p,mode=m,**r) for r in analyze85.errors(fs))
        export(f"eta{m[-1]}_{p}.csv",fs,out)
        if m=="A6.7":
            preds.extend(scores(fs))
            forecasts.extend(dict(profile=p,**r) for r in analyze86.calibration(fs))
    export("phases.csv",loads,out)
    if summary:export("errors.csv",summary,out)
    if preds:
        export("calibration.csv",forecasts,out)

        metrics=[]
        warnings=[]
        for profile in sorted({x["profile"] for x in preds}):
            xs=[x for x in preds if x["profile"]==profile]
            # Additional causal benchmark: smoothed historical event frequency.
            for i,r in enumerate(xs):
                past=[x["actual"] for x in xs[:i] if x["at"]+10<r["at"]]
                r["frequency"]=(1+sum(past))/(2+len(past))
            for key in ("forecast","baseline","frequency"):
                metrics.append(dict(profile=profile,**performance(xs,key)))
                for onset in range(100,1800,200):
                    pre=[x for x in xs if onset-10<=x["at"]<onset]
                    post=[x for x in xs if onset<=x["at"]<onset+20]
                    alerts=[x["at"]-onset for x in pre+post if x[key]>=.5]
                    warnings.append(dict(profile=profile,method=key,onset=onset,
                        pre_count=len(pre),advance=int(any(t<0 for t in alerts)),
                        first_offset=min(alerts) if alerts else None))
        export("overload.csv",preds,out)
        export("warnings.csv",warnings,out)
        export("prediction.csv",metrics,out)
    if len(list(cases()))==8:
        export("matched.csv",list(common(events)),out)
        stalls=[r for r in loads if r["flag"]]
        if stalls:
            def affected(x):
                return any(s["at"]<=float(x["arrival"])<s["ready"] for s in stalls)
            export("sensitivity.csv",[dict(mode=m,**analyze84.metrics(
                [x for x in events if x["mode"]==m and not affected(x)])) for m in exp.MODES],out)

if __name__=="__main__":main(exp.x.ROOT/"08_results"/sys.argv[1])
