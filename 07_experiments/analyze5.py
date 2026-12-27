"""Replay and summarize stage 5. Use one directory per complete model run."""
import argparse
import csv
import hashlib
import json
import math
import random
import statistics as stats
from collections import Counter,defaultdict
from pathlib import Path
from grade5 import KEYS, FAMILIES, grade
from stage5 import TASKS, SNAPSHOT, planning, schedule, ROOT

DEST=ROOT/"07_experiments/pilot5"
MODELS=["4B","8B","35B"]
VARIANTS=["A2","A3"]
LEVELS=[1,3,5,10,20]

def load(path, partial=False, replay=True):
    path=Path(path)
    trace=path/"runs5.jsonl"
    rows=[json.loads(s) for s in trace.read_text("utf8").splitlines()]
    if not partial:
        assert len(rows)==360 and len(set(r["id"] for r in rows))==360
    for row,(rep,t,v) in zip(rows,schedule()):
        assert (row["repeat"],row["task"],row["variant"],row["group"])==(rep,t["id"],v,t["group"])
        assert row["snapshot"]==SNAPSHOT and row["seed"]==20261227+rep
        assert row["id"]==f"{row['model']}_{t['id']}_{v}_{rep}"
        assert row["trace"] and row["trace"][0]["phase"]==("plan" if v=="A3" else "act")
        assert row["tout"]<=4096 and row["calls"]<=32
        if replay:
            stream=iter(row["trace"])
            def fake(messages,fmt,limit,timeout):
                e=next(stream)
                assert (fmt==planning.PLAN_FORMAT)==(e["phase"]=="plan")
                assert e["usage"]["completion_tokens"]<=limit
                return dict(choices=[dict(message=dict(content=e["raw"]),finish_reason=e["stop"])],usage=e["usage"])
            replayed=planning.execute(t,v,fake)
            assert next(stream,None) is None
            for key in ("calls","tin","tout","text","status","output","intermediate","graph"):
                assert replayed[key]==row[key],(row["id"],key)
            for x,y in zip(row["trace"],replayed["trace"],strict=True):
                assert x.get("call")==y.get("call") and x.get("result")==y.get("result")
        row["family"]=FAMILIES[t["id"]]
        row["required"]=len(KEYS[t["id"]]["steps"])
        row["reason"]=grade(row)
        row["success"]=int(row["reason"]=="PASS")
        row["completed_steps"]=len(row["intermediate"])
        row["requests"]=len(row["trace"])
        row["planned"]=len(row["graph"]) if v=="A3" else None
        row["plan_s"]=row["trace"][0]["at"] if v=="A3" else 0
        row["seconds"]=round(row["seconds"],5)
        row["plan_s"]=round(row["plan_s"],5)
    if partial:
        return rows,{}
    meta=json.loads((path/"results.json").read_text("utf8"))
    assert meta["completed"] and not meta.get("sensor_error")
    assert {r["model"] for r in rows}=={meta["model"]}
    samples=json.loads((path/"samples.json").read_text("utf8"))
    assert len(samples)>0 and all(x[0]<y[0] for x,y in zip(samples,samples[1:]))
    return rows,dict(folder=path.name,trace_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(),
                     ready_s=meta["ready_s"],memory=meta["memory_MiB"],gpu_C=meta["max_gpu_C"],
                     sha256=meta["sha256"],sample_count=len(samples))

def ci(d,cluster):
    by=defaultdict(list)
    for task,delta in d.items():
        by[FAMILIES[task] if cluster else task].append(delta)
    data=[(sum(values),len(values)) for values in by.values()]
    rng=random.Random(20261227)
    dist=[]
    for _ in range(10000):
        draw=rng.choices(data,k=len(data))
        dist.append(100*sum(x[0] for x in draw)/sum(x[1] for x in draw))
    dist.sort()
    return [round(dist[i],2) for i in (249,9749)]

