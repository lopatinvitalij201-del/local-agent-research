"""Validate paired experiments, replay frozen tools and export stage 6 evidence."""
import argparse
import csv
import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path

from stage6 import ROOT, TASKS, SNAPSHOT, adaptive, schedule
from grade5 import KEYS, FAMILIES, grade
from analyze5 import MODELS, breakdown, paired

DEST=ROOT/"07_experiments/pilot6"
VARIANTS=adaptive.VARIANTS
PAIRS=[("A2","A3"),("A3","A3.1"),("A2","A3.1"),("A3.1","A4"),("A2","A4"),("A3","A4")]


def audit(row,task):
    stream=iter(row["trace"])
    def generate(msg,fmt,limit,timeout):
        event=next(stream)
        assert (event["phase"]=="plan")==(fmt==adaptive.planning.PLAN_FORMAT)
        assert event["usage"]["completion_tokens"]<=limit
        return {"choices":[dict(message=dict(content=event["raw"]),finish_reason=event["stop"])],
                "usage":event["usage"]}
    public={k:task[k] for k in ("prompt","files","slots")}
    copy=adaptive.execute(public,row["variant"],generate)
    assert next(stream,None) is None
    for k in ("status","text","calls","tout","tin","output","intermediate","graph","checks","repairs","route"):
        assert row[k]==copy[k],(row["id"],k,row[k],copy[k])
    for old,new in zip(row["trace"],copy["trace"],strict=True):
        assert all(old.get(k)==new.get(k) for k in ("call","result","step","detected"))
    assert grade(dict(copy,task=row["task"],group=row["group"]))==grade(row)


def collect(path,partial=False,replay=True):
    path=Path(path)
    trace=path/"runs6.jsonl"
    rows=[json.loads(s) for s in trace.read_text("utf8").splitlines()]
    if not partial:
        assert len(rows)==720 and len({r["id"] for r in rows})==720
    for row,(rep,t,v) in zip(rows,schedule()):
        assert row["snapshot"]==SNAPSHOT and row["seed"]==20261227+rep
        assert (row["task"],row["variant"],row["repeat"],row["group"])==(t["id"],v,rep,t["group"])
        assert row["id"]==f"{row['model']}_{t['id']}_{v}_{rep}"
        assert len(row["repairs"])<=(2 if v=="A4" else 0)
        assert row["calls"]<=32 and row["tout"]<=4096
        assert sum(e["usage"]["completion_tokens"] for e in row["trace"])==row["tout"]
        assert sum(e["usage"]["prompt_tokens"] for e in row["trace"])==row["tin"]
        if replay:
            audit(row,t)
        row["reason"]=grade(row)
        row["success"]=int(row["reason"]=="PASS")
        row["family"]=FAMILIES[t["id"]]
        row["required"]=len(KEYS[t["id"]]["steps"])
        row["completed_steps"]=len(row["intermediate"])
        row["requests"]=len(row["trace"])
        row["plan_s"]=row["trace"][0]["at"] if row["route"]=="plan" else 0
        row["nrepair"]=len(row["repairs"])
        row["feedback"]="|".join(item["code"] for item in row["repairs"])
        for k in ("seconds","plan_s","cooldown"):
            row[k]=round(row[k],5)
    if partial:
        return rows,{}
    info=json.loads((path/"results.json").read_text("utf8"))
    assert info["completed"] and not info.get("sensor_error")
    assert {r["model"] for r in rows}=={info["model"]}
    samples=json.loads((path/"samples.json").read_text("utf8"))
    assert samples and all(x[0]<y[0] for x,y in zip(samples,samples[1:]))
    assert all(r["start"]<r["end"] for r in rows)
    assert all(x["end"]<=y["start"] for x,y in zip(rows,rows[1:]))
    active=[s for s in samples if len(s)==8 and s[6] is not None and s[6]>0]
    return rows,dict(folder=path.name,trace_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(),
                     ready_s=info["ready_s"],memory=info["memory_MiB"],gpu_C=info["max_gpu_C"],
                     sha256=info["sha256"],samples=len(samples),clock_samples=len(active),
                     temp_flag_samples=sum(bool(s[7] & (32|64)) for s in active),
                     median_clock_mhz=statistics.median(s[6] for s in active) if active else None,
                     cooldown_s=round(sum(r["cooldown"] for r in rows),2))


def summarize(rows,meta):
    selections={v:[r for r in rows if r["variant"]==v] for v in VARIANTS}
    for group in zip(*selections.values(),strict=True):
        assert len({(r["task"],r["seed"]) for r in group})==1
    contrasts={}
    for a,b in PAIRS:
        pairs=[r for pair in zip(selections[a],selections[b],strict=True) for r in pair]
        contrasts[b+"-"+a]=paired(pairs)
    treated=[(a,b) for a,b in zip(selections["A3.1"],selections["A4"]) if b["repairs"]]
    changed=sum(r["success"]!=base["success"] for r,x,y in
                zip(selections["A3.1"],selections["A2"],selections["A3"])
                for base in [y if r["route"]=="plan" else x])
    return dict(source=meta,contrasts=contrasts,route_disagreements=changed,
                routes=Counter(r["route"] for r in selections["A3.1"]),
                repair=dict(affected=len(treated),attempts=sum(b["nrepair"] for a,b in treated),
                            passed=sum(b["success"] for a,b in treated),
                            improved=sum(b["success"]>a["success"] for a,b in treated),
                            lost=sum(b["success"]<a["success"] for a,b in treated),
                            first=Counter(b["repairs"][0]["code"] for a,b in treated),
                            outcomes=Counter(b["reason"] for a,b in treated)),
                **{v:breakdown(seq) for v,seq in selections.items()})


def export(paths):
    allrows=[]
    report={}
    for path in paths:
        rows,meta=collect(path)
        m=rows[0]["model"]
        report[m]=summarize(rows,meta)
        print(m,[report[m][v]["success"] for v in VARIANTS],report[m]["repair"],flush=True)
        allrows+=rows
    assert len(allrows)==2160 and set(report)==set(MODELS)
    assert len({r["commit"] for r in allrows})==1
    DEST.mkdir(exist_ok=True)
    (DEST/"metrics.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    with (DEST/"runs.csv").open("w",encoding="utf-8-sig",newline="") as f:
        fields="id model variant task group family required repeat seed route status reason success seconds plan_s nrepair feedback checks calls completed_steps requests tin tout cooldown commit".split()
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
