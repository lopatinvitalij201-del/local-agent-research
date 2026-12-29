"""Paired rate sweep for A6.3. Equal deadlines and matched 36-job windows."""
import sys,subprocess,time,json
from datetime import datetime
import stage83 as x
RATES=(.75,1.5,3.,6.)
def cases():
    for rep in range(2):
        for rate in (RATES if rep==0 else RATES[::-1]):
            yield f"{rep}_{rate}","A6.3",20261228+rep

def schedule(p):
    rep,rate=p.split("_")
    specs=x.old.stream(36,float(rate),.25,83300+int(rep))
    for s in specs:s["max_wait"]=20.
    return specs

def run(folder):
    folder.mkdir()
    print(folder,flush=True)
    rev=subprocess.check_output(["git","rev-parse","HEAD"],cwd=x.ROOT,text=True).strip()
    (folder/"meta.json").write_text(json.dumps(dict(commit=rev,snapshot=x.old.SNAP)),"utf8")
    enc=x.Encoder()
    for p,m,seed in cases():
        temp,ram=x.sensors()
        clock=time.monotonic()
        while temp and temp>60 and time.monotonic()-clock<90:
            time.sleep(2)
            temp,ram=x.sensors()
        print("START",p,temp,ram,flush=True)
        rec=x.concurrent(x.DB,enc,x.release(schedule(p)),m,seed)
        rec.update(profile=p,start_temp=temp,free_ram=ram)
        (folder/f"{p}_{m}.json").write_text(json.dumps(rec,ensure_ascii=False),"utf8")
        print("DONE",p,round(rec["duration"],2),sum(r["status"]=="expired" for r in rec["rows"]),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="audit":
        from analyze83 import main,OUT
        main(x.ROOT/"08_results"/sys.argv[2],cases,schedule,OUT/"capacity")
    else:run(x.ROOT/"08_results"/("capacity83_"+datetime.now().strftime("%Y%m%d_%H%M%S")))
