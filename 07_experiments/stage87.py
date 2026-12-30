"""Order reversal with identical 30-minute offered streams and decoding seeds."""
import sys
import stage84
from stage84 import x
MODES=("A6.3","A6.5","A6.6","A6.7")

def cases():
    for p in ("forward","reverse"):
        for m in (MODES if p=="forward" else MODES[::-1]):
            yield p,m,87001

def schedule(profile):
    if profile not in ("forward","reverse"):raise ValueError(profile)
    rows=[]
    for k in range(3):
        for r in stage84.schedule(str(7+k)):
            rows.append(dict(r,seq=len(rows),arrival=600*k+r["arrival"]))
    rows.append(dict(seq=len(rows),task="desk3_literal",arrival=1800.,urgent=True,max_wait=1))
    return rows

if __name__=="__main__":
    stage84.run(x.ROOT/"08_results"/sys.argv[1],sys.argv[2] if len(sys.argv)>2 else None,
                series=cases,schedule_fn=schedule)
