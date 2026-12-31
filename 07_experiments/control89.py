"""Read-only direct reads without hashing, inference or model switches."""
from pathlib import Path
import time,sys,json
import local
from storage89 import direct,MB
from health89 import health

def path(m):return local.ROOT/"04_models/cache"/local.MODELS[m]["file"]

def run(out):
    def read(m,start,size,kind,trial):
        before=health()
        if before["warning"] or max(t or 0 for t in before["sensors"])>=75:
            raise RuntimeError("Stop on drive warning or temperature limit")
        t=time.perf_counter()
        with direct(path(m),start*MB) as fetch:
            for _ in range(size//4):fetch()
        elapsed=time.perf_counter()-t
        row=dict(ts=time.time(),trial=trial,kind=kind,model=m,offset=start,size=size,
            seconds=elapsed,mibs=size/elapsed,temp=before["temp"],second=before["sensors"][1],
            warning=before["warning"],throttle1=before["throttle1"],throttle2=before["throttle2"])
        print(json.dumps(row),file=out,flush=True)
        return row["mibs"]
    # Two blocks of four full passes separated by idle time.
    for trial in range(8):
        if trial in (0,4):time.sleep(60)
        size=path("35B").stat().st_size//(256*MB)*256
        slow=0
        for offset in range(0,size,256):
            rate=read("35B",offset,256,"sweep",trial)
            slow=slow+1 if rate<200 else 0
            if slow>=2:
                # Alternate different files and positions at the same block size.
                for m,pos in [("8B",512),("35B",offset),("35B",0),("8B",1536)]:
                    read(m,pos,256,"cross",trial)
                time.sleep(30)
                read("35B",offset,256,"after_idle",trial)
                break
        print("pass",trial,"last",offset,round(rate,1),flush=True)

if __name__=="__main__":
    with Path(sys.argv[1]).open("x",encoding="utf8") as out:run(out)
