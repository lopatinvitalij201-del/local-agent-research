"""Separate file-open overhead from transfer at the first 16 MiB."""
import time,sys,json
from pathlib import Path
from control89 import path
from storage89 import direct

def sample(model,offset):
    t=time.perf_counter()
    with direct(path(model),offset) as read:
        opened=time.perf_counter()
        read()
        first=time.perf_counter()
        for i in range(3):read()
        end=time.perf_counter()
    close=time.perf_counter()
    return dict(ts=time.time(),model=model,offset=offset,open_ms=(opened-t)*1000,
                first_ms=(first-opened)*1000,next_ms=(end-first)*1000,close_ms=(close-end)*1000,
                transfer=16/(end-opened),overall=16/(close-t))

if __name__=="__main__":
    with Path(sys.argv[1]).open("x",encoding="utf8") as out:
        for i,model in enumerate(("35B","8B","8B","35B","35B","8B")):
            time.sleep(35)
            for j,offset in enumerate((0,0,1024**3,0)):
                info=sample(model,offset)
                print(json.dumps(dict(trial=i,seq=j,**info)),file=out,flush=True)
                print(i,j,model,round(info["open_ms"],1),round(info["transfer"]),round(info["overall"]),flush=True)
