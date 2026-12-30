"""Audit the timed admission ledger and compare matched outcomes."""
import statistics as st
import json,sys
import stage85 as exp
import analyze84
from router85 import ForecastGate,kind
from sim82 import table,export,p95
OUT=analyze84.OUT.with_name("pilot85")
MODES=("A6.3","A6.4","A6.5")

def replay(doc):
    rows={r["seq"]:r for r in doc["rows"]}
    if doc["policy"] in ("A6.7","A6.8","A6.9"):
        from router87 import LoadGate
        gate=LoadGate(lambda:t)
    elif doc["policy"]=="A6.6":
        from router86 import CalibratingGate
        gate=CalibratingGate(lambda:t)
    else:gate=ForecastGate(lambda:t)
    last=0
    starts=iter(doc["servers"])
    switched=None
    for t,i,event,v in doc["admissions"]:
        r=rows[i]
        assert last<=t<=doc["duration"] and r["arrival"]<=t
        last=t
        if event in ("accept","reject","limit"):
            j=exp.x.job(doc["specs"][i],r["preferred"])
            assert t<=r["start"] and v==kind(j,exp.x.TASK[r["task"]])
            assert gate.admit(j,v)==(r["target"]!="reject")
            assert gate.forecasts[i]==r["forecast"]
        else:
            if event=="switch":
                assert switched is None
                switched=next(starts)
                assert (switched["seq"],switched["model"])==(i,v)
                assert switched["begin"]<=t<=switched["start"]
            elif event=="ready":
                assert switched["seq"]==i and switched["model"]==v and switched["ready"]<=t
                switched=None
            elif event=="start":
                assert r["target"]==v and r["start"]<=t<=r["end"]
            elif event=="release":
                assert r.get("service")==v and r["start"]<=t<=r["end"]
            else:raise ValueError(event)
            gate.update(event,i,v)
    assert next(starts,None) is None and switched is None
    assert not gate.live and not gate.running
    assert [list(x) for x in gate.log]==doc["admissions"]
    assert list(gate.forecasts)==[i for i in sorted(rows) if rows[i]["target"] not in ("L0","field")]
    for i,f in gate.forecasts.items():
        r=rows[i]
        started="service" in r
        yield dict(profile=doc["profile"],seq=i,burst=int(100<=r["arrival"]%200<120),**f,predicted=f["eta"]-r["arrival"],
            deadline=r["max_wait"],started=int(started),actual=r["end"]-r["arrival"] if started else None,
            error=r["end"]-f["eta"] if started else None,
            missed=int(not started or r["end"]>r["arrival"]+r["max_wait"]) if f["action"]=="accept" else None)

def compare(events):
    groups={}
    for r in events:
        groups.setdefault((r["profile"],r["seq"]),{})[r["mode"]]=r
    assert len(groups)==940
    for idx,g in groups.items():
        assert len(g)==3
        for key in ("task","arrival","ttl","preferred","urgent"):
            assert len({x[key] for x in g.values()})==1
    common=[g for g in groups.values() if all(x["preferred"]=="35B" and x["reason"] not in
             ("EXPIRED","OVERLOAD") for x in g.values())]
    for m in MODES:
        rejected=[g for g in groups.values() if g[m]["reason"]=="OVERLOAD"]
        yield dict(mode=m,common_hard=len(common),p95=round(p95([float(g[m]["wait"]) for g in common]),3),
            common_hits=sum(int(g[m]["hit"]) for g in common),rejected=len(rejected),
            **{"saved_by_"+b:sum(int(g[b]["hit"]) for g in rejected) for b in MODES},
            saved_any=sum(any(int(x["hit"]) for x in g.values()) for g in rejected))

def errors(rows):
    for category in ["all","burst","outside"]+sorted({x["category"] for x in rows}):
        xs=[x for x in rows if category=="all" or x["category"]==category]
        if category in ("burst","outside"):xs=[x for x in rows if x["burst"]==(category=="burst")]
        err=[x["error"] for x in xs if x["started"]]
        if not err:continue
        yield dict(category=category,n=len(xs),started=len(err),missed=sum(x["missed"] or 0 for x in xs),
            accepted=sum(x["action"]=="accept" for x in xs),mae=round(st.mean(map(abs,err)),3),
            median_abs=round(st.median(map(abs,err)),3),p95_abs=round(p95(list(map(abs,err))),3),
            bias_actual_minus_prediction=round(st.mean(err),3))

def main(folder,cases=exp.cases,out=OUT):
    analyze84.main(folder,cases,out,predictive=True)
    eta=[]
    logs=[]
    for p,m,_ in cases():
        if m=="A6.5":
            doc=json.loads((folder/f"{p}_{m}.json").read_text("utf8"))
            eta.extend(replay(doc))
            logs.extend(dict(profile=p,at=t,seq=i,event=a,value=v) for t,i,a,v in doc["admissions"])
    if eta:
        export("ledger65.csv",logs,out)
        export("eta.csv",eta,out)
        export("errors.csv",list(errors(eta)),out)
    if len(list(cases()))==6:export("matched.csv",list(compare(table(out/"events.csv"))),out)

if __name__=="__main__":main(exp.x.ROOT/"08_results"/sys.argv[1])
