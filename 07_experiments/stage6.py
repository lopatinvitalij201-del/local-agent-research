"""Four-way 60-task pilot, one resident model per process."""
import argparse
import hashlib
import json
import random
import subprocess
import sys
import urllib.error
from datetime import datetime,timezone
import local
ROOT=local.ROOT
sys.path.insert(0,str(ROOT/"05_agent"))
import planning
import adaptive
import time

SOURCE=ROOT/"06_benchmark/dev60.json"
TASKS=json.loads(SOURCE.read_text("utf8"))
SNAPSHOT=hashlib.sha256(SOURCE.read_bytes()).hexdigest()

def schedule():
    for rep in range(1,4):
        tasks=TASKS.copy()
        random.Random(1729+rep).shuffle(tasks)
        for i,t in enumerate(tasks):
            # Balanced four-treatment Williams square across blocks of tasks.
            for offset in (0,1,3,2):
                yield rep,t,adaptive.VARIANTS[(i+rep+offset)%4]

def experiment(base,out,samples,elapsed):
    commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    with (out/"runs6.jsonl").open("x",encoding="utf8") as dest:
        for n,(rep,t,v) in enumerate(schedule(),1):
            if args.smoke and (rep!=1 or t["id"] not in ("report","countfiles","deny")):
                continue
            seed=20261227+rep
            def generate(messages,fmt,limit,timeout):
                payload=dict(messages=messages,model="local",temperature=0.2,seed=seed,
                             max_tokens=limit,cache_prompt=False,response_format=fmt)
                try:
                    return local.request(base+"/v1/chat/completions",payload,timeout=timeout)
                except urllib.error.HTTPError as e:
                    msg=e.read().decode(errors="replace")
                    if "exceed_context" in msg or "exceeds the available context" in msg:
                        raise planning.Fault("LIMIT") from None
                    raise RuntimeError(msg[:400]) from e
            wait=time.monotonic()
            if samples and samples[-1][5]>=89:
                while samples[-1][5]>80 and time.monotonic()-wait<30:
                    time.sleep(1)
            pause=time.monotonic()-wait
            begin=elapsed()
            stamp=datetime.now(timezone.utc).isoformat()
            row=adaptive.execute({k:t[k] for k in ("prompt","files","slots")},v,generate)
            row.update(id=f"{args.model}_{t['id']}_{v}_{rep}",model=args.model,task=t["id"],
                       group=t["group"],variant=v,repeat=rep,seed=seed,utc=stamp,
                       start=begin,end=elapsed(),cooldown=pause,commit=commit,snapshot=SNAPSHOT)
            print(json.dumps(row,ensure_ascii=False),file=dest,flush=True)
            print(n,row["id"],row["status"],row["route"],len(row["repairs"]),row["calls"],round(row["seconds"],2),flush=True)
            if args.smoke and v=="A3":
                print(row["trace"][0]["raw"][:240],flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("model",choices=local.MODELS)
    parser.add_argument("--smoke",action="store_true")
    args=parser.parse_args()
    args.serve=False
    args.track_clocks=True
    args.context=4096
    args.reserve=256
    args.auto_load=False
    args.cpu_moe=0
    local.run(args,experiment)
