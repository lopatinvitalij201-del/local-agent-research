"""Replay model traces and online decisions. Account for actual overlap and missed deadlines."""
import sys,json,hashlib
from pathlib import Path
from collections import Counter
from statistics import median,mean
from dataclasses import asdict
import stage83 as exp
from analyze82 import validate_reply,score
from sim82 import p95,export

OUT=Path(__file__).parent/"pilot83"

def replay(doc,adaptive_factory):
    rows={r["seq"]:r for r in doc["rows"]}
    jobs={i:exp.job(doc["specs"][i],r["preferred"]) for i,r in rows.items()}
    if doc["policy"]=="A6.2":
        policy=exp.router82.Dispatcher("A6.2")
        prev=0
        pending=[]
        cursor=0
        resident=None
        for r in doc["rows"]:
            while cursor<r["admitted"]:
                pending.append(jobs[cursor])
                cursor+=1
            assert r["dispatch"]>=prev
            chosen,m,rule=policy.pick(pending,r["dispatch"],resident)
            assert (chosen.seq,m,rule,resident)==(r["seq"],r["target"],r["rule"],r["resident"])
            if m not in ("expire","L0"):resident=m
            pending.remove(chosen)
            prev=r["end"]
        assert not pending and cursor==len(rows)
        return []
    order=[i for i in sorted(rows) if rows[i]["target"] not in ("field","L0","reject")]
    pending={}
    hist=[]
    controller=adaptive_factory()
    base=exp.router82.Dispatcher("A6.2")
    adaptive=doc["policy"] in ("A6.3","A6.4","A6.5","A6.6","A6.7","A6.8","A6.9")
    resident=None
    servers=iter(doc["servers"])
    fresh=False
    ready=0
    forecasts=[]
    for d in doc["decisions"]:
        now=d["at"]
        assert now>=ready
        while len(hist)<d["seen"]:
            i=order[len(hist)]
            pending[i]=j=jobs[i]
            assert j.arrival<=now
            hist.append((j.arrival,j.urgent))
        assert list(pending)==d["pending"] and resident==d["resident"]
        items=list(pending.values())
        if adaptive:
            if doc["policy"]=="A6.9":controller.probe=lambda i:d["estimates"].get("probe89")
            j,m,rule=controller.choose(items,now,resident,hist,d["temp"],d["ram"])
            assert controller.stats==d["estimates"]
            est=controller.stats
            if now+est["horizon"]<=doc["specs"][-1]["arrival"]:
                future=[jobs[i] for i in order if now<jobs[i].arrival<=now+est["horizon"]]
                forecasts.append(dict(at=now,forecast=est["forecast"],actual=len(future),
                    urgent=est["urgent_forecast"],actual_urgent=sum(x.urgent for x in future)))
        else:
            j,m,rule=base.pick(items,now,resident)
        if fresh and m!="expire" and doc["policy"] not in ("A6.4","A6.5","A6.6","A6.7","A6.8","A6.9"):
            if not adaptive and server["seq"] in pending:
                j,m,rule=pending[server["seq"]],resident,"reserved"
            if adaptive and any(q.urgent for q in items):
                j,m,rule=min((q for q in items if q.urgent),key=exp.router82.priority),resident,"urgent-ready"
            if m!=resident:
                matched=[q for q in items if q.preferred=="35B" or resident=="8B"]
                if matched:j,m,rule=min(matched,key=exp.router82.priority),resident,"first-ready"
        assert (j.seq,m,rule)==(d["chosen"],d["target"],d["rule"])
        if m not in (resident,"expire"):
            server=next(servers)
            assert (j.seq,now,m)==(server["seq"],server["begin"],server["model"])
            resident=m
            ready=server["ready"]
            controller.observe_load(m,ready-now)
            fresh=True
        else:
            r=rows[j.seq]
            assert (now,m,rule)==(r["dispatch"],r["target"],r["rule"])
            pending.pop(j.seq)
            ready=r["end"]
            if r["status"]!="expired":
                assert len(r["http"])==len(r["trace"])
                assert all(r["start"]<=a<=b<=r["end"] for a,b in r["http"])
                controller.observe_service(m,r["service"],j.preferred=="35B")
                fresh=False
    assert next(servers,None) is None and not pending and len(hist)==len(order)
    return forecasts

