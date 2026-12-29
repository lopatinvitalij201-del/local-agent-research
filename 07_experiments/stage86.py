"""One continuous 30-minute offered stream, no reset at segment boundaries."""
import sys
import stage84
from stage84 import x
MODES=("A6.3","A6.4","A6.5","A6.6")

def cases():
    for m in MODES:yield "long",m,20261231

def schedule(profile):
    if profile!="long":raise ValueError(profile)
    specs=[]
    for k in range(3):
        for s in stage84.schedule(str(k+4)):
            specs.append(dict(s,seq=len(specs),arrival=s["arrival"]+600*k))
    specs.append(dict(seq=len(specs),task="desk3_literal",arrival=1800.,urgent=True,max_wait=1))
    return specs

if __name__=="__main__":
    folder=x.ROOT/"08_results"/sys.argv[1]
    only=sys.argv[2] if len(sys.argv)>2 else None
    stage84.run(folder,only,series=cases,schedule_fn=schedule)
