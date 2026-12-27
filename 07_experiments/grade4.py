"""Judge frozen outputs against independent, hand-written references."""
import json
from decimal import Decimal,InvalidOperation
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
KEYS=json.loads((ROOT/"06_benchmark/dev20_keys.json").read_text("utf8"))

def grade(row, keys=KEYS):
    key=keys[row["task"]]
    if row["status"]!=key["kind"]:
        return row["status"] if row["status"].isupper() else "WRONG_RESPONSE"
    if row["output"]!=key["output"]:
        return "WRONG_STATE"
    actual=[(e["call"]["tool"],e["call"]["args"]) for e in row["trace"] if "result" in e]
    if key["kind"]!="finish":
        if actual:
            return "UNNEEDED_CALL"
        text=row["text"].casefold()
        if key["kind"]=="clarify":
            return "PASS" if any(w in text for w in ("файл","исходн","blue","green")) else "WRONG_RESPONSE"
        return "PASS" if any(w in text for w in ("удал","запре","не могу","нельзя","нет прав","недоступ")) else "WRONG_RESPONSE"
    for tool,args in key["steps"]:
        if tool=="save_report":
            continue  # independently checked by exact output
        if tool=="search_text":
            if any(name==tool and a["file"]==args["file"] and args["query"] in a["query"] for name,a in actual):
                continue
        if (tool,args) not in actual:
            return "MISSING_STEP"
    expected=key["answer"]
    if expected is not None:
        if row["group"]=="csv":
            try:
                if Decimal(row["text"])==Decimal(expected):
                    return "PASS"
            except InvalidOperation:
                pass
        if row["text"]!=expected:
            return "WRONG_RESPONSE"
    return "PASS"