def main(folder,cases=exp.cases,schedule=exp.schedule,out=OUT,make_policy=lambda profile:exp.router83.Adaptive,*,paired=False,projected=False,calibrated=False,diagnostic=False,residency=False):
    if not __debug__:raise RuntimeError("Assertions required")
    meta=json.loads((folder/"meta.json").read_text("utf8"))
    assert meta["snapshot"]==exp.old.SNAP
    events=[]
    summary=[]
    starts=[]
    plans=[]
    forecasts=[]
    with exp.Memory(exp.DB,exp.Encoder(),True) as db:
        for p,m,seed in cases():
            f=folder/f"{p}_{m}.json"
            doc=json.loads(f.read_text("utf8"))
            specs=schedule(p)
            assert doc["specs"]==specs and doc["policy"]==m and doc["seed"]==seed
            rows=doc["rows"]
            assert sorted(r["seq"] for r in rows)==list(range(len(specs)))
            factory=make_policy(p)
            if m=="A6.4":
                from router84 import Reserved
                factory=Reserved
            elif m=="A6.5":
                from router85 import Predictive
                factory=Predictive
            elif m=="A6.6":
                from router86 import Calibrated
                factory=Calibrated
            elif m=="A6.7":
                from router87 import Diagnostic
                factory=Diagnostic
            elif m=="A6.9":
                from router89 import StorageAware
                factory=StorageAware
            elif m=="A6.8":
                from router88 import Resident
                factory=Resident
            labels=dict(profile=p,mode=m) if paired else dict(profile=p)
            forecasts.extend(dict(**labels,**x) for x in replay(doc,factory))
            loads=[]
            released=0
            for s in doc["servers"]:
                path=folder.parent/s["folder"]
                info=json.loads((path/"results.json").read_text("utf8"))
                samples=json.loads((path/"samples.json").read_text("utf8"))
                assert samples and info["completed"] and not info.get("sensor_error")
                assert info["sha256"]==exp.local.MODELS[s["model"]]["sha256"]
                begin=s.get("begin",next(r["dispatch"] for r in rows if r["seq"]==s["seq"]))
                load_start=s["ready"]-s["load"]
                assert released<=load_start+.01 and begin<=load_start+.01 and s["ready"]<=s["released"]<=doc["duration"]
                released=s["released"]
                loads.append((begin,load_start,s["ready"]))
                starts.append(dict(profile=p,mode=m,folder=s["folder"],model=s["model"],seq=s["seq"],
                    request=begin,process=load_start,ready=s["ready"],duration=s["ready"]-begin,
                    peak=info["max_gpu_C"],min_free=info["memory_MiB"]["available_min"],
                    samples=len(samples),measured=sum(x[7]!=None for x in samples),
                    thermal=sum(bool((x[7] or 0)&96) for x in samples)))
            http=[interval for x in rows for interval in x.get("http",[])]
            for d in doc.get("decisions",[]):
                if d["estimates"]:
                    estimates=d["estimates"]
                    if paired:estimates=dict(skips=None,age=None,busy=None) | estimates
                    if projected:estimates=dict(projected=None) | estimates
                    if calibrated:estimates=dict(p_urgent=None,slowdown=None,reserve_s=None) | estimates
                    if diagnostic:estimates=dict(hold_s=None) | estimates
                    if m=="A6.9":estimates={k:v for k,v in estimates.items() if k not in ("probe89","io_hold","read_projection")}
                    if residency:estimates=dict(starts600=None,age_model=None,protect=None,break_even=None,proposal=None) | estimates
                    plans.append(dict(**labels,at=d["at"],depth=len(d["pending"]),resident=d["resident"],
                        chosen=d["chosen"],model=d["target"],rule=d["rule"],**estimates))
            subset=[]
            for r in rows:
                s=specs[r["seq"]]
                t=exp.TASK[s["task"]]
                assert r["task"]==s["task"] and r["group"]==t["group"]
                assert all(r[k]==v for k,v in asdict(exp.job(s,exp.route(db,t))).items())
                assert r["arrival"]<=r["dispatch"]<=r["start"]<=r["end"]<=doc["duration"]
                assert (r["status"]=="expired")==(r["start"]>=r["arrival"]+r["max_wait"])
                if r["target"]=="field" and r["status"]!="expired":
                    assert m in ("A6.3","A6.4","A6.5","A6.6","A6.7","A6.8","A6.9") and s["urgent"]
                    check=exp.router83.field_read(t)
                    assert all(r[k]==v for k,v in check.items())
                    reason=score(t,r)
                elif r["status"]=="overload":
                    assert m in ("A6.4","A6.5","A6.6","A6.7","A6.8","A6.9") and r["target"]=="reject" and not r["trace"] and not r["calls"]
                    reason="OVERLOAD"
                else:reason=validate_reply(r,t,db)
                latency=r["end"]-s["arrival"]
                cpu=m!="A6.2" and r["target"] in ("L0","field") and reason!="EXPIRED"
                def inside(a,b):return cpu and a<=s["arrival"] and r["end"]<=b
                subset.append(dict(profile=p,mode=m,seq=s["seq"],task=r["task"],arrival=s["arrival"],
                    ttl=s["max_wait"],urgent=int(s["urgent"]),preferred=r["preferred"],target=r["target"],
                    rule=r["rule"],start=r["start"],end=r["end"],latency=latency,wait=r["start"]-s["arrival"],
                    ok=int(reason=="PASS"),hit=int(reason=="PASS" and latency<=s["max_wait"]),reason=reason,
                    cpu=int(cpu),startup=int(any(inside(a,b) for a,_,b in loads)),
                    process_start=int(any(inside(a,b) for _,a,b in loads)),
                    inference=int(any(inside(a,b) for a,b in http)),
                    text=r["text"],output=json.dumps(r["output"],ensure_ascii=False)))
            events.extend(subset)
            def total(key,condition=lambda x:True):return sum(x[key] for x in subset if condition(x))
            short=[x for x in subset if x["ttl"]==1]
            l0=[x for x in subset if x["preferred"]=="L0"]
            summary.append(dict(profile=p,mode=m,n=len(rows),ok=total("ok"),hit=total("hit"),
                short=len(short),short_hit=sum(x["hit"] for x in short),urgent=total("urgent"),
                urgent_hit=total("hit",lambda x:x["urgent"]),expired=sum(x["reason"]=="EXPIRED" for x in subset),
                l0=len(l0),l0_hit=sum(x["hit"] for x in l0),l0_p95=p95([x["latency"] for x in l0]),
                cpu=total("cpu"),startup=total("startup"),process=total("process_start"),inference=total("inference"),
                moe=sum(x["target"]=="35B" and x["reason"]!="EXPIRED" for x in subset),
                duration=doc["duration"],start_temp=doc["start_temp"],loads=len(loads),sha=hashlib.sha256(f.read_bytes()).hexdigest()))
            print(p,m,total("hit"),len(rows),"CPU",total("cpu"),"during start/HTTP",total("startup"),total("inference"),flush=True)
    for name,data in [("events",events),("summary",summary),("servers",starts),("decisions",plans),("forecast",forecasts)]:
        if data:export(name+".csv",data,out)
    (out/"manifest.json").write_text(json.dumps(dict(folder=folder.name,**meta),indent=2)+"\n","utf8")

if __name__=="__main__":main(exp.ROOT/"08_results"/sys.argv[1])
