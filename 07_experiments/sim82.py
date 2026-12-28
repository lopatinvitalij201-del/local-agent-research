"""Discrete-event model. Sample recorded service and quality jointly, no LLM calls."""
from pathlib import Path
import csv,json,math,random,statistics as st
from collections import defaultdict,Counter
from stage82 import ROOT,stream,job,router82,SIZES,POLICIES

OLD=ROOT/"07_experiments/pilot81"
OUT=OLD.with_name("pilot82")
RATES=(.1,.25,.5,.75,1.,1.25,1.5,2.,3.,4.)
SHARES=(0.,.2,.5)
SEEDS=30
MODES=(*POLICIES,"A6.2-8")
def table(f):
    with f.open(encoding="utf-8-sig") as fp:return list(csv.DictReader(fp))
def export(name,data,out=OUT):
    out.mkdir(exist_ok=True)
    with (out/name).open("w",encoding="utf-8-sig",newline="") as fp:
        writer=csv.DictWriter(fp,fieldnames=list(data[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
def p95(a):
    return sorted(a)[math.ceil(.95*len(a))-1] if a else None

def datasets():
    services={}
    loads=defaultdict(list)
    pref={}
    for r in table(OLD/"runs.csv"):
        if r["policy"]=="A6":
            pref[r["task"]]=r["target"]
        if r["policy"]=="A6" and r["target"] not in ("35B","4B"):continue
        if r["policy"]=="A6.1":continue
        services[r["task"],r["target"],int(r["repeat"])]=float(r["infer_s"])+float(r["route_s"]),int(r["success"])
    for s in table(OLD/"servers.csv"):
        loads[s["model"]].append(float(s["ready_from_request"]))
    return services,loads,pref
SERVICES,LOADS,PREF=datasets()

def trial(specs,policy,seed,scale=1,dispatch_cls=router82.Dispatcher):
    d=dispatch_cls("A6.2" if policy=="A6.2-8" else policy)
    jobs=[job(s,PREF[s["task"]]) for s in specs]
    n=len(jobs)
    repeats=random.Random(seed).choices([1,2,3],k=n)
    draws={m:random.Random(seed+int(m[:-1])*713) for m in LOADS}
    clock=0.
    resident=None
    i=0
    pending=[]
    counts=Counter()
    delays=[]
    while pending or i<n:
        if not pending:clock=max(clock,jobs[i].arrival)
        while i<n and jobs[i].arrival<=clock:
            pending.append(jobs[i])
            i+=1
        j,m,rule=d.pick(pending,clock,resident)
        pending.remove(j)
        if policy=="A6.2-8" and m=="35B":m="8B"
        if m not in ("expire","L0",resident):
            clock+=draws[m].choice(LOADS[m])*(scale if m=="35B" else 1)
            resident=m
            counts["loads"]+=1
        counts["urgent"]+=int(j.urgent)
        if m=="expire" or clock>=j.deadline:
            counts["expired"]+=1
            delays.append(j.max_wait)
            continue
        dt,ok=SERVICES[specs[j.seq]["task"],m,repeats[j.seq]]
        clock+=dt
        delays.append(clock-j.arrival)
        hit=int(ok and clock<=j.deadline)
        counts["correct"]+=ok
        counts["served"]+=hit
        counts["urgent_hit"]+=hit*int(j.urgent)
        counts["moe"]+=int(m=="35B")
    return dict(ontime=counts["served"],correct=counts["correct"],urgent_hit=counts["urgent_hit"],
                urgent=counts["urgent"],expired=counts["expired"],moe=counts["moe"],loads=counts["loads"],
                duration=clock,p95=p95(delays))
def summary(n,rate,share,mode,observations):
    rows=[r[mode] for r in observations]
    def avg(k):return st.mean(r[k] for r in rows)
    delta=[100*(obs[mode]["ontime"]-obs["A6.2-8"]["ontime"])/n for obs in observations]
    return dict(n=n,rate=rate,urgent_fraction=share,policy=mode,streams=len(rows),
                ontime_pct=round(100*avg("ontime")/n,3),correct_pct=round(100*avg("correct")/n,3),
                urgent_pct=round(100*avg("urgent_hit")/avg("urgent"),3) if avg("urgent") else "",
                expired_pct=round(100*avg("expired")/n,3),mean_seconds=round(avg("duration"),3),
                mean_p95=round(avg("p95"),3),moe_streams=sum(r["moe"]>0 for r in rows),
                mean_moe=round(avg("moe"),2),delta_vs_no_moe_pp=round(st.mean(delta),3),
                improved=sum(d>0 for d in delta),worse=sum(d<0 for d in delta))
def grid():
    data=[]
    for n in SIZES:
        for rate in RATES:
            for share in SHARES:
                observations=[]
                for k in range(SEEDS):
                    seed=820000+n*100+k
                    specs=stream(n,rate,share,seed)
                    observations.append({p:trial(specs,p,seed) for p in MODES})
                data.extend(summary(n,rate,share,p,observations) for p in MODES)
        print("simulated",n,flush=True)
    export("grid.csv",data)
if __name__=="__main__":
    grid()
