"""Separate ingestion and read-only inference processes for the memory pilot."""
import argparse
import hashlib
import json
import random
import time
import subprocess
import sys
import urllib.error
from datetime import datetime,timezone
from pathlib import Path
import local

ROOT=local.ROOT
sys.path.insert(0,str(ROOT/"05_agent"))
import rag7, evidence
from memory7 import Memory, Encoder
BENCH=ROOT/"06_benchmark/memory71"
DB=ROOT/"08_results/memory71.sqlite"
QUERIES=json.loads((BENCH/"queries.json").read_text("utf8"))
SOURCES=json.loads((BENCH/"sources.json").read_text("utf8"))
SNAP=hashlib.sha256((BENCH/"sources.json").read_bytes()+(BENCH/"queries.json").read_bytes()).hexdigest()

def ingest():
    if DB.exists():
        raise FileExistsError("Use the existing frozen pilot snapshot or a new path")
    encoder=Encoder()
    tmp=DB.with_suffix(".sqlite.build")
    if tmp.exists():
        raise FileExistsError(tmp)
    begin=time.monotonic()
    with Memory(tmp,encoder) as db:
        for rec in SOURCES:
            db.put(**rec)
        print(len(SOURCES),"revisions indexed in",round(time.monotonic()-begin,3),"s")
    tmp.rename(DB)

def schedule():
    for rep in range(1,4):
        tasks=QUERIES.copy()
        random.Random(711+rep).shuffle(tasks)
        for i,t in enumerate(tasks):
            yield rep,t,"A5"

def experiment(base,out,samples,elapsed):
    commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    with Memory(DB,encoder,True) as memory,(out/"runs71.jsonl").open("x",encoding="utf8") as f:
        for n,(rep,t,v) in enumerate(schedule(),1):
            if args.smoke and t["id"] not in ("unit1_pair","unit2_updated") or args.smoke and rep>1:
                continue
            seed=20261227+rep
            def generate(messages,fmt,limit,timeout):
                messages=[dict(m) for m in messages]
                messages[0]["content"]+="\nФормат записи — объект | поле | значение. Нужны точные совпадения объекта и поля без учёта регистра. Если значения конфликтуют или нет хотя бы одного запрошенного поля, ответь НЕТ ДАННЫХ."
                payload=dict(messages=messages,model="local",temperature=0.2,seed=seed,
                             max_tokens=limit,cache_prompt=False,response_format=fmt)
                try:
                    return local.request(base+"/v1/chat/completions",payload,timeout=timeout)
                except urllib.error.HTTPError as e:
                    msg=e.read().decode(errors="replace")
                    if "context" in msg.lower() and ("exceed" in msg.lower() or "too large" in msg.lower()):
                        raise rag7.adaptive.Fault("LIMIT") from None
                    raise RuntimeError(msg[:400]) from e
            wait=time.monotonic()
            if samples and samples[-1][5]>=89:
                while samples[-1][5]>80 and time.monotonic()-wait<30:
                    time.sleep(1)
            pause=time.monotonic()-wait
            begin=elapsed()
            stamp=datetime.now(timezone.utc).isoformat()
            row=rag7.execute(memory,t["scope"],t["question"],v,generate)
            guard_start=time.monotonic()
            row["guard"]=evidence.verify(memory.archive(t["scope"]),t["question"],row)
            row["guard"]["total_s"]=time.monotonic()-guard_start
            row.update(id=f"{args.model}_{t['id']}_{v}_{rep}",model=args.model,task=t["id"],scope=t["scope"],
                       group=t["group"],variant=v,repeat=rep,seed=seed,utc=stamp,
                       start=begin,end=elapsed(),cooldown=pause,commit=commit,snapshot=SNAP)
            print(json.dumps(row,ensure_ascii=False),file=f,flush=True)
            print(n,row["id"],row["status"],row["calls"],round(row["seconds"],2),flush=True)
            if args.smoke:
                print(row["text"][:200])
            if row["status"]=="LIMIT" and not row["trace"]:
                raise RuntimeError("Empty context at first request")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("model",choices=["index",*local.MODELS])
    parser.add_argument("--smoke",action="store_true")
    args=parser.parse_args()
    if args.model=="index":
        ingest()
    else:
        args.serve=False
        args.context=4096
        args.reserve=256
        args.auto_load=False
        args.cpu_moe=0
        args.track_clocks=True
        encoder=Encoder()
        local.run(args,experiment)
