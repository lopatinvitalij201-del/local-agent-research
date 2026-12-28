"""Physical cold queues with a single resident llama.cpp process."""
import json,sys,hashlib,time,random,subprocess
from dataclasses import asdict
from types import SimpleNamespace
from datetime import datetime,timezone
import local
ROOT=local.ROOT
sys.path.insert(0,str(ROOT/"05_agent"))
import router81
from stage8 import run
from memory7 import Memory,Encoder
BENCH=ROOT/"06_benchmark/queue81"
DB=ROOT/"08_results/queue81.sqlite"
TASKS=json.loads((BENCH/"queries.json").read_text("utf8"))
SNAP=hashlib.sha256((BENCH/"queries.json").read_bytes()+(BENCH/"sources.json").read_bytes()).hexdigest()
POLICIES=["L0+8B","A6","A6.1"]
ORDER=[[0,1,2],[1,2,0],[2,0,1]]
now=time.monotonic
def ingest():
    if DB.exists(): raise FileExistsError(DB)
    tmp=DB.with_suffix(".build")
    if tmp.exists(): raise FileExistsError(tmp)
    with Memory(tmp,Encoder()) as db:
        for rec in json.loads((BENCH/"sources.json").read_text("utf8")):
            db.put(**rec)
    tmp.rename(DB)

def queue(rep):
    rng=random.Random(8100+rep)
    groups=[["read","lookup"],["save","join","choice"],["dual","mixed","hours"]]
    if rep==2:groups.reverse()
    streams=[[t for t in TASKS if t["group"] in group] for group in groups]
    for stream in streams:rng.shuffle(stream)
    inserts=[t for t in TASKS if t["group"] in ("literal","missing","pair","conflict")]
    rng.shuffle(inserts)
    seq=[t for i in range(rep) for stream in streams
         for t in stream[i*len(stream)//rep:(i+1)*len(stream)//rep]]
    for i,t in enumerate(seq):
        if not i%2:yield inserts[i//2]
        yield t

if __name__=="__main__":
    if sys.argv[1]=="index":
        ingest()
    elif sys.argv[1]=="run":
        rev=subprocess.check_output(["git","rev-parse","HEAD"],text=True,cwd=ROOT).strip()
        folder=ROOT/"08_results"/("queue81_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
        if len(sys.argv)>2:folder=ROOT/"08_results"/sys.argv[2]
        print(folder,flush=True)
        folder.mkdir(exist_ok=True)
        meta=folder/"meta.json"
        if not meta.exists():
            meta.write_text(json.dumps(dict(commit=rev,snapshot=SNAP,utc=datetime.now(timezone.utc).isoformat())),"utf8")
        saved=json.loads(meta.read_text("utf8"))
        assert saved["commit"]==rev and saved["snapshot"]==SNAP
        with Memory(DB,Encoder(),True) as db:
            for rep,order in enumerate(ORDER,1):
                for idx in order:
                    pol=POLICIES[idx]
                    if not (folder/f"{rep}_{pol}.json").exists():
                        run(db,rep,pol,folder,requests=queue(rep),planner=router81.plan if pol=="A6.1" else None)
    else:raise ValueError("index / run")
