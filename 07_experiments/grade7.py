"""Reference judge runs outside the model server and has no generation hooks."""
import json
import re
from pathlib import Path
KEYS=json.loads((Path(__file__).resolve().parents[1]/"06_benchmark/memory7/answers.json").read_text("utf8"))
REF=re.compile(r"\[([a-z][a-z0-9_]*@[1-9]\d*:[1-9]\d*)\]")

def norm(value):
    return " ".join(value.strip(" .\n\t").casefold().split())

def grade(row):
    gold=KEYS[row["task"]]
    text=row["text"].strip().rstrip(".")
    answer=[norm(v["value"]) for v in gold]
    refs=[v["ref"] for v in gold]
    pieces=text.split("/")
    values=[norm(REF.sub("",p)) for p in pieces]
    got=[REF.findall(p) for p in pieces]
    done=row["status"]=="finish" and not row["output"]
    if not gold:
        ok=done and norm(text)=="нет данных"
        return dict(success=int(ok),correct=int(ok),linked=None,reason="PASS" if ok else "ABSENCE")
    correct=done and answer==values
    linked=done and got==[[r] for r in refs] and set(refs)<=set(row["visible"])
    reason="PASS" if correct and linked else ("REFERENCE" if correct else "VALUE")
    if not done:
        reason=row["status"]
    return dict(success=int(correct and linked),correct=int(correct),linked=int(linked),reason=reason)
