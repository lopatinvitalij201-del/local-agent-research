"""Local finite live session. One JSON object per line on stdin, EOF drains and stops."""
import argparse
from contextlib import redirect_stdout
import json
import math
import queue
import sys
import threading
import time
from stage82 import live,ROOT,Memory,Encoder
from memory7 import ID

def session(db,scope,source,sink):
    if not ID.fullmatch(scope) or not db.archive(scope):
        raise ValueError("Unknown or empty scope")
    if len("\n".join(f"[{k}] {v}" for k,v in db.archive(scope).items()))>8192:
        raise ValueError("Archive exceeds 8192 characters")
    mailbox=queue.SimpleQueue()
    lock=threading.Lock()
    def send(obj):
        with lock:
            print(json.dumps(obj,ensure_ascii=False),file=sink,flush=True)
    def read():
        try:
            for line_num,line in enumerate(source,1):
                stamp=time.monotonic()
                try:
                    item=json.loads(line)
                    if not isinstance(item,dict):raise ValueError
                    q=item.get("question")
                    urgent=item.get("urgent",False)
                    ttl=item.get("max_wait",20 if urgent else 180)
                    if (not isinstance(q,str) or not q.strip() or len(q)>300 or
                        type(urgent)!=bool or type(ttl) not in (int,float) or
                        not 0<ttl<=86400 or not math.isfinite(ttl)):
                        raise ValueError
                    mailbox.put((line_num,stamp,q,urgent,ttl))
                except (TypeError,ValueError):
                    send(dict(line=line_num,status="invalid"))
        finally:
            mailbox.put(None)
    reader=threading.Thread(target=read,daemon=True)
    def receive(origin,specs,tasks,wait):
        if reader.ident is None:
            reader.start()
        for _ in range(1024):
            try:entry=mailbox.get(block=wait)
            except queue.Empty:return False
            if entry is None:return True
            num,stamp,text,urgent,ttl=entry
            tasks[num]=dict(id=num,scope=scope,group="local",interface="archive",prompt=text,files={},slots=[])
            specs.append(dict(seq=len(specs),task=num,arrival=stamp-origin,urgent=urgent,max_wait=ttl))
            wait=False
        return False
    def emit(r):
        send(dict(line=r["task"],status=r["status"],model=r["target"],answer=r["text"],
                  wait=round(r["start"]-r["arrival"],4),latency=round(r["end"]-r["arrival"],4),
                  within_time=r["status"]!="expired" and r["end"]<=r["arrival"]+r["max_wait"]))
    with redirect_stdout(sys.stderr):
        live(db,[],"A6.2",20261228,{},receive=receive,emit=emit)
    reader.join()

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--scope",required=True)
    args=ap.parse_args()
    sys.stdin.reconfigure(encoding="utf-8-sig")
    with Memory(ROOT/"08_results/user_memory.sqlite",Encoder(),True) as db:
        session(db,args.scope,sys.stdin,sys.stdout)
