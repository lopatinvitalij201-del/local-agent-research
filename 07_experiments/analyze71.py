"""Recheck each paired decision and measure the direct-lookup control."""
import csv
import json
import random
import statistics as st
import sys
import time
from collections import Counter
from pathlib import Path
import stage71 as exp
from analyze7 import digest, replay, MODELS
import grade7
import stage7

OUT=Path(__file__).parent/"pilot71"
keys=json.loads((exp.BENCH/"answers.json").read_text("utf8"))
empty=dict(status="finish",text="",output={},visible=[])

def judge(t,r):
    grade7.KEYS=keys
    return grade7.grade(dict(r,task=t["id"],visible=r.get("visible",r.get("evidence",[])),output=r.get("output",{})))["success"]

def bootstrap(rows,field):
    units=sorted({r[field] for r in rows})
    assert len(units)==8
    effects=[st.mean(r["checked"]-r["base"] for r in rows if r[field]==u) for u in units]
    rng=random.Random(72105)
    ci=sorted(100*sum(rng.choices(effects,k=8))/8 for _ in range(10000))
    return [round(ci[i],2) for i in (249,9749)]

def dist(r):
    if r["status"]=="clarify":
        return "clarify"
    if r["status"]!="finish":
        return "error"
    return "refuse" if grade7.norm(r["text"])=="нет данных" else "answer"

def summarize(rows):
    neg=[r for r in rows if not r["positive"]]
    pos=[r for r in rows if r["positive"]]
    assert len(neg)==len(pos)==96
    return dict(base=sum(r["base"] for r in rows),checked=sum(r["checked"] for r in rows),
        base_pos=sum(r["base"] for r in pos),checked_pos=sum(r["checked"] for r in pos),
        negative_before=Counter(r["before"] for r in neg),negative_after=Counter(r["after"] for r in neg),
        gains=sum(r["checked"]>r["base"] for r in rows),losses=sum(r["checked"]<r["base"] for r in rows),
        filter_only=sum(r["filter_only"] for r in rows),actions=Counter(r["action"] for r in rows),
        scope=bootstrap(rows,"scope"),group=bootstrap(rows,"group"),
        mean_check_ms=round(st.mean(r["check_ms"] for r in rows),3),
        median_s=round(st.median(r["seconds"] for r in rows),3),
        by_type={g:[sum(r[k] for r in rows if r["group"]==g) for k in ("base","checked")]
                 for g in sorted(set(r["group"] for r in rows))})

def lookup(db,t):
    return exp.evidence.verify(db.archive(t["scope"]),t["question"],empty)

def main(paths):
    if not __debug__:
        raise RuntimeError("Assertions required")
    OUT.mkdir(exist_ok=True)
    rows=[]
    results=dict(snapshot=exp.SNAP,answers=digest(exp.BENCH/"answers.json"),models={})
    assert set(keys)=={t["id"] for t in exp.QUERIES}
    commits=set()
    with exp.Memory(exp.DB,exp.Encoder(),True) as db:
        direct={}
        durations=[]
        for t in exp.QUERIES:
            start=time.perf_counter()
            answer=lookup(db,t)
            durations.append((time.perf_counter()-start)*1000)
            direct[t["id"]]=answer
        results["lookup"]=dict(median_ms=round(st.median(durations),3),
            success=sum(judge(t,direct[t["id"]]) for t in exp.QUERIES),
            actions=Counter(v["action"] for v in direct.values()))
        for m,path in zip(MODELS,paths,strict=True):
            folder=exp.ROOT/"08_results"/path
            file=folder/"runs71.jsonl"
            info=json.loads((folder/"results.json").read_text("utf8"))
            assert info["completed"] and info["model"]==m
            data=[json.loads(x) for x in file.read_text("utf8").splitlines()]
            assert len(data)==192
            for (rep,t,v),r in zip(exp.schedule(),data,strict=True):
                k=t["id"]
                assert r["id"]==f"{m}_{k}_A5_{rep}" and r["snapshot"]==exp.SNAP
                assert (r["model"],r["task"],r["group"],r["scope"],r["variant"],r["repeat"],r["seed"])==(
                    m,k,t["group"],t["scope"],v,rep,20261227+rep)
                commits.add(r["commit"])
                grade7.KEYS=keys
                replay(db,t,v,r)
                g=r["guard"]
                test=exp.evidence.verify(db.archive(t["scope"]),t["question"],r)
                assert all(g[f]==test[f] for f in ("action","text","status","evidence"))
                assert g["text"]==direct[k]["text"] and g["status"]==direct[k]["status"]
                assert r["seconds"]+g["total_s"]<180
                base=judge(t,r)
                checked=judge(t,g)
                # Filter rejects unsupported replies, but cannot restore missing positive answers.
                filt=checked if g["action"]!="recovered" else 0
                rows.append(dict(model=m,task=k,scope=t["scope"],group=t["group"],repeat=rep,
                    positive=int(bool(keys[k])),base=base,checked=checked,filter_only=filt,
                    before=dist(r),after=dist(g),action=g["action"],seconds=r["seconds"],
                    check_ms=round(1000*g["total_s"],5),question=t["question"],original=r["text"],
                    verified=g["text"],expected=" / ".join(f"{x['value']} [{x['ref']}]" for x in keys[k]) or "НЕТ ДАННЫХ"))
            print("verified",m,flush=True)
            results["models"][m]=dict(summary=summarize(rows[-192:]),server=info,folder=folder.name,sha256=digest(file))
        with exp.Memory(stage7.DB,db.encoder,True) as old:
            results["legacy"]=Counter(lookup(old,t)["action"] for t in stage7.QUERIES)
    assert len(commits)==1 and len(rows)==576
    results["commit"]=commits.pop()
    with (OUT/"pairs.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (OUT/"metrics.json").write_text(json.dumps(results,ensure_ascii=False,indent=2)+"\n","utf8")

if __name__=="__main__":
    main(sys.argv[1:])
