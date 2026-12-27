"""Stage 4 paired local experiment. No access to answer keys in inference."""
import argparse
import hashlib
import json
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import local
ROOT = local.ROOT
sys.path.insert(0,str(ROOT/"05_agent"))
import pilot

TASK_FILE=ROOT/"06_benchmark/dev20.json"
TASKS=json.loads(TASK_FILE.read_text("utf8"))

def schedule():
    for rep in range(1,4):
        tasks=TASKS.copy()
        random.Random(1729+rep).shuffle(tasks)
        for i,t in enumerate(tasks):
            for variant in (["A1","A2"] if (i+rep)%2 else ["A2","A1"]):
                yield rep,t,variant

def experiment(base,out,samples,elapsed):
    commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    if args.smoke:
        for v in ("A1","A2"):
            payload=dict(messages=[dict(role="user",content="Ответь одним словом Привет без скобок и без JSON")],
                         model="local",max_tokens=120,temperature=0,cache_prompt=False)
            if v=="A2":
                payload["response_format"]=pilot.FORMAT
            raw=local.request(base+"/v1/chat/completions",payload)["choices"][0]["message"]["content"]
            print("format control",v,raw[:120])
            if v=="A2":
                pilot.decode(raw,v)
    with (out/"runs.jsonl").open("x",encoding="utf8") as dest:
        for n,(rep,t,v) in enumerate(schedule(),1):
            if args.smoke and n>2:
                break
            seed=20261227+rep
            def generate(messages,variant,limit,timeout):
                payload=dict(messages=messages,model="local",temperature=0.2,seed=seed,
                             max_tokens=limit,cache_prompt=False)
                if variant=="A2":
                    payload["response_format"]=pilot.FORMAT
                return local.request(base+"/v1/chat/completions",payload,timeout=timeout)
            begin=elapsed()
            stamp=datetime.now(timezone.utc).isoformat()
            row=pilot.execute(t,v,generate,time.monotonic)
            row.update(id=f"{args.model}_{t['id']}_{v}_{rep}",model=args.model,task=t["id"],
                       group=t["group"],variant=v,repeat=rep,seed=seed,utc=stamp,
                       start=begin,end=elapsed(),commit=commit,
                       snapshot=hashlib.sha256(TASK_FILE.read_bytes()).hexdigest())
            print(json.dumps(row,ensure_ascii=False),file=dest,flush=True)
            print(n,row["id"],row["status"],round(row["seconds"],2),flush=True)
            if args.smoke:
                print(row["trace"][0]["raw"][:200])
                if v=="A2":
                    assert row["status"]!="INVALID"

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("model",choices=local.MODELS)
    parser.add_argument("--smoke",action="store_true")
    args=parser.parse_args()
    args.serve=False
    args.context=4096
    args.reserve=256
    args.auto_load=False
    args.cpu_moe=0
    local.run(args,experiment)
