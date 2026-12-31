"""Concurrent local CPU and GPU lanes with one llama.cpp process at a time."""
import json,queue,threading,time,sys,subprocess
from dataclasses import asdict
from types import SimpleNamespace
from datetime import datetime
from pathlib import Path
import stage82 as old
from stage82 import ROOT,DB,TASK,Memory,Encoder,local,job,route,execute,direct,router82
import router83
import pynvml as nv
import psutil

MODES=["A6.2","CPU","A6.3"]
def sensors():
    ram=psutil.virtual_memory().available/2**20
    try:
        nv.nvmlInit()
        try:temp=nv.nvmlDeviceGetTemperature(nv.nvmlDeviceGetHandleByIndex(0),nv.NVML_TEMPERATURE_GPU)
        finally:nv.nvmlShutdown()
    except nv.NVMLError:temp=None
    return temp,round(ram,1)

def generate_fn(base,t,seed):
    def generate(messages,fmt,limit,timeout):
        if t["interface"]=="archive":
            messages=[dict(m) for m in messages]
            messages[0]["content"]+="\nФормат записи — объект | поле | значение. Нужны точные совпадения объекта и поля без учёта регистра. Если значения конфликтуют или нет хотя бы одного запрошенного поля, ответь НЕТ ДАННЫХ."
        return local.request(base+"/v1/chat/completions",dict(messages=messages,model="local",
            temperature=.2,seed=seed,max_tokens=limit,cache_prompt=False,response_format=fmt),timeout=timeout)
    return generate

def expired():
    return dict(status="expired",text="",output={},trace=[],tin=0,tout=0,calls=0)

