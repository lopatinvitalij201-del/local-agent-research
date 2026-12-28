"""Audit an ordered triple of local runs and publish portable paired evidence."""
import csv
import hashlib
import json
import math
import random
import statistics as st
import sys
import tempfile
from collections import Counter
from pathlib import Path
from stage7 import ROOT, DB, SNAP, BENCH, QUERIES, SOURCES, schedule, Memory, Encoder, rag7
from grade7 import KEYS,grade

OUT=Path(__file__).parent/"pilot7"
MODELS=["4B","8B","35B"]
VARIANTS=["A4","A5"]
groups=list(dict.fromkeys(t["group"] for t in QUERIES))

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def export(name,data):
    with (OUT/name).open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)

def replay(db,t,v,row):
    stream=iter(row["trace"])
    def generate(messages,fmt,limit,timeout):
        e=next(stream)
        return dict(choices=[dict(message=dict(content=e["raw"]),finish_reason=e["stop"])],usage=e["usage"])
    copy=rag7.execute(db,t["scope"],t["question"],v,generate)
    assert next(stream,None) is None
    for field in "status text intermediate output calls repairs checks tin tout visible cited ranks citation_ok".split():
        assert copy[field]==row[field],(row["id"],field)
    assert grade(dict(copy,task=t["id"]))==grade(row)
    for a,b in zip(copy["trace"],row["trace"],strict=True):
        for key in ("call","result","phase","detected"):
            assert a.get(key)==b.get(key),(row["id"],key)

def audit(db,paths):
    rows={}
    meta={}
    for model,path in zip(MODELS,paths,strict=True):
        info=json.loads((path/"results.json").read_text("utf8"))
        samples=json.loads((path/"samples.json").read_text("utf8"))
        assert info["completed"] and model==info["model"]
        src=path/"runs7.jsonl"
        data=[json.loads(line) for line in src.read_text("utf8").splitlines()]
        assert len(data)==216 and len({r["id"] for r in data})==216
        info.update(folder=path.name,runs_sha256=digest(src),samples_sha256=digest(path/"samples.json"),
                    thermal=sum(bool(s[7]&96) for s in samples if s[7] is not None),
                    measured=sum(s[7] is not None for s in samples),elapsed=data[-1]["end"])
        meta[model]=info
        for (rep,t,v),row in zip(schedule(),data,strict=True):
            key=t["id"]
            assert row["id"]==f"{model}_{key}_{v}_{rep}" and row["seed"]==20261227+rep
            assert (row["task"],row["model"],row["repeat"],row["variant"])==(key,model,rep,v)
            assert row["scope"]==t["scope"] and row["group"]==t["group"] and row["snapshot"]==SNAP
            replay(db,t,v,row)
            rows[model,key,rep,v]={**row,**grade(row)}
        print("verified",model,flush=True)
    return rows,meta

def metrics(data):
    seconds=sorted(r["seconds"] for r in data)
    wins=sum(r["success"] for r in data)
    return dict(wins=wins,values=sum(r["correct"] for r in data),
        refs=sum(r["linked"] or 0 for r in data),median=round(st.median(seconds),3),
        p95=round(seconds[math.ceil(.95*len(data))-1],3),total=round(sum(seconds),2),
        cost=round(sum(seconds)/wins,2) if wins else None,
        tokens=round(st.mean(r["tin"]+r["tout"] for r in data),1),
        calls=sum(r["calls"] for r in data),no_tools=sum(not r["calls"] for r in data),
        context_ms=round(st.mean(r["retrieval_s"] for r in data)*1000,2),
        groups={g:sum(r["success"] for r in data if r["group"]==g) for g in groups},
        absent_status=Counter(r["status"] for r in data if r["group"]=="absent"),
        errors=Counter(r["reason"] for r in data))

def bootstrap(tasks,field):
    units=sorted(set(r[field] for r in tasks))
    effects=[st.mean(r["delta"] for r in tasks if r[field]==u) for u in units]
    rng=random.Random(20261227)
    draws=sorted(100*sum(rng.choices(effects,k=6))/18 for _ in range(10000))
    return [round(draws[i],2) for i in (249,9749)]

