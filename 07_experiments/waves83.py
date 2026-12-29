"""Two-wave test with/without forecasting. No changes to the main series."""
import sys,json,subprocess,time
from datetime import datetime
import stage83 as x

class NoPrediction(x.router83.Adaptive):
    @staticmethod
    def predict(history,now,horizon):return 0.,0.

def make_policy(profile):
    return NoPrediction if profile=="off" else x.router83.Adaptive

def schedule(profile):
    specs=[]
    def add(at,key,urgent=False,ttl=160):
        specs.append(dict(task=key,arrival=at,urgent=urgent,max_wait=ttl))
    for wave,offset in enumerate((0.,85.)):
        add(offset,f"desk{wave+1}_choice")
        add(offset+.1,f"desk{wave+2}_save")
        for i in range(18-4*wave):
            num=(i//3+wave)%6+1
            key=[f"desk{num}_dual",f"hub{num}_hours",f"hub{num}_mixed"][i%3]
            add(offset+.2+.07*i,key)
        # Unknown to the dispatcher, including the two non-CPU urgent requests.
        add(offset+16,f"desk{wave+4}_choice",True,22.)
        for i in range(16):
            key=["desk3_literal","hub2_lookup","hub3_pair","desk1_read"][i%4]
            add(offset+.5+i*3.5,key,True,1.)
    specs.sort(key=lambda s:s["arrival"])
    for i,s in enumerate(specs):s["seq"]=i
    return specs

def cases():
    for p in ("off","on"):yield p,"A6.3",20261229

def run(folder):
    folder.mkdir(exist_ok=False)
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
        print(p,temp,ram,flush=True)
        rec=x.concurrent(x.DB,enc,x.release(schedule(p)),m,seed,adaptive_factory=make_policy(p))
        rec.update(profile=p,start_temp=temp,free_ram=ram)
        (folder/f"{p}_{m}.json").write_text(json.dumps(rec,ensure_ascii=False),"utf8")
        print("DONE",p,round(rec["duration"],2),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="audit":
        from analyze83 import main,OUT
        main(x.ROOT/"08_results"/sys.argv[2],cases,schedule,OUT/"waves",make_policy)
    else:
        run(x.ROOT/"08_results"/("waves83_"+datetime.now().strftime("%Y%m%d_%H%M%S")))