def concurrent(path,encoder,source,mode,seed,emit=None,*,adaptive_factory=router83.Adaptive,profile_startup=False,direct35=False,probe_includes_open=False):
    """source(now,halt) yields (spec, public task) only when the request arrives."""
    if mode not in ("CPU","A6.3","A6.4","A6.5","A6.6","A6.7","A6.8","A6.9"):raise ValueError(mode)
    inbox=queue.Queue()
    halt=threading.Event()
    events=[]
    servers=[]
    decisions=[]
    specs=[]
    history=[]
    pending={}
    cpu_ready=threading.Event()
    started=threading.Event()
    errors=[]
    active=None
    closed=False
    target=None
    if mode=="A6.4" and adaptive_factory is router83.Adaptive:
        from router84 import Reserved
        adaptive_factory=Reserved
    predictive=mode in ("A6.5","A6.6","A6.7","A6.8","A6.9")
    if mode=="A6.8" and adaptive_factory is router83.Adaptive:
        from router88 import Resident
        adaptive_factory=Resident
    if mode=="A6.7" and adaptive_factory is router83.Adaptive:
        from router87 import Diagnostic
        adaptive_factory=Diagnostic
    if mode=="A6.6" and adaptive_factory is router83.Adaptive:
        from router86 import Calibrated
        adaptive_factory=Calibrated
    if predictive:
        from router85 import Predictive,kind
        if adaptive_factory is router83.Adaptive:adaptive_factory=Predictive
    verified=None
    if mode=="A6.9":
        from storage89 import Verified,probe
        from router89 import StorageAware
        verified=Verified()
        if adaptive_factory is router83.Adaptive or adaptive_factory is Predictive:
            adaptive_factory=StorageAware
    policy=adaptive_factory()
    if verified:
        policy.probe=lambda i:probe(ROOT/"04_models/cache"/local.MODELS["35B"]["file"],i,include_open=probe_includes_open)
    control=router82.Dispatcher("A6.2")
    lock=threading.Lock()
    def now():return time.monotonic()-origin
    gate=policy.gate_factory(now) if mode=="A6.4" or predictive else None
    def finish(s,t,j,m,rule,stamp,start,result):
        row=dict(**asdict(j),task=s["task"],group=t["group"],target=m,rule=rule,dispatch=stamp,start=start,end=now(),**result)
        if predictive and j.seq in gate.forecasts:row["forecast"]=gate.forecasts[j.seq]
        with lock:
            events.append(row)
            if emit is not None:emit(row)

    def cpu():
        try:
            with Memory(path,encoder,True) as mem:
                cpu_ready.set()
                started.wait()
                for s,t in source(now,halt):
                    if halt.is_set():break
                    if s["seq"]!=len(specs) or s["arrival"]>now():raise ValueError("Invalid arrival")
                    specs.append(s)
                    stamp=now()
                    j=job(s,route(mem,t))
                    if j.preferred=="L0":
                        start=now()
                        reply=expired() if start>=j.deadline else direct(mem.archive(t["scope"]),t["prompt"])
                        finish(s,t,j,"L0","cpu-direct",stamp,start,reply)
                        continue
                    if mode!="CPU" and j.urgent and j.preferred=="4B":
                        start=now()
                        reply=expired() if start>=j.deadline else router83.field_read(t)
                        if reply is not None:
                            finish(s,t,j,"field","cpu-read",stamp,start,reply)
                            continue
                    if gate and not (gate.admit(j,kind(j,t)) if predictive else gate.admit(j)):
                        start=now()
                        result=expired()
                        if start<j.deadline:result["status"]="overload"
                        finish(s,t,j,"reject",gate.forecasts[j.seq]["action"] if predictive else "capacity",stamp,start,result)
                        continue
                    inbox.put((s,t,j))
        except BaseException as e:
            errors.append(e)
        finally:
            cpu_ready.set()
            inbox.put(None)

    def drain(block=False):
        nonlocal closed
        while not closed:
            try:item=inbox.get(block=block)
            except queue.Empty:return
            if item is None:
                closed=True
                if errors:raise errors[0]
                return
            s,t,j=item
            pending[j.seq]=item
            history.append((j.arrival,j.urgent))
            block=False

    def consume(base=None,folder=None,samples=None,elapsed=None):
        nonlocal active,target
        just_loaded=False
        if base:
            active=target
            rec=servers[-1]
            rec.update(ready=now(),folder=folder.name,load=elapsed())
            policy.observe_load(active,rec["ready"]-rec["begin"])
            if mode in ("A6.7","A6.8","A6.9"):
                from router87 import phases
                rec["diagnostic"]=phases(rec,servers[-2] if len(servers)>1 else None)
                rec["alert"]=policy.flag
                print("transition",active,rec["diagnostic"],"alert",policy.flag,flush=True)
            if predictive:gate.update("ready",rec["seq"],active)
            just_loaded=True
            print("ready",active,round(rec["ready"],2),flush=True)
        while True:
            drain(not pending)
            if not pending and closed:return
            if not pending:continue
            if samples and samples[-1][5]>=89:
                pause=now()
                while samples[-1][5]>80 and now()-pause<30:time.sleep(.5)
                drain()
            items=[x[2] for x in pending.values()]
            temp,free=sensors()
            stamp=now()
            if mode=="CPU":
                j,m,rule=control.pick(items,stamp,active)
            else:
                j,m,rule=policy.choose(items,stamp,active,history,temp,free)
            if just_loaded and mode=="CPU" and m!="expire":
                pinned=servers[-1]["seq"]
                if pinned in pending:
                    j,m,rule=pending[pinned][2],active,"reserved"
            if just_loaded and mode=="A6.3" and m!="expire" and any(q.urgent for q in items):
                j,m,rule=min((q for q in items if q.urgent),key=router82.priority),active,"urgent-ready"
            if just_loaded and m not in (active,"expire"):
                # Avoid a ping-pong restart without serving any job.
                matches=[q for q in items if (q.preferred=="35B" or active=="8B")]
                if matches:j,m,rule=min(matches,key=router82.priority),active,"first-ready"
            decisions.append(dict(at=stamp,seen=len(history),pending=list(pending),chosen=j.seq,
                                  target=m,resident=active,rule=rule,temp=temp,ram=free,
                                  estimates=policy.stats.copy() if mode!="CPU" else {}))
            if m not in (active,"expire"):
                target=m
                if predictive:gate.update("switch",j.seq,m)
                servers.append(dict(model=m,begin=stamp,seq=j.seq))
                return
            s,t,j=pending.pop(j.seq)
            start=now()
            if start>=j.deadline or m=="expire":
                result=expired()
            else:
                just_loaded=False
                if predictive:gate.update("start",j.seq,m)
                requests=[]
                gen=generate_fn(base,t,seed)
                def timed(*args):
                    begin=now()
                    reply=gen(*args)
                    requests.append([begin,now()])
                    return reply
                result=execute(t,db,timed)
                result.update(http=requests,service=now()-start)
                policy.observe_service(m,result["service"],j.preferred=="35B")
            if predictive:gate.update("release",j.seq,result.get("service"))
            elif gate:gate.release(j)
            finish(s,t,j,m,rule,stamp,start,result)

    with Memory(path,encoder,True) as db:
        thread=threading.Thread(target=cpu,daemon=True)
        thread.start()
        cpu_ready.wait()
        origin=time.monotonic()
        started.set()
        try:
            consume()
            while pending or not closed:
                args=SimpleNamespace(model=target,serve=False,context=4096,reserve=256,
                                     auto_load=False,cpu_moe=0,track_clocks=True)
                if direct35 and target=="35B":args.probe_loader="dio"
                rec=servers[-1]
                args.mark=lambda name:rec.__setitem__(name,now())
                rec["start"]=now()
                if verified:
                    args.verified89=verified
                    args.record89=rec
                if profile_startup:
                    from telemetry88 import Trace
                    args.trace88=Trace()
                try:
                    local.run(args,consume)
                finally:
                    if profile_startup:args.trace88.done.set()
                rec["released"]=now()
                active=None
        finally:
            halt.set()
            thread.join(2)
            if verified:verified.close()
    if errors:raise errors[0]
    assert len(events)==len(specs)
    if gate:assert not gate.live
    perf=dict(load=policy.load,cost=gate.cost) if mode in ("A6.7","A6.8","A6.9") else None
    return dict(performance=perf,admissions=gate.log if gate else [],duration=now(),servers=servers,rows=events,specs=specs,policy=mode,seed=seed,decisions=decisions)

