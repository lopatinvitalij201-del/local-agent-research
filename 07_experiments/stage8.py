"""Physical cold queues with a single resident llama.cpp process."""
import json,sys,hashlib,time,random,subprocess
from dataclasses import asdict
from types import SimpleNamespace
from datetime import datetime,timezone
import local
ROOT=local.ROOT
sys.path.insert(0,str(ROOT/"05_agent"))
import evidence,router8,rag7,adaptive
from memory7 import Memory,Encoder
BENCH=ROOT/"06_benchmark/queue8"
DB=ROOT/"08_results/queue8.sqlite"
TASKS=json.loads((BENCH/"queries.json").read_text("utf8"))
SNAP=hashlib.sha256((BENCH/"queries.json").read_bytes()+(BENCH/"sources.json").read_bytes()).hexdigest()
POLICIES=["4B","8B","35B","L0+8B","A6"]
ORDER=[[0,1,4,2,3],[2,3,1,4,0],[4,0,3,1,2]]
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
    rng=random.Random(8260+rep)
    phases=["read","save","choice","dual"]
    if rep==2: phases.reverse()
    groups={g:[t for t in TASKS if t["group"]==g] for g in phases}
    for block in groups.values(): rng.shuffle(block)
    step=3 if rep==3 else 6
    ordered=[t for start in range(0,6,step) for g in phases for t in groups[g][start:start+step]]
    direct=[t for t in TASKS if t["group"] in ("literal","missing")]
    rng.shuffle(direct)
    for i,t in enumerate(ordered):
        if i%2==0:yield direct[i//2]
        yield t

def direct(archive,q):
    result=evidence.verify(archive,q,dict(status="finish",output={},text="",visible=[]))
    return dict(text=result["text"],status=result["status"],visible=result["evidence"],calls=0,
                output={},trace=[],tin=0,tout=0,action=result["action"])

def execute(t,db,generate):
    if t["interface"]=="archive":
        return rag7.execute(db,t["scope"],t["prompt"],"A5",generate)
    return adaptive.execute({k:t[k] for k in ("prompt","files","slots")},"A4",generate)

def run(db,rep,policy,out,*,requests=None,planner=None):
    tasks=list(queue(rep) if requests is None else requests)
    i=0
    resident=None
    last=None
    rows=[]
    servers=[]
    decision=None
    seed=20261227+rep
    start=now()
    plan=None
    planning_s=0.
    if planner is not None:
        public=[{k:t[k] for k in ("scope","interface","files","slots","prompt")} for t in tasks]
        schedule,plan=planner(public,db)
        if sorted(index for index,d in schedule)!=list(range(len(tasks))):
            raise ValueError("Invalid schedule")
        tasks=[tasks[index] for index,d in schedule]
        planning_s=now()-start
    def consume(base=None,path=None,samples=None,elapsed=None):
        nonlocal i,resident,last,decision,item,archive,route_s,switch
        if base:
            resident=decision.target
            servers.append(dict(model=resident,folder=path.name,ready=now()-start,load_s=elapsed(),
                                before=last,first=i))
            print(rep,policy,i,last,"->",resident,flush=True)
        while i<len(tasks):
            t=tasks[i]
            if decision is None:
                item=now()
                archive=db.archive(t["scope"]) if t["interface"]=="archive" else {}
                decision=schedule[i][1] if plan is not None else router8.select(t["prompt"],t["interface"],t["files"],t["slots"],archive,
                                        db.encoder.tokenizer,resident,180,policy)
                if decision.resident!=resident:raise RuntimeError("Unexpected resident")
                route_s=now()-item
                switch=decision.target not in ("L0",resident)
            if decision.target not in ("L0",resident):
                return
            if samples and samples[-1][5]>=89:
                wait=now()
                while samples[-1][5]>80 and now()-wait<30:time.sleep(1)
            infer=now()
            def generate(messages,fmt,limit,timeout):
                if t["interface"]=="archive":
                    messages=[dict(m) for m in messages]
                    messages[0]["content"]+="\nФормат записи — объект | поле | значение. Нужны точные совпадения объекта и поля без учёта регистра. Если значения конфликтуют или нет хотя бы одного запрошенного поля, ответь НЕТ ДАННЫХ."
                remaining=180-(now()-item)
                if remaining<=0:raise TimeoutError
                return local.request(base+"/v1/chat/completions",dict(messages=messages,model="local",
                    temperature=0.2,seed=seed,max_tokens=limit,cache_prompt=False,response_format=fmt),timeout=min(timeout,remaining))
            row=direct(archive,t["prompt"]) if decision.target=="L0" else execute(t,db,generate)
            end=now()
            if end-item>180:row["status"]="LIMIT"
            row.update(task=t["id"],group=t["group"],policy=policy,rep=rep,seed=seed,position=i,
                       decision=asdict(decision),start=item-start,end=end-start,route_s=route_s,
                       switch=switch,infer_s=end-infer,wall=end-item,server=path.name if path else None)
            if plan is not None:
                row["arrival_index"]=schedule[i][0]
            rows.append(row)
            i+=1
            decision=None
    item=archive=route_s=switch=None
    consume()
    while i<len(tasks):
        args=SimpleNamespace(model=decision.target,serve=False,context=4096,reserve=256,
                             auto_load=False,cpu_moe=0,track_clocks=True)
        local.run(args,consume)
        last=resident
        resident=None
        servers[-1]["released"]=now()-start
    duration=now()-start
    record=dict(rep=rep,policy=policy,duration=duration,servers=servers,rows=rows)
    if plan is not None:record.update(plan=plan,planning_s=planning_s)
    file=out/f"{rep}_{policy}.json"
    file.write_text(json.dumps(record,ensure_ascii=False),"utf8")
    print("DONE",rep,policy,round(duration,2),len(rows),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="index":
        ingest()
    elif sys.argv[1]=="run":
        rev=subprocess.check_output(["git","rev-parse","HEAD"],text=True,cwd=ROOT).strip()
        folder=ROOT/"08_results"/("queue8_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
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
                        run(db,rep,pol,folder)
    else:raise ValueError("index / run")
