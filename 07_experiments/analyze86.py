"""Verify four matched runs. Score forecasts strictly after causal replay."""
import sys,json
from statistics import mean,median
import stage86 as exp
import analyze84,analyze85
from sim82 import table,export,p95
OUT=analyze85.OUT.with_name("pilot86")

def started(x):
    return x["reason"] not in ("EXPIRED","OVERLOAD")

def match(events):
    groups={}
    for x in events:
        groups.setdefault(int(x["seq"]),{})[x["mode"]]=x
    assert len(groups)==1401
    for g in groups.values():
        assert set(g)==set(exp.MODES)
        for key in ("arrival","task","ttl","preferred","urgent"):
            assert len({x[key] for x in g.values()})==1
    same=[g for g in groups.values() if all(x["preferred"]=="35B" and started(x) for x in g.values())]
    for mode in exp.MODES:
        rejects=[g for g in groups.values() if g[mode]["reason"]=="OVERLOAD"]
        hard=[g[mode] for g in groups.values() if g[mode]["preferred"]=="35B"]
        yield dict(mode=mode,common=len(same),wait95=p95([float(g[mode]["wait"]) for g in same]),
            common_hits=sum(int(g[mode]["hit"]) for g in same),
            hard_on_time=sum(started(x) and float(x["latency"])<=float(x["ttl"]) for x in hard),
            reject=len(rejects),saved_any=sum(any(int(r["hit"]) for r in g.values()) for g in rejects),
            **{"saved_"+m:sum(int(g[m]["hit"]) for g in rejects) for m in exp.MODES})

def inspect_gate(doc):
    rows={r["seq"]:r for r in doc["rows"]}
    forecasts=list(analyze85.replay(doc))
    end=doc["specs"][-1]["arrival"]
    times=[f["at"] for f in forecasts if rows[f["seq"]]["urgent"]]
    for f in forecasts:
        r=rows[f["seq"]]
        t=f["at"]
        f.update(arrival=r["arrival"],segment=min(3,1+int(r["arrival"]//600)),actual_model=r["target"])
        if "base" in f:
            assert t<=f["low"]<=f["eta"]<=f["high"]
            assert 0<=f["p10"]<=1
            obs=int(any(t<a<=t+10 for a in times)) if t+10<=end else None
            f.update(urgent_next10=obs,raw_prediction=f["base"]-r["arrival"],
                raw_error=r["end"]-f["base"] if f["started"] else None,
                lower=f["low"]-r["arrival"],upper=f["high"]-r["arrival"],
                covered=int(f["low"]<=r["end"]<=f["high"]) if f["started"] else None)
    return forecasts

def calibration(fs):
    filters={"all":lambda f:True,"burst":lambda f:f["burst"],"outside":lambda f:not f["burst"]}
    filters.update({f"segment{i}":lambda f,k=i:f["segment"]==k for i in (1,2,3)})
    filters.update({key:lambda f,k=key:f["category"]==k for key in sorted({f["category"] for f in fs})})
    for label,test in filters.items():
        sub=[f for f in fs if test(f)]
        xs=[f for f in sub if f["started"]]
        future=[f for f in sub if f["urgent_next10"] is not None]
        if not xs:continue
        yield dict(group=label,total=len(sub),started=len(xs),accepted=sum(x["action"]=="accept" for x in sub),
            missed=sum(x["missed"] or 0 for x in sub),mae_base=mean(abs(x["raw_error"]) for x in xs),
            mae=mean(abs(x["error"]) for x in xs),median_abs=median(abs(x["error"]) for x in xs),
            bias=mean(x["error"] for x in xs),p95_abs=p95([abs(x["error"]) for x in xs]),
            covered=sum(x["covered"] for x in xs),coverage=mean(x["covered"] for x in xs),
            mean_width=mean(x["upper"]-x["lower"] for x in xs),n10=len(future),
            p10=mean(x["p10"] for x in future),obs10=mean(x["urgent_next10"] for x in future),
            brier=mean((x["p10"]-x["urgent_next10"])**2 for x in future))

def main(folder,cases=exp.cases,out=OUT):
    analyze84.main(folder,cases,out,predictive=True,long_stream=True)
    events=table(out/"events.csv")
    for p,m,_ in cases():
        if m not in ("A6.5","A6.6"):continue
        doc=json.loads((folder/f"{p}_{m}.json").read_text("utf8"))
        fs=inspect_gate(doc)
        suffix=m[-1]
        export("eta6"+suffix+".csv",fs,out)
        export("ledger6"+suffix+".csv",[dict(at=t,seq=i,event=a,value=v) for t,i,a,v in doc["admissions"]],out)
        export("errors6"+suffix+".csv",list(analyze85.errors(fs)),out)
        if m=="A6.6":export("calibration.csv",list(calibration(fs)),out)
    if len(list(cases()))==4:
        # Post hoc sensitivity: remove the same arrival windows from every arm.
        # This does not cancel indirect backlog effects.
        stalls=[s for s in table(out/"servers.csv") if float(s["duration"])>30]
        def inside(x):
            return any(float(s["request"])<=float(x["arrival"])<float(s["ready"]) for s in stalls)
        sensitivity=[]
        for m in exp.MODES:
            for affected in (True,False):
                sub=[x for x in events if x["mode"]==m and inside(x)==affected]
                if sub:sensitivity.append(dict(mode=m,inside=affected,**analyze84.metrics(sub)))
        export("sensitivity.csv",sensitivity,out)
        matched=list(match(events))
        export("matched.csv",matched,out)
        totals=table(out/"totals.csv")
        assert [r["mode"] for r in totals]==list(exp.MODES)
        tests=[]
        def check(metric,idx,a,b,smaller=False):
            tests.append(dict(metric=metric,reference=exp.MODES[idx],benchmark=b,a66=a,
                              condition="maximum" if smaller else "minimum",passed=int(a<=b if smaller else a>=b)))
        check("hits",0,int(totals[3]["hit"]),int(totals[0]["hit"]))
        check("recovery",1,float(totals[3]["median_recovery"]),float(totals[1]["median_recovery"]),True)
        check("common_p95",1,matched[3]["wait95"],matched[1]["wait95"],True)
        check("complex_on_time",2,matched[3]["hard_on_time"],matched[2]["hard_on_time"])
        export("hypothesis.csv",tests,out)
        print("Joint hypothesis:",all(x["passed"] for x in tests))

if __name__=="__main__":main(exp.x.ROOT/"08_results"/sys.argv[1])
