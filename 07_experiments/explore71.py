"""Post-hoc fallback audit. Never use reference keys to choose a branch."""
import sys
import json
from collections import Counter
from analyze71 import OUT,exp,judge
from citation_guard import guard

report={}
meta=json.loads((OUT/"metrics.json").read_text("utf8"))
tasks={t["id"]:t for t in exp.QUERIES}
with exp.Memory(exp.DB,None,True) as db:
    for m,info in meta["models"].items():
        counts=Counter()
        log=exp.ROOT/"08_results"/info["folder"]/"runs71.jsonl"
        for line in log.read_text("utf8").splitlines():
            row=json.loads(line)
            t=tasks[row["task"]]
            g=row["guard"]
            if g["action"]=="unsupported_query":
                counts["fallback"]+=1
                g={**row,**guard(db.archive(t["scope"]),t["question"],row)}
                counts["fallback_success"]+=judge(t,g)
            counts["total_success"]+=judge(t,g)
        report[m]=dict(counts)
    # Construct one wrong-field answer from each archive, with a genuine current citation.
    passed=initial=0
    for t in tasks.values():
        if t["group"]!="free":
            continue
        archive=db.archive(t["scope"])
        obj=t["question"].split("«")[1].split("»")[0]
        ref,value=next((k,v.split("|")[-1].strip()) for k,v in archive.items() if v.startswith(obj+" | маршрут |"))
        base=dict(status="finish",output={},text=f"{value} [{ref}]",visible=[ref])
        initial+=guard(archive,t["question"],base,check_field=False)["action"]=="matched"
        passed+=guard(archive,t["question"],base)["action"]=="matched"
    report["initial_wrong_field_accepted_out_of_8"]=initial
    report["wrong_field_accepted_out_of_8"]=passed
print(report)
(OUT/"exploratory.json").write_text(json.dumps(report,indent=2)+"\n","utf8")
