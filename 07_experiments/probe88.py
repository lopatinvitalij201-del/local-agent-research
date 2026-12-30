"""Offline paired startup probes. Never clear system caches or skip integrity checks."""
import sys,time,json
from types import SimpleNamespace
import local
from telemetry88 import Trace
from analyze88 import summarize,export,OUT,MB
from analyze87 import startup_gap

def run(loader):
    marks={}
    start=time.monotonic()
    def mark(k):marks[k]=time.monotonic()-start
    def ask(base,out,samples,elapsed):
        marks["folder"]=out.name
        before=time.monotonic()
        _,prompt,key=local.TASKS[0]
        answer=local.request(base+"/v1/chat/completions",dict(model="local",seed=42,
            messages=[dict(role="user",content=prompt)],temperature=0,max_tokens=64,cache_prompt=False))
        marks["query"]=time.monotonic()-before
        marks["ok"]=int(local.check(answer["choices"][0]["message"]["content"],key))
    trace=Trace()
    try:
        local.run(SimpleNamespace(model="35B",serve=False,context=4096,reserve=256,auto_load=False,
            cpu_moe=0,track_clocks=True,mark=mark,trace88=trace,probe_loader=loader),ask)
    except (RuntimeError,OSError) as err:
        if not hasattr(trace,"out"):raise
        marks.update(folder=trace.out.name,failure=type(err).__name__)
    finally:trace.done.set()
    return marks

def audit(folder):
    rows=[]
    samples=[]
    for f in sorted(folder.glob("probe_*.json")):
        r=json.loads(f.read_text("utf8"))
        out=folder.parent/r["folder"]
        info=json.loads((out/"results.json").read_text("utf8"))
        assert info["sha256"]==local.MODELS["35B"]["sha256"]
        assert info["flags"][info["flags"].index("--load-mode")+1]==r["loader"]
        trace=json.loads((out/"startup88.json").read_text("utf8"))
        done=bool(info.get("completed"))
        if done:assert "healthy" in r and "ok" in r
        ready=r["healthy"]-r["hash_begin"] if done else None
        if r["loader"]=="dio":
            assert "opened with unbuffered I/O" in (out/"server.log").read_text("utf8",errors="replace")
        from analyze88 import intervals
        samples.extend(dict(probe=f.stem,folder=r["folder"],loader=r["loader"],**s) for s in intervals(trace))
        rows.append(dict(probe=f.stem,loader=r["loader"],folder=r["folder"],total=ready,
            hash_s=r["hash_end"]-r["hash_begin"] if "hash_end" in r else None,server=info.get("ready_s"),
            completed=int(done),failure=info.get("stop_reason",r.get("failure","")),
            query=r.get("query"),ok=r.get("ok",0),through_answer=ready+r["query"] if done else None,available=info["memory_MiB"]["available_min"],
            disk_mib=(trace[-1]["disk_read"]-trace[0]["disk_read"])/MB,
            **startup_gap(out),**summarize(trace,"server")))
    if rows:
        export("probe.csv",rows,OUT)
        export("probe_samples.csv",samples,OUT)
    for r in rows:print(r["probe"],r["loader"],*[round(r[k],2) if r[k] is not None else None for k in ("total","query","disk_mib","gap")],r["ok"])

if __name__=="__main__":
    folder=local.ROOT/"08_results"/sys.argv[1]
    if len(sys.argv)==2:
        folder.mkdir(exist_ok=True)
        for i,loader in enumerate(("none","dio","dio","none")*3):
            f=folder/f"probe_{i:02d}.json"
            if f.exists():continue
            print("START",i,loader,flush=True)
            marks=run(loader)
            f.write_text(json.dumps(dict(loader=loader,**marks)),"utf8")
            print("DONE",i,loader,marks,flush=True)
            if marks.get("failure"):break
            time.sleep(3)
    audit(folder)