def search_audit(db,rows):
    results=[]
    with tempfile.TemporaryDirectory() as tmp,Memory(Path(tmp)/"docs.sqlite",db.encoder) as docs:
        for s in SOURCES:
            if s["kind"]=="doc":
                docs.put(**s)
        for t in QUERIES:
            key=t["id"]
            gold={x["ref"] for x in KEYS[key]}
            ranks=db.retrieve(t["scope"],t["question"])
            assert all(rows[m,key,i,"A5"]["ranks"]==ranks for m in MODELS for i in range(1,4))
            without=docs.retrieve(t["scope"],t["question"])["hybrid"]
            for name,refs in {**ranks,"docs_only":without}.items():
                hits=len(gold.intersection(refs))
                results.append(dict(task=key,group=t["group"],method=name,expected=len(gold),
                    hits=hits,full=int(hits==len(gold)) if gold else None,top5=" ".join(refs)))
    return results

def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    paths=[ROOT/"08_results"/name for name in sys.argv[1:]]
    OUT.mkdir(exist_ok=True)
    with Memory(DB,Encoder(),True) as db:
        rows,meta=audit(db,paths)
        searches=search_audit(db,rows)
        archives={t["scope"]:db.archive(t["scope"]) for t in QUERIES}
    commits={r["commit"] for r in rows.values()}
    assert len(commits)==1 and set(KEYS)=={t["id"] for t in QUERIES}
    result=dict(commit=commits.pop(),snapshot=SNAP,answers=digest(BENCH/"answers.json"),servers=meta,
                metrics={},paired={},search={})
    for name in ("lexical","dense","hybrid","docs_only"):
        sub=[s for s in searches if s["method"]==name and s["expected"]]
        result["search"][name]=dict(full=sum(s["full"] for s in sub),hits=sum(s["hits"] for s in sub),
            groups={g:sum(s["full"] for s in sub if s["group"]==g) for g in groups if g!="absent"})
    tasks=[]
    pairs=[]
    for m in MODELS:
        for v in VARIANTS:
            result["metrics"][m+v]=metrics([r for r in rows.values() if r["model"]==m and r["variant"]==v])
        changes=Counter()
        for t in QUERIES:
            key=t["id"]
            scores={v:sum(rows[m,key,i,v]["success"] for i in range(1,4)) for v in VARIANTS}
            tasks.append(dict(model=m,task=key,scope=t["scope"],group=t["group"],**scores,delta=scores["A5"]-scores["A4"]))
            for i in range(1,4):
                a,b=[rows[m,key,i,v] for v in VARIANTS]
                changes[b["success"]-a["success"]]+=1
                def brief(r):
                    return dict(answer=r["text"],reason=r["reason"],status=r["status"],seconds=round(r["seconds"],2),
                                visible=r["visible"],tools=[e["call"] for e in r["trace"] if "call" in e])
                pairs.append(dict(model=m,id=key,rep=i,a=brief(a),b=brief(b),hits=b["ranks"]["hybrid"]))
        sub=[x for x in tasks if x["model"]==m]
        result["paired"][m]=dict(gains=changes[1],losses=changes[-1],scope=bootstrap(sub,"scope"),group=bootstrap(sub,"group"))
    fields="id model task group scope repeat seed variant success correct linked reason status seconds retrieval_s tin tout calls text".split()
    export("runs.csv",[{k:r[k] for k in fields} for r in rows.values()])
    export("tasks.csv",tasks)
    export("retrieval.csv",searches)
    (OUT/"metrics.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n","utf8")
    payload=json.dumps(dict(pairs=pairs,questions=QUERIES,keys=KEYS,archives=archives),ensure_ascii=False).replace("<","\\u003c")
    html=Path(__file__).with_name("view7.html").read_text("utf-8-sig").replace("/*PAYLOAD*/",payload)
    (OUT/"compare.html").write_text(html,"utf8")

if __name__=="__main__":
    main()
