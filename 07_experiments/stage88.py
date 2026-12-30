"""Paired non-periodic workloads with independent seeds per block, identical within block."""
import sys,random
import stage84
from stage84 import x
MODES=("A6.3","A6.5","A6.7","A6.8")

def cases():
    for p in ("first","second"):
        for m in (MODES if p=="first" else MODES[::-1]):
            yield p,m,88001 if p=="first" else 88002

def generate(p):
    seed={"first":88001,"second":88002}[p]
    rng=random.Random(seed)
    bank=iter(x.old.stream(5000,1,.25,seed))
    rows=[]
    phases=[]
    def add(t,key,urgent,ttl):
        rows.append(dict(arrival=t,task=key,urgent=urgent,max_wait=ttl))
    def flow(start,end,rate,burst):
        t=start+rng.expovariate(rate)
        while t<end:
            s=next(bank)
            key=s["task"]
            hard=key.endswith(("_dual","_hours","_mixed"))
            add(t,key,s["urgent"],20 if s["urgent"] else 160 if hard else 40 if burst else 75)
            t+=rng.expovariate(rate)
    # Isolated opening group ensures a real opportunity to serve a large batch.
    def group(t):
        add(t,"desk1_choice",False,75)
        for i in range(rng.randint(10,15)):
            q=rng.randint(1,6)
            add(t+rng.uniform(.1,2),rng.choice([f"desk{q}_dual",f"hub{q}_mixed",f"hub{q}_hours"]),False,160)
        for i in range(8):
            add(t+rng.uniform(2,46),rng.choice(["desk4_read","desk3_literal","hub2_pair"]),True,1)
    group(0.)
    t=50.
    while t<1800:
        stop=min(1800.,t+rng.uniform(42,145))
        flow(t,stop,rng.uniform(.35,.95),False)
        if stop>1720:
            flow(stop,1800.,.3,False)
            break
        rate=rng.uniform(2.4,4.5)
        end=stop+rng.uniform(11,28)
        phases.append(dict(begin=stop,end=end,rate=rate))
        flow(stop,end,rate,True)
        t=min(1800.,end+rng.uniform(40,112))
        flow(end,t,rng.uniform(.08,.35),False)
        if t<1680 and rng.random()<.4:
            group(t)
            t+=rng.uniform(48,65)
    add(1800.,"desk3_literal",True,1)
    rows.sort(key=lambda r:r["arrival"])
    for i,r in enumerate(rows):r["seq"]=i
    return rows,phases

def schedule(p):return generate(p)[0]

if __name__=="__main__":
    stage84.run(x.ROOT/"08_results"/sys.argv[1],sys.argv[2] if len(sys.argv)>2 else None,
                series=cases,schedule_fn=schedule,profile_startup=True)
