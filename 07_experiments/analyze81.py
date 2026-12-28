"""Offline audit of actual single-server cold queues. Replays model replies as recorded."""
from pathlib import Path
from dataclasses import asdict
from collections import Counter
import random
import json
import csv
import statistics as st
import sys
import hashlib
import stage81 as exp
from stage8 import direct,execute,router8
import math
import grade4,grade7

OUT=Path(__file__).parent/"pilot81"
keys=json.loads((exp.BENCH/"answers.json").read_text("utf8"))
grade7.KEYS=keys

def score(t,r):
    if t["interface"]=="files":
        return grade4.grade(r,keys)
    return grade7.grade(r)["reason"]

def audit(t,r,db,resident,planned):
    a=db.archive(t["scope"]) if t["interface"]=="archive" else {}
    decision=planned or router8.select(t["prompt"],t["interface"],t["files"],t["slots"],a,
                                db.encoder.tokenizer,resident,180,r["policy"])
    assert decision.resident==resident and r["decision"]==asdict(decision)
    stream=iter(r["trace"])
    def fake(msg,fmt,limit,timeout):
        e=next(stream)
        assert e["usage"]["completion_tokens"]<=limit
        return dict(choices=[dict(message=dict(content=e["raw"]),finish_reason=e["stop"])],usage=e["usage"])
    copy=direct(a,t["prompt"]) if decision.target=="L0" else execute(t,db,fake)
    assert next(stream,None) is None
    for field in ("text","status","output","calls","tin","tout","visible","ranks","checks","repairs","route","action"):
        assert copy.get(field)==r.get(field),(t["id"],field)
    for x,y in zip(copy["trace"],r["trace"],strict=True):
        for f in ("call","result","phase","step","detected"):
            assert x.get(f)==y.get(f)
    reason=score(t,r)
    assert reason==score(t,dict(copy,task=t["id"],group=t["group"]))
    return decision,reason

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def export(file,rows):
    with (OUT/file).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

def ci(deltas,field):
    vals=[st.mean(r["delta"] for r in deltas if r[field]==v) for v in sorted(set(r[field] for r in deltas))]
    assert len(vals)==12
    rng=random.Random(20261227)
    draws=sorted(100*st.mean(rng.choices(vals,k=len(vals))) for _ in range(10000))
    return dict(mean=100*st.mean(vals),lower95=draws[499],two_sided=[draws[249],draws[9749]])

def latency(rows):
    times=sorted(x["completion"] for x in rows)
    return dict(n=len(rows),mean=st.mean(times),median=st.median(times),
                p95=times[math.ceil(.95*len(times))-1],max=times[-1],
                late=sum(t>180 for t in times),wait_mean=st.mean(x["wait"] for x in rows))