def schedule(profile):
    if profile=="probe":
        ids=["desk1_choice","desk1_literal","hub1_lookup","desk2_missing","desk3_read","hub2_pair",
             "desk3_choice","hub2_conflict","desk4_literal","desk4_read","desk4_choice","desk5_literal"]
        return [dict(seq=i,task=k,arrival=a,urgent=i not in (0,6,10),max_wait=30. if i in (0,6,10) else 1.)
                for i,(k,a) in enumerate(zip(ids,[0,.25,.6,1.,1.5,2.,4.,5.,5.5,6.,7.,7.25]))]
    specs=old.stream(72,2 if profile=="uniform" else .9,.2,83100 if profile=="uniform" else 83101)
    # Additional independent short-deadline arrivals during processing.
    for i in range(16):
        specs.append(dict(task=["desk3_literal","hub3_pair","desk4_read","hub4_lookup"][i%4],
                          arrival=1.25+i*5,urgent=True,max_wait=1.))
    specs.sort(key=lambda s:s["arrival"])
    for i,s in enumerate(specs):s["seq"]=i
    return specs

def release(specs):
    def source(now,halt):
        for s in specs:
            while now()<s["arrival"]:
                if halt.wait(max(0,s["arrival"]-now())):return
            if halt.is_set():return
            yield s,TASK[s["task"]]
    return source

def cases():
    for i,p in enumerate(["probe","uniform","paced"]):
        for m in MODES[i:]+MODES[:i]:yield p,m,20261228+i

def run(folder):
    folder.mkdir(exist_ok=True)
    print(folder,flush=True)
    rev=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    meta=folder/"meta.json"
    if not meta.exists():meta.write_text(json.dumps(dict(commit=rev,snapshot=old.SNAP)),"utf8")
    assert json.loads(meta.read_text("utf8"))==dict(commit=rev,snapshot=old.SNAP)
    enc=Encoder()
    for p,m,seed in cases():
        path=folder/f"{p}_{m}.json"
        if path.exists():continue
        specs=schedule(p)
        begin=time.monotonic()
        while True:
            temp,ram=sensors()
            if temp is None or temp<=60 or time.monotonic()-begin>=90:break
            time.sleep(2)
        print("START",p,m,temp,ram,flush=True)
        if m=="A6.2":
            with Memory(DB,enc,True) as db:doc=old.live(db,specs,m,seed)
        else:doc=concurrent(DB,enc,release(specs),m,seed)
        doc.update(profile=p,start_temp=temp,free_ram=ram)
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc,ensure_ascii=False),"utf8")
        tmp.replace(path)
        print("DONE",p,m,len(doc["rows"]),round(doc["duration"],2),[r["model"] for r in doc["servers"]],flush=True)
if __name__=="__main__":
    run(ROOT/"08_results"/(sys.argv[1] if len(sys.argv)>1 else "async83_"+datetime.now().strftime("%Y%m%d_%H%M%S")))
