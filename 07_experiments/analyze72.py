"""Holdout audit. No generation and no modifications of the frozen guards."""
import json
import sys
import csv
from pathlib import Path
from collections import Counter
import stage72 as exp
from analyze7 import replay,MODELS,digest
from citation_guard import guard
import grade7

OUT=Path(__file__).parent/"pilot72"
def main(paths):
    assert __debug__
    OUT.mkdir(exist_ok=True)
    keys=json.loads((exp.BENCH/"answers.json").read_text("utf8"))
    grade7.KEYS=keys
    assert set(keys)=={t["id"] for t in exp.QUERIES}
    runs=[]
    summary={}
    with exp.Memory(exp.DB,exp.Encoder(),True) as db:
        for m,name in zip(MODELS,paths,strict=True):
            path=exp.ROOT/"08_results"/name
            src=path/"runs72.jsonl"
            server=json.loads((path/"results.json").read_text("utf8"))
            assert server["completed"] and server["model"]==m
            data=[json.loads(x) for x in src.read_text("utf8").splitlines()]
            assert len(data)==180
            for (i,t,v),r in zip(exp.schedule(),data,strict=True):
                k=t["id"]
                assert r["id"]==f"{m}_{k}_A5_{i}" and r["snapshot"]==exp.SNAP and r["task"]==k
                assert r["commit"].startswith("d79530d") or r["commit"]==data[0]["commit"]
                assert r["seed"]==20261227+i and r["group"]==t["group"] and r["scope"]==t["scope"]
                replay(db,t,v,r)
                archive=db.archive(t["scope"])
                g=exp.evidence.verify(archive,t["question"],r)
                assert all(g[f]==r["guard"][f] for f in ("action","text","status","evidence"))
                checked={**g,"visible":g["evidence"],"output":r["output"]}
                flex={**r,**guard(archive,t["question"],r)} if g["action"]=="unsupported_query" else checked
                row=dict(id=r["id"],model=m,task=k,group=t["group"],rep=i,positive=int(bool(keys[k])),
                         question=t["question"],expected=" / ".join(f"{x['value']} [{x['ref']}]" for x in keys[k]) or "НЕТ ДАННЫХ")
                for label,result in (("base",r),("strict",checked),("flex",flex)):
                    ok=grade7.grade(dict(result,task=k))["success"]
                    kind="pass" if ok else result["status"] if result["status"]!="finish" else (
                         "refusal" if grade7.norm(result["text"])=="нет данных" else "wrong")
                    row.update({label:ok,label+"_kind":kind,label+"_text":result["text"]})
                runs.append(row)
            info=dict(folder=name,server=server,commit=data[0]["commit"],sha=digest(src),snapshot=exp.SNAP)
            subset=runs[-180:]
            for label in ("base","strict","flex"):
                info[label]=dict(wins=sum(r[label] for r in subset),
                    outcomes=Counter(r[label+"_kind"] for r in subset),
                    positive=sum(r[label] for r in subset if r["positive"]),
                    negative=sum(r[label] for r in subset if not r["positive"]),
                    groups={g:sum(r[label] for r in subset if r["group"]==g) for g in sorted(set(r["group"] for r in subset))})
                print(m,label,info[label],flush=True)
            summary[m]=info
    assert len({s["commit"] for s in summary.values()})==1
    with (OUT/"pairs.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(runs[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(runs)
    (OUT/"metrics.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False)+"\n","utf8")

if __name__=="__main__":
    main(sys.argv[1:])