def main(folder):
    if not __debug__:raise RuntimeError("Enable assertions")
    OUT.mkdir(exist_ok=True)
    meta=json.loads((folder/"meta.json").read_text("utf8"))
    assert meta["snapshot"]==exp.SNAP
    assert set(keys)=={t["id"] for t in exp.TASKS}
    runs=[]
    queues=[]
    starts=[]
    seen=set()
    with exp.Memory(exp.DB,exp.Encoder(),True) as db:
        for rep,order in enumerate(exp.ORDER,1):
            for idx in order:
                policy=exp.POLICIES[idx]
                file=folder/f"{rep}_{policy}.json"
                doc=json.loads(file.read_text("utf8"))
                assert doc["rep"]==rep and doc["policy"]==policy and len(doc["rows"])==72
                previous=None
                last_end=0
                server=None
                switches=iter(doc["servers"])
                tasks=list(exp.queue(rep))
                if policy=="A6.1":
                    seq,plan=exp.router81.plan(tasks,db)
                    assert plan==doc["plan"] and doc["planning_s"]<=doc["rows"][0]["start"]
                    assert sorted(j for j,_ in seq)==list(range(72))
                else:
                    seq=list(enumerate([None]*72))
                for i,((arrival,planned),r) in enumerate(zip(seq,doc["rows"],strict=True)):
                    assert r.get("arrival_index",i)==arrival
                    t=tasks[arrival]
                    assert (r["task"],r["position"],r["rep"],r["policy"],r["seed"],r["group"])==(
                        t["id"],i,rep,policy,20261227+rep,t["group"])
                    assert last_end<=r["start"]<=r["end"]<=doc["duration"]
                    assert abs(r["end"]-r["start"]-r["wall"])<1e-6 and r["wall"]<180
                    last_end=r["end"]
                    dec,reason=audit(t,r,db,previous,planned)
                    assert r["switch"]==(dec.target not in ("L0",previous))
                    if r["switch"]:
                        prior=server
                        server=next(switches)
                        assert (server["first"],server["model"],server["before"])==(i,dec.target,previous)
                        assert r["start"]<=server["ready"]<=r["end"]<=server["released"]<=doc["duration"]
                        if prior:
                            assert prior["released"]<=server["ready"]-server["load_s"]+.01
                        assert server["folder"] not in seen
                        seen.add(server["folder"])
                        path=folder.parent/server["folder"]
                        info=json.loads((path/"results.json").read_text("utf8"))
                        assert info["completed"] and info["model"]==dec.target
                        assert info["sha256"]==exp.local.MODELS[dec.target]["sha256"]
                        samples=json.loads((path/"samples.json").read_text("utf8"))
                        assert samples and not info.get("sensor_error")
                        starts.append(dict(rep=rep,policy=policy,position=i,**server,
                            ready_from_request=server["ready"]-r["start"],peak_C=info["max_gpu_C"],
                            min_free_MiB=info["memory_MiB"]["available_min"],gpu_MiB=info["memory_MiB"]["gpu_peak"],
                            thermal=sum(bool(s[7]&96) for s in samples if s[7]!=None),
                            measurements=sum(s[7]!=None for s in samples),sha=info["sha256"]))
                        previous=dec.target
                    assert r["server"]==(server["folder"] if server else None)
                    if server:assert r["end"]<=server["released"]
                    key=keys[t["id"]]
                    expected=(" / ".join(f"{x['value']} [{x['ref']}]" for x in key) or "НЕТ ДАННЫХ") if isinstance(key,list) else key["answer"] or json.dumps(key["output"],ensure_ascii=False)
                    runs.append(dict(policy=policy,repeat=rep,position=i,task=t["id"],group=t["group"],scope=t["scope"],
                        arrival=arrival,wait=r["start"],completion=r["end"],late=int(r["end"]>180),
                        new=int(t["scope"].startswith("hub")),hard=int(t["group"] in ("dual","mixed","hours")),
                        target=dec.target,rule=dec.rule,resident=dec.resident,load=int(r["switch"]),reason=reason,success=int(reason=="PASS"),
                        wall=r["wall"],infer_s=r["infer_s"],route_s=r["route_s"],tin=r["tin"],tout=r["tout"],calls=r["calls"],
                        prompt=t["prompt"],answer=r["text"],output=json.dumps(r["output"],ensure_ascii=False),expected=expected))
                assert next(switches,None) is None
                sub=runs[-72:]
                queues.append(dict(policy=policy,repeat=rep,wins=sum(r["success"] for r in sub),
                    planning_s=doc.get("planning_s",0.),late=sum(x["late"] for x in sub),
                    p95=latency(sub)["p95"],duration=doc["duration"],work=sum(r["infer_s"] for r in sub),loads=len(doc["servers"]),
                    switches=len(doc["servers"])-1,sha256=sha(file)))
                print(rep,policy,queues[-1]["wins"],round(doc["duration"],2),flush=True)
    assert len({(r["task"],r["repeat"],r["policy"]) for r in runs})==648
    ref={(x["repeat"],x["task"]):x["completion"] for x in runs if x["policy"]=="A6"}
    for x in runs:
        x["delta_vs_A6_s"]=x["completion"]-ref[x["repeat"],x["task"]]
    export("runs.csv",runs)
    export("queues.csv",queues)
    export("servers.csv",starts)
    result=dict(meta=meta,keys=sha(exp.BENCH/"answers.json"),policies={},contrasts={})
    for p in exp.POLICIES:
        sub=[r for r in runs if r["policy"]==p]
        q=[r for r in queues if r["policy"]==p]
        result["policies"][p]=dict(wins=sum(r["success"] for r in sub),
            latency=latency(sub),complex_latency=latency([x for x in sub if x["hard"]]),
            new_wins=sum(x["success"] for x in sub if x["new"]),
            hard_wins=sum(x["success"] for x in sub if x["hard"]),
            later_than_A6=sum(x["delta_vs_A6_s"]>0 for x in sub),
            worst_delay=max(x["delta_vs_A6_s"] for x in sub),
            groups={g:sum(x["success"] for x in sub if x["group"]==g) for g in sorted(set(x["group"] for x in sub))},
            targets=Counter(x["target"] for x in sub),loads=sum(a["loads"] for a in q),
            switches=sum(a["switches"] for a in q),duration=sum(a["duration"] for a in q),
            work=sum(a["work"] for a in q),tokens=sum(x["tin"]+x["tout"] for x in sub),
            route_ms=1000*(sum(x["route_s"] for x in sub)+sum(x["planning_s"] for x in q)))
    for p,b in [("A6.1","A6"),("A6.1","L0+8B"),("A6","L0+8B")]:
        base={(x["task"],x["repeat"]):x["success"] for x in runs if x["policy"]==b}
        deltas=[dict(delta=x["success"]-base[x["task"],x["repeat"]],scope=x["scope"],group=x["group"]) for x in runs if x["policy"]==p]
        times=[(r["duration"],s["duration"]) for r in queues if r["policy"]==p for s in queues
               if s["policy"]==b and r["repeat"]==s["repeat"]]
        def gain(ts):
            return 100*(1-sum(x for x,y in ts)/sum(y for x,y in ts))
        rng=random.Random(20261227)
        draws=sorted(gain(rng.choices(times,k=3)) for _ in range(10000))
        result["contrasts"][p+" vs "+b]=dict(scope=ci(deltas,"scope"),group=ci(deltas,"group"),
            time_gain=gain(times),time_ci=[draws[249],draws[9749]],repeats=[gain([t]) for t in times],
            gains=sum(x["delta"]>0 for x in deltas),losses=sum(x["delta"]<0 for x in deltas))
    (OUT/"metrics.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n","utf8")

if __name__=="__main__":
    main(exp.ROOT/"08_results"/sys.argv[1])
