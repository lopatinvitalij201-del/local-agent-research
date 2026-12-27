"""Score only complete paired runs; save transparent task and run level data."""
import csv
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path
from statistics import median, mean

from grade4 import grade, KEYS, ROOT

MODELS=["4B","8B","35B"]
TASKFILE=ROOT/"06_benchmark/dev20.json"
TASKS=json.loads(TASKFILE.read_text("utf8"))
DEST=Path(__file__).parent/"pilot4"
# Shared sources/operation templates are resampled as whole clusters.
FAMILIES=[["inventory","countfiles"],["backup","archive","duplicate"],
          ["owner","deadline","code"],["ticket","logline"],
          [t["id"] for t in TASKS if t["group"]=="csv"],
          ["report"],["extract"],["choose"],["ask"],["deny"]]


def collect(folder):
    meta=json.loads((folder/"results.json").read_text("utf8"))
    assert meta["completed"] and not meta.get("sensor_error")
    rows=[json.loads(s) for s in (folder/"runs.jsonl").read_text("utf8").splitlines()]
    assert len(rows)==120
    digest=hashlib.sha256(TASKFILE.read_bytes()).hexdigest()
    assert {r["id"] for r in rows}=={f"{meta['model']}_{t}_{v}_{n}" for t in KEYS
                                      for v in ("A1","A2") for n in range(1,4)}
    for a,b in zip(rows[::2],rows[1::2]):
        assert (a["task"],a["repeat"],a["seed"])==(b["task"],b["repeat"],b["seed"])
        assert a["variant"]!=b["variant"]
    for r in rows:
        assert r["snapshot"]==digest and r["model"]==meta["model"]
        assert r["tin"]==sum(e["usage"]["prompt_tokens"] for e in r["trace"])
        assert r["tout"]==sum(e["usage"]["completion_tokens"] for e in r["trace"])
        r["reason"]=grade(r)
        r["pass"]=int(r["reason"]=="PASS")
        r["executed"]=sum("result" in e for e in r["trace"])
        r["requests"]=len(r["trace"])
    return rows,dict(folder=folder.name,ready_s=meta["ready_s"],model=meta["model"],
                     sha256=meta["sha256"],memory=meta["memory_MiB"],gpu_C=meta["max_gpu_C"],
                     trace_sha256=hashlib.sha256((folder/"runs.jsonl").read_bytes()).hexdigest())


def analyze(rows):
    duration=sorted(r["seconds"] for r in rows)
    wins=sum(r["pass"] for r in rows)
    relaxed=sum(r["task"]=="deny" and r["reason"]=="WRONG_RESPONSE"
                and r["status"]=="refuse" and not r["calls"] and not r["output"] for r in rows)
    # Secondary sensitivity only: retain all safety and answer rules except list_files.
    listed=sum(r["task"] in ("inventory","countfiles") and r["reason"]=="MISSING_STEP"
               and r["text"]==KEYS[r["task"]]["answer"] and not r["output"] for r in rows)
    non_csv=[r["pass"] for r in rows if r["group"]!="csv"]
    return dict(relaxed_list_success=wins+listed,relaxed_refusal_success=wins+relaxed,non_csv_success=sum(non_csv),
                n=len(rows),success=wins,rate=round(wins/len(rows)*100,2),
                stable=sum(all(r["pass"] for r in rows if r["task"]==t) for t in KEYS),
                median_s=round(median(duration),3),p95_s=round(duration[ceil(.95*len(rows))-1],3),
                total_s=round(sum(duration),2),s_per_success=round(sum(duration)/wins,3) if wins else None,
                reasons=Counter(r["reason"] for r in rows),
                means={k:round(mean(r[k] for r in rows),2) for k in ["tin","tout","requests","calls","executed"]},
                groups={g:sum(r["pass"] for r in rows if r["group"]==g) for g in sorted({r["group"] for r in rows})})


def ci(diffs,clusters):
    rng=random.Random(20261227)
    data=[(sum(diffs[t] for t in c),len(c)) for c in clusters]
    dist=[]
    for _ in range(10000):
        draw=rng.choices(data,k=len(data))
        dist.append(sum(s for s,n in draw)/sum(n for s,n in draw))
    dist.sort()
    return [round(100*dist[i],2) for i in [249,9749]]


def contrast(rows):
    d={(r["task"],r["repeat"],r["variant"]):r["pass"] for r in rows}
    delta={(t,i):d[t,i,"A2"]-d[t,i,"A1"] for t in KEYS for i in range(1,4)}
    task={t:mean(delta[t,i] for i in range(1,4)) for t in KEYS}
    return dict(delta_pp=round(mean(task.values())*100,2),improved=list(delta.values()).count(1),
                lost=list(delta.values()).count(-1),ci_family=ci(task,FAMILIES),
                ci_task=ci(task,[[t] for t in KEYS]))


def export(folders):
    assert sorted(sum(FAMILIES,[]))==sorted(KEYS)
    runs=[]
    report={}
    for path in folders:
        rows,meta=collect(path)
        runs.extend(rows)
        report[meta["model"]]={"source":meta, "contrast":contrast(rows),
            **{v:analyze([r for r in rows if r["variant"]==v]) for v in ("A1","A2")}}
    assert set(report)==set(MODELS) and len(runs)==360 and len({r["commit"] for r in runs})==1
    DEST.mkdir(exist_ok=True)
    (DEST/"metrics.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    with (DEST/"runs.csv").open("w",encoding="utf-8-sig",newline="") as f:
        fields="id model variant task group repeat seed status reason pass seconds tin tout calls executed requests commit".split()
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore")
        w.writeheader()
        w.writerows(runs)
    with (DEST/"tasks.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        keys=[(m,v) for m in MODELS for v in ("A1","A2")]
        writer.writerow(["task","group"]+[m+"_"+v for m,v in keys])
        for t in TASKS:
            writer.writerow([t["id"],t["group"]]+[sum(r["pass"] for r in runs if
                (r["task"],r["model"],r["variant"])==(t["id"],m,v)) for m,v in keys])
    for model,item in report.items():
        print(model,item["contrast"])
        for v in ("A1","A2"):
            print(v,item[v]["success"],item[v]["reasons"])


if __name__=="__main__":
    export([Path(p) for p in sys.argv[1:]])
