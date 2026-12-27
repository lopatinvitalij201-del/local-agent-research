"""Offline trace replay without model calls. No reads or writes to live task data."""
import json
from pathlib import Path
import sys
import time
from collections import Counter

from stage4 import TASKS, schedule, pilot
from analyze4 import collect, ci
from grade4 import grade

def audit(path):
    rows,meta=collect(path)
    samples=json.loads((path/"samples.json").read_text("utf8"))
    assert all(b[0]>a[0] for a,b in zip(samples,samples[1:]))
    counts=Counter()
    for row,(rep,t,v) in zip(rows,schedule(),strict=True):
        assert (row["repeat"],row["task"],row["variant"])==(rep,t["id"],v)
        assert row["seed"]==20261227+rep
        assert row["seconds"]<=180 and row["calls"]<=32 and row["tout"]<=4096
        assert row["trace"] and row["trace"][-1]["at"]<=row["seconds"]
        assert row["start"]<row["end"]
        stream=iter(row["trace"])
        def generate(messages,variant,limit,timeout):
            event=next(stream)
            assert variant==v and event["usage"]["completion_tokens"]<=limit
            assert event["usage"]["total_tokens"]<=4096
            return dict(usage=event["usage"],choices=[dict(message=dict(content=event["raw"]),
                                                         finish_reason=event["stop"])])
        replay=pilot.execute(t,v,generate,time.monotonic)
        assert next(stream,None) is None
        for field in ("output","calls","status","tin","tout","text"):
            assert row[field]==replay[field],(row["id"],field)
        for original,copy in zip(row["trace"],replay["trace"],strict=True):
            assert original.get("result")==copy.get("result")
            assert original.get("call")==copy.get("call")
        assert grade(dict(replay,task=t["id"],group=t["group"]))==row["reason"]
        counts[v]+=1
    print(meta["model"],counts,len(samples),"samples, replay OK")

if __name__=="__main__":
    assert ci({"example":1},[["example"]])==[100,100]
    assert ci({"a":0,"b":1},[["a"],["b"]])==[0,100]
    for arg in sys.argv[1:]:
        audit(Path(arg))
