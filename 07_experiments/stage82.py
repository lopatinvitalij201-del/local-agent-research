"""Clock-driven release and live inference with one resident llama.cpp process."""
import argparse,json,random,subprocess,time,hashlib
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from dataclasses import asdict
from datetime import datetime,timezone
from stage81 import ROOT,DB,TASKS,SNAP,Memory,Encoder
import local,router8,router82
from stage8 import execute,direct

POLICIES=("L0+8B","A6.1","A6.2")
SIZES=(1,5,10,20,50,100)
TASK={t["id"]:t for t in TASKS}
def stream(n,rate,share,seed,bursty=False):
    """Paired, stratified requests. Without replacement for the first 72 jobs."""
    rng=random.Random(seed)
    bins=defaultdict(list)
    for t in TASKS:bins[t["group"]].append(t["id"])
    for b in bins.values():rng.shuffle(b)
    ids=[]
    while len(ids)<n:
        types=sorted(bins)
        rng.shuffle(types)
        for g in types:
            if not bins[g]:
                bins[g]=[t["id"] for t in TASKS if t["group"]==g]
                rng.shuffle(bins[g])
            ids.append(bins[g].pop())
    urg=list(range(n))
    rng.shuffle(urg)
    urgent=set(urg[:round(n*share)])
    specs=[]
    for i,k in enumerate(ids[:n]):
        when=(10*(i//10)+.1*(i%10))/rate if bursty else i/rate
        specs.append(dict(seq=i,task=k,arrival=when,urgent=i in urgent,max_wait=20. if i in urgent else 180.))
    return specs

def route(db,t):
    a=db.archive(t["scope"]) if t["interface"]=="archive" else {}
    return router8.select(t["prompt"],t["interface"],t["files"],t["slots"],a,db.encoder.tokenizer).target

def job(s,preferred):
    return router82.Job(s["seq"],s["arrival"],s["urgent"],s["max_wait"],preferred)

def live(db,specs,policy,seed,task_map=TASK,*,picker_factory=router82.Dispatcher,emit=None,receive=None):
    picker=picker_factory(policy)
    rows=[]
    servers=[]
    pending=[]
    active=None
    cursor=0
    current=None
    origin=time.monotonic()
    closed=receive is None
    if not closed and (specs or task_map is TASK):
        raise ValueError("Live input requires a fresh buffer and private task map")
    def elapsed():return time.monotonic()-origin
    def consume(base=None,path=None,samples=None,server_clock=None):
        nonlocal active,cursor,current,closed
        if base:
            active=current["target"]
            servers.append(dict(model=active,folder=path.name,ready=elapsed(),load=server_clock(),
                                seq=current["seq"],before=current["resident"]))
            print("ready",active,current["seq"],round(elapsed(),2),flush=True)
        while not closed or len(rows)<len(specs):
            if current is None:
                if not closed:
                    closed=receive(origin,specs,task_map,not pending and cursor==len(specs))
                    if closed and cursor==len(specs) and not pending:
                        return
                if not pending and cursor<len(specs):
                    delay=specs[cursor]["arrival"]-elapsed()
                    if delay>0:time.sleep(delay)
                while cursor<len(specs) and specs[cursor]["arrival"]<=elapsed():
                    s=specs[cursor]
                    pending.append(job(s,route(db,task_map[s["task"]])))
                    cursor+=1
                if not pending:continue
                stamp=elapsed()
                chosen,target,rule=picker.pick(pending,stamp,active)
                current=dict(**asdict(chosen),task=specs[chosen.seq]["task"],target=target,rule=rule,
                             dispatch=stamp,resident=active,admitted=cursor,depth=len(pending),
                             hard=sum(j.preferred=="35B" for j in pending))
                pending.remove(chosen)
                if target not in ("expire","L0",active):
                    return
            r=current
            t=task_map[r["task"]]
            if samples and samples[-1][5]>=89:
                pause=elapsed()
                while samples[-1][5]>80 and elapsed()-pause<30:time.sleep(.5)
            start=elapsed()
            r.update(start=start,server=path.name if path else None)
            if r["target"]=="expire" or start>=r["arrival"]+r["max_wait"]:
                r.update(status="expired",text="",output={},trace=[],tin=0,tout=0,calls=0)
            elif r["target"]=="L0":
                r.update(direct(db.archive(t["scope"]),t["prompt"]))
            else:
                assert active==r["target"]
                def generate(messages,fmt,limit,timeout):
                    if t["interface"]=="archive":
                        messages=[dict(m) for m in messages]
                        messages[0]["content"]+="\nФормат записи — объект | поле | значение. Нужны точные совпадения объекта и поля без учёта регистра. Если значения конфликтуют или нет хотя бы одного запрошенного поля, ответь НЕТ ДАННЫХ."
                    return local.request(base+"/v1/chat/completions",dict(messages=messages,model="local",
                        temperature=0.2,seed=seed,max_tokens=limit,cache_prompt=False,response_format=fmt),timeout=timeout)
                r.update(execute(t,db,generate))
            r.update(end=elapsed(),group=t["group"])
            rows.append(r)
            if emit is not None:emit(r)
            current=None
    consume()
    while not closed or len(rows)<len(specs):
        args=SimpleNamespace(model=current["target"],serve=False,context=4096,reserve=256,
                             auto_load=False,cpu_moe=0,track_clocks=True)
        local.run(args,consume)
        active=None
        servers[-1]["released"]=elapsed()
    return dict(duration=elapsed(),servers=servers,rows=rows,specs=specs,policy=policy,seed=seed)

def cases():
    for i,n in enumerate(SIZES):
        for p in POLICIES[i%3:]+POLICIES[:i%3]:
            yield n,p,2.,.2,82000+n,False

def series(folder,cases_fn=cases,*,regen=stream,picker_factory=router82.Dispatcher):
    folder.mkdir(exist_ok=True)
    print(folder,flush=True)
    version=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    meta=folder/"meta.json"
    if not meta.exists():
        meta.write_text(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),commit=version,snapshot=SNAP)),"utf8")
    saved=json.loads(meta.read_text("utf8"))
    assert saved["commit"]==version and saved["snapshot"]==SNAP
    with Memory(DB,Encoder(),True) as db:
        for n,p,rate,share,seed,burst in cases_fn():
            f=folder/f"{seed}_{p}.json"
            if f.exists():continue
            specs=regen(n,rate,share,seed,burst)
            rec=live(db,specs,p,20261228+seed%3,picker_factory=picker_factory)
            rec.update(rate=rate,share=share,burst=burst,stream_seed=seed)
            tmp=f.with_suffix(".tmp")
            tmp.write_text(json.dumps(rec,ensure_ascii=False),"utf8")
            tmp.replace(f)
            print("DONE",p,n,round(rec["duration"],2),len(rec["servers"]),
                  sum(x["status"]=="expired" for x in rec["rows"]),flush=True)

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("name",nargs="?",default="online82_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
    series(ROOT/"08_results"/ap.parse_args().name)
