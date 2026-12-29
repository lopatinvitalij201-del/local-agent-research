"""Counterbalanced ten-minute streams, with fresh task permutations."""
import sys
import stage84
from stage84 import x,schedule

def cases():
    modes=("A6.3","A6.4","A6.5")
    for p in ("2","3"):
        for m in modes if p=="2" else reversed(modes):
            yield p,m,20261230+int(p)

if __name__=="__main__":
    folder=x.ROOT/"08_results"/sys.argv[1]
    for p,m,seed in cases():
        if len(sys.argv)>2 and sys.argv[2]=="controls" and (p!="2" or m=="A6.5"):break
        if not (folder/f"{p}_{m}.json").exists():
            stage84.run(folder,f"{p}_{m}",series=cases)
