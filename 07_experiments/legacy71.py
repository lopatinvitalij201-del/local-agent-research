"""Exploratory transfer check. Reuse historical A5 outputs without sampling again."""
from pathlib import Path
from collections import Counter
import csv
import json
from stage7 import ROOT,QUERIES,DB,Memory
from grade7 import grade,KEYS,norm
from citation_guard import guard

pilot=Path(__file__).parent/"pilot7"
out=pilot.with_name("pilot71")
out.mkdir(exist_ok=True)
meta=json.loads((pilot/"metrics.json").read_text("utf8"))
questions={t["id"]:t["question"] for t in QUERIES}
results=[]
with Memory(DB,None,True) as db:
    for model,info in meta["servers"].items():
        summary=Counter()
        for line in (ROOT/"08_results"/info["folder"]/"runs7.jsonl").read_text("utf8").splitlines():
            r=json.loads(line)
            if r["variant"]!="A5":
                continue
            k=r["task"]
            updated=guard(db.archive(r["scope"]),questions[k],r)
            before=grade(r)["success"]
            after=grade({**r,**updated})["success"]
            pos=bool(KEYS[k])
            wrong=updated["status"]=="finish" and not after and norm(updated["text"])!="нет данных"
            summary["before"]+=before
            summary["after"]+=after
            summary["lost"]+=before>after
            summary["false_positive" if pos else "false_absent"]+=wrong
            summary["clarify_pos" if pos else "clarify_neg"]+=updated["status"]=="clarify"
            summary[updated["action"]]+=1
            results.append(dict(model=model,id=r["id"],before=before,after=after,positive=int(pos),
                                answer=r["text"],**updated))
        print(model,summary)
assert len(results)==324
with (out/"legacy.csv").open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(results[0]),lineterminator="\n")
    w.writeheader()
    w.writerows(results)