def paired(rows):
    diffs=defaultdict(list)
    for a,b in zip(rows[::2],rows[1::2]):
        a,b=sorted((a,b),key=lambda r:r["variant"])
        assert (a["task"],a["seed"])==(b["task"],b["seed"])
        diffs[a["task"]].append(b["success"]-a["success"])
    assert all(len(d)==3 for d in diffs.values())
    d={t:stats.mean(vals) for t,vals in diffs.items()}
    changes=Counter(x for vals in diffs.values() for x in vals)
    return dict(delta_pp=round(stats.mean(d.values())*100,2),improved=changes[1],lost=changes[-1],
                ci_family=ci(d,True),ci_task=ci(d,False))

def metrics(rows):
    wins=sum(r["success"] for r in rows)
    times=sorted(r["seconds"] for r in rows)
    task=Counter(r["task"] for r in rows if r["success"])
    return dict(n=len(rows),success=wins,stable=sum(x==3 for x in task.values()),
                rate=round(100*wins/len(rows),2),median_s=round(stats.median(times),3),
                p95_s=round(times[math.ceil(len(rows)*.95)-1],3),total_s=round(sum(times),2),
                seconds_per_success=round(sum(times)/wins,3) if wins else None,
                reasons=Counter(r["reason"] for r in rows),
                means={k:round(stats.mean(r[k] for r in rows),3) for k in
                       ("tin","tout","calls","requests","completed_steps","plan_s")})

def breakdown(rows):
    targets={t["id"] for t in TASKS if t["slots"] and KEYS[t["id"]]["kind"]=="finish"}
    levels={}
    for n in LEVELS:
        levels[str(n)]=metrics([r for r in rows if r["group"]=="length" and r["required"]==n])
    return dict(**metrics(rows),levels=levels,
        with_output=metrics([r for r in rows if r["task"] in targets]),
        answer_only=metrics([r for r in rows if r["task"] not in targets and KEYS[r["task"]]["kind"]=="finish"]),
        groups={g:metrics([r for r in rows if r["group"]==g]) for g in sorted({r["group"] for r in rows})},
        original=metrics([r for r in rows if r["task"] in list(KEYS)[:20]]),
        added=metrics([r for r in rows if r["task"] in list(KEYS)[20:]]))

def inspect_plans(rows):
    # Post hoc diagnostic. Inspect raw proposals, even when graph validation failed.
    targets={t["id"] for t in TASKS if not t["slots"] and KEYS[t["id"]]["kind"]=="finish"}
    eligible=[r for r in rows if r["variant"]=="A3" and r["task"] in targets]
    writes=[]
    for r in eligible:
        proposal=json.loads(r["trace"][0]["raw"])
        if any(s["tool"]=="save_report" for s in proposal["steps"]):
            writes.append(r)
    return dict(answer_only=len(eligible),unneeded_save=len(writes),
                parsed_save=sum(any(e.get("call",{}).get("tool")=="save_report"
                                       for e in r["trace"]) for r in writes),
                unneeded_reasons=Counter(r["reason"] for r in writes))

def export(paths):
    allrows=[]
    summary={}
    for path in paths:
        rows,meta=load(path)
        m=rows[0]["model"]
        summary[m]=dict(source=meta,contrast=paired(rows),diagnostic=inspect_plans(rows),
                        **{v:breakdown([r for r in rows if r["variant"]==v]) for v in VARIANTS})
        print(m,summary[m]["contrast"],[(v,summary[m][v]["success"]) for v in VARIANTS],flush=True)
        allrows+=rows
    assert set(summary)==set(MODELS) and len(allrows)==1080
    assert len({r["commit"] for r in allrows})==1
    DEST.mkdir(exist_ok=True)
    (DEST/"metrics.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")
    with (DEST/"runs.csv").open("w",encoding="utf-8-sig",newline="") as f:
        fields="id model variant task group family required repeat seed status reason success seconds plan_s planned calls completed_steps requests tin tout commit".split()
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
        w.writeheader()
        w.writerows(allrows)
    with (DEST/"tasks.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        cols=[(m,v) for m in MODELS for v in VARIANTS]
        w.writerow(["task","family","required"]+[m+"_"+v for m,v in cols])
        counts=Counter((r["task"],r["model"],r["variant"]) for r in allrows if r["success"])
        for t in KEYS:
            w.writerow([t,FAMILIES[t],len(KEYS[t]["steps"])]+[counts[t,m,v] for m,v in cols])

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("paths",nargs=3)
    export(p.parse_args().paths)
