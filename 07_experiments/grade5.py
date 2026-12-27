"""Retain all dev20 scoring rules and add linked sequence checks."""
import json
from grade4 import ROOT
import grade4

KEYS=json.loads((ROOT/"06_benchmark/dev60_keys.json").read_text("utf8"))
FAMILIES=json.loads((ROOT/"06_benchmark/families60.json").read_text("utf8"))

def grade(row):
    verdict=grade4.grade(row,KEYS)
    if verdict=="PASS" and FAMILIES[row["task"]]=="chain":
        calls=[e["call"]["args"]["file"] for e in row["trace"] if "result" in e and e["call"]["tool"]=="read_text"]
        required=[args["file"] for _,args in KEYS[row["task"]]["steps"]]
        if list(dict.fromkeys(calls))!=required:
            return "ORDER"
    return verdict
