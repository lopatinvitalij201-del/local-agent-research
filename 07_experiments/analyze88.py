"""Audit order-balanced nonperiodic traces and reconstruct setup I/O."""
import json,sys
from statistics import mean,median
import stage88 as exp
import analyze84,analyze86,analyze87
from sim82 import export,table,p95
OUT=analyze84.OUT.with_name("pilot88")
MB=2**20

def intervals(trace):
    for a,b in zip(trace,trace[1:]):
        if a["phase"]!=b["phase"]:continue
        dt=b["t"]-a["t"]
        def rate(k):return (b[k]-a[k])/dt
        yield dict(phase=b["phase"],t=b["t"],dt=dt,read=rate("read")/MB,cpu=rate("cpu"),
            reads=rate("reads"),faults=rate("faults"),disk=rate("disk_read")/MB,write=rate("disk_write")/MB,
            queue=b.get("disk_queue"),read_ms=1000*(b.get("read_s") or 0),
            pages_in=b.get("pages_in"),pages_out=b.get("pages_out"),available=b["available"]/MB,
            swap=b["swap"]/MB,system_cpu=b["system_cpu"],rss=b["rss"]/MB)

def summarize(trace,phase):
    xs=[x for x in intervals(trace) if x["phase"]==phase]
    if not xs:return {}
    sec=sum(x["dt"] for x in xs)
    def avg(k):return sum((x[k] or 0)*x["dt"] for x in xs)/sec
    return dict(samples=len(xs),observed=sec,read_mib=avg("read")*sec,read_rate=avg("read"),
        physical_mib=avg("disk")*sec,physical_rate=avg("disk"),cpu_cores=avg("cpu"),
        faults_s=avg("faults"),pages_in=avg("pages_in"),pages_out=avg("pages_out"),
        disk_queue=avg("queue"),read_ms=avg("read_ms"),min_ram=min(x["available"] for x in xs),
        swap_delta=xs[-1]["swap"]-xs[0]["swap"],slow_s=sum(x["dt"] for x in xs if x["read"]<200),
        cpu_system=avg("system_cpu"))

def common(events,p,exp=exp):
    rows={}
    for x in events:
        if x["profile"]==p:rows.setdefault(int(x["seq"]),{})[x["mode"]]=x
    assert len(rows)==len(exp.schedule(p))
    for group in rows.values():
        assert set(group)==set(exp.MODES)
        for k in ("task","ttl","arrival","preferred","urgent"):
            assert len({x[k] for x in group.values()})==1
    hard=[g for g in rows.values() if all(x["preferred"]=="35B" and analyze86.started(x) for x in g.values())]
    for m in exp.MODES:
        matched=[g[m] for g in hard]
        rejects=[g for g in rows.values() if g[m]["reason"]=="OVERLOAD"]
        yield dict(profile=p,mode=m,n=len(hard),hit=sum(int(x["hit"]) for x in matched),
            wait95=p95([float(x["wait"]) for x in matched]),reject=len(rejects),
            other_hit=sum(any(int(x["hit"]) for x in g.values()) for g in rejects))

def main(folder,cases=exp.cases,out=OUT,exp=exp):
    analyze84.main(folder,cases,out,predictive=True,long_stream=True,diagnostic=True,residency=True,workload=exp)
    events=table(out/"events.csv")
    runs=table(out/"runs.csv")
    phases=[]
    summaries=[]
    samples=[]
    forecasts=[]
    preds=[]
    windows=[]
    paired=[]
    for p,m,_ in cases():
        doc=json.loads((folder/f"{p}_{m}.json").read_text("utf8"))
        row=next(x for x in runs if x["profile"]==p and x["mode"]==m)
        loads=list(analyze87.timings(doc))
        phases.extend(loads)
        for item in loads:
            trace=json.loads((folder.parent/item["folder"]/"startup88.json").read_text("utf8"))
            labels={k:item[k] for k in ("profile","mode","folder","model","flag")}
            for stage in ("hash","server"):
                data=summarize(trace,stage)
                if data:summaries.append(dict(**labels,phase=stage,**data))
            samples.extend(dict(**labels,**r) for r in intervals(trace))
        start=sum(r["total"] for r in loads)
        subset=[r for r in events if r["mode"]==m and r["profile"]==p]
        kept=[x for x in subset if x["rule"].startswith("keep-")]
        row.update(setup=start,switch_s=start-loads[0]["total"],per_arrival=start/len(subset),
            setup_share=start/doc["duration"],loads35=sum(x["model"]=="35B" for x in loads),
            flagged=sum(x["flag"] for x in loads),kept=len(kept),kept_hit=sum(int(x["hit"]) for x in kept),
            residence35=sum(s["stop"]-s["ready"] for s in doc["servers"] if s["model"]=="35B"))
        if m=="A6.8":
            starts=[r["at"] for r in loads if r["model"]=="35B"]
            assert all(b-a>=600 for a,b in zip(starts,starts[2:]))
            for r in kept if any(x["profile"]==p and x["mode"]=="A6.7" for x in events) else []:
                old=next(x for x in events if x["profile"]==p and x["mode"]=="A6.7" and x["seq"]==r["seq"])
                paired.append(dict(profile=p,seq=r["seq"],rule=r["rule"],hit87=old["hit"],hit88=r["hit"],
                    latency87=old["latency"],latency88=r["latency"],reason87=old["reason"],reason88=r["reason"]))
        bursts=exp.generate(p)[1]
        if m=="A6.3":windows.extend(dict(profile=p,**x) for x in bursts)
        else:
            fs=analyze86.inspect_gate(doc)
            for x in fs:x["burst"]=int(any(w["begin"]<=x["arrival"]<w["end"] for w in bursts))
            forecasts.extend(dict(profile=p,mode=m,**r) for r in analyze87.analyze85.errors(fs))
            if m=="A6.8":
                ss=list(analyze87.scores(fs))
                for key in ("forecast","baseline"):
                    preds.append(dict(profile=p,**analyze87.performance(ss,key)))
    for filename,data in (("phases",phases),("io",summaries),("samples",samples),("cost",runs),
            ("retained",paired),("windows",windows),("errors",forecasts),("prediction",preds)):
        if data:export(filename+".csv",data,out)
    if len(list(cases()))==8:
        export("matched.csv",[r for p in ("first","second") for r in common(events,p,exp)],out)
        totals=[]
        for m in exp.MODES:
            rs=[r for r in runs if r["mode"]==m]
            agg={k:sum(float(x[k]) for x in rs) for k in ("n","hit","duration","switches","setup","switch_s",
                "loads35","flagged","residence35","kept","kept_hit")}
            totals.append(dict(mode=m,**agg,prep_per_job=agg["setup"]/agg["n"],switch_share=agg["switch_s"]/agg["duration"]))
        export("residency.csv",totals,out)
        if "A6.9" in exp.MODES:return
        tests=[]
        for p in ("first","second","all"):
            group=totals if p=="all" else [r for r in runs if r["profile"]==p]
            a,b=[next(r for r in group if r["mode"]==m) for m in ("A6.7","A6.8")]
            for k in ("switches","setup","hit"):
                old,new=float(a[k]),float(b[k])
                tests.append(dict(profile=p,metric=k,a67=old,a68=new,passed=int(new>=old if k=="hit" else new<old)))
        export("hypothesis.csv",tests,out)
if __name__=="__main__":main(exp.x.ROOT/"08_results"/sys.argv[1])
