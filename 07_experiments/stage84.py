"""Variable load experiment. Independent of wall clock speed of the model."""
import json,sys,time,subprocess
from datetime import datetime
import stage83 as x

def schedule(p):
    rep=int(p)
    specs=[]
    def add(t,key,rush,ttl):
        specs.append(dict(task=key,arrival=t,urgent=rush,max_wait=ttl))
    def mixed(t,n,rate,seed,burst=False):
        for s in x.old.stream(n,rate,.25,seed):
            key=s["task"]
            hard=key.endswith(("_dual","_hours","_mixed"))
            add(t+s["arrival"],key,s["urgent"],20 if s["urgent"] else 160 if hard else 40 if burst else 75)
    for cycle in range(3):
        t=cycle*200
        seed=84000+rep*100+cycle*10
        if cycle==1:
            mixed(t,44,.8,seed)
        else:
            add(t,"desk1_choice",False,75)
            for i in range(12):
                k=(i//3+rep+cycle)%6+1
                add(t+.1+i*.14,[f"desk{k}_dual",f"hub{k}_mixed",f"hub{k}_hours"][i%3],False,160)
            for i in range(11):
                add(t+2+i*5,["desk3_literal","hub2_pair","desk2_read"][i%3],True,1)
        mixed(t+55,36,.8,seed+1)
        rate=3+(rep+cycle)%2
        mixed(t+100,20*rate,rate,seed+2,True)
        mixed(t+120,20,.25,seed+3)
    specs.sort(key=lambda s:s["arrival"])
    for i,s in enumerate(specs):s["seq"]=i
    return specs

def cases():
    for p in ("0","1"):
        for mode in (("A6.3","A6.4") if p=="0" else ("A6.4","A6.3")):
            yield p,mode,20261230+int(p)

def run(folder,only,*,series=cases,schedule_fn=schedule,profile_startup=False,probe_includes_open=False):
    folder.mkdir(exist_ok=True)
    print(folder,flush=True)
    meta=folder/"meta.json"
    if not meta.exists():
        meta.write_text(json.dumps(dict(snapshot=x.old.SNAP)),"utf8")
    enc=x.Encoder()
    for p,m,seed in series():
        path=folder/f"{p}_{m}.json"
        if path.exists() or only and only!=path.stem:continue
        specs=schedule_fn(p)
        t=time.monotonic()
        temp,ram=x.sensors()
        while temp and temp>60 and time.monotonic()-t<120:
            time.sleep(2)
            temp,ram=x.sensors()
        print("START",p,m,len(specs),temp,ram,datetime.now(),flush=True)
        rev=subprocess.check_output(["git","rev-parse","HEAD"],cwd=x.ROOT,text=True).strip()
        factory=x.router83.Adaptive
        if m=="A6.4":
            from router84 import Reserved
            factory=Reserved
        if m=="A6.5":
            from router85 import Predictive
            factory=Predictive
        if m=="A6.6":
            from router86 import Calibrated
            factory=Calibrated
        if m=="A6.7":
            from router87 import Diagnostic
            factory=Diagnostic
        if m=="A6.8":
            from router88 import Resident
            factory=Resident
        doc=x.concurrent(x.DB,enc,x.release(specs),m,seed,adaptive_factory=factory,profile_startup=profile_startup,probe_includes_open=probe_includes_open)
        doc.update(profile=p,start_temp=temp,free_ram=ram,commit=rev)
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc,ensure_ascii=False),"utf8")
        tmp.replace(path)
        print("DONE",p,m,round(doc["duration"],2),datetime.now(),flush=True)
if __name__=="__main__":
    run(x.ROOT/"08_results"/sys.argv[1],sys.argv[2] if len(sys.argv)>2 else None)
