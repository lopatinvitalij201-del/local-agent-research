"""Alternate buffered and direct sequential transfers with cross-file probes during stalls."""
import sys,time,json
from pathlib import Path
from storage89 import direct,MB
from control89 import path
from cold89 import sample
from health89 import health

def run(out):
    buf=bytearray(4*MB)
    for i,mode in enumerate(["buffered","direct","direct","buffered"]*3):
        name=path("35B")
        with (name.open("rb",buffering=0) if mode=="buffered" else direct(name)) as f:
            slow=0
            for block in range(42):
                before=health()
                if before["warning"] or max(t or 0 for t in before["sensors"])>=75:raise RuntimeError("temperature")
                start=time.perf_counter()
                for _ in range(64):
                    if mode=="buffered":
                        if f.readinto(buf)!=len(buf):raise EOFError
                    else:f()
                sec=time.perf_counter()-start
                rate=256/sec
                print(json.dumps(dict(trial=i,mode=mode,block=block,ts=time.time(),mibs=rate,
                                      temp=before["temp"],second=before["sensors"][1])),file=out,flush=True)
                slow=slow+1 if rate<200 else 0
                if slow==2:
                    for delay in (0,5,30,90):
                        time.sleep(delay)
                        for m in ("8B","35B","35B","8B"):
                            print(json.dumps(dict(trial=i,mode="cross",delay=delay,**sample(m,1024*MB))),
                                  file=out,flush=True)
                    return
        print(i,mode,round(rate),flush=True)

if __name__=="__main__":
    with Path(sys.argv[1]).open("x",encoding="utf8") as out:run(out)
