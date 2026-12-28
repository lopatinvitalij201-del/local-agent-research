"""Replay admission, scheduler, model traces and grading for live runs."""
import json,hashlib,sys
from dataclasses import asdict
from collections import Counter
import statistics as st
import stage82 as ex
from analyze81 import score
from sim82 import p95,export,OUT

def validate_reply(r,t,db):
    if r["status"]=="expired":
        assert not r["trace"] and not r["calls"] and not r["tin"] and not r["tout"]
        return "EXPIRED"
    it=iter(r["trace"])
    def generate(messages,fmt,limit,timeout):
        x=next(it)
        assert x["usage"]["completion_tokens"]<=limit
        return dict(choices=[dict(message=dict(content=x["raw"]),finish_reason=x["stop"])],usage=x["usage"])
    copy=ex.direct(db.archive(t["scope"]),t["prompt"]) if r["target"]=="L0" else ex.execute(t,db,generate)
    assert next(it,None) is None
    for key in ("text","status","output","tin","tout","visible","ranks","calls","checks","repairs"):
        assert r.get(key)==copy.get(key),(r["task"],key)
    for a,b in zip(copy["trace"],r["trace"],strict=True):
        assert all(a.get(f)==b.get(f) for f in ("call","phase","result","step","detected"))
    reason=score(t,r)
    assert reason==score(t,dict(copy,task=r["task"],group=r["group"]))
    return reason

def audit(folder,cases_fn=ex.cases,picker=ex.router82.Dispatcher,out=OUT,regen=ex.stream):
    if not __debug__:raise RuntimeError("Assertions required")
    allrows=[]
    streams=[]
    loads=[]
    seen=set()
    meta=json.loads((folder/"meta.json").read_text("utf8"))
    assert meta["snapshot"]==ex.SNAP
    with ex.Memory(ex.DB,ex.Encoder(),True) as db:
        prefs={k:ex.route(db,t) for k,t in ex.TASK.items()}
        for n,p,rate,share,seed,burst in cases_fn():
            file=folder/f"{seed}_{p}.json"
            doc=json.loads(file.read_text("utf8"))
            specs=regen(n,rate,share,seed,burst)
            assert doc["specs"]==specs and doc["policy"]==p and doc["seed"]==20261228+seed%3
            assert len(doc["rows"])==n and len({r["seq"] for r in doc["rows"]})==n
            state=picker(p)
            cursor=0
            pending=[]
            resident=None
            prev=0
            servers=iter(doc["servers"])
            server=None
            rows=[]
            for pos,r in enumerate(doc["rows"]):
                while cursor<r["admitted"]:
                    s=specs[cursor]
                    pending.append(ex.job(s,prefs[s["task"]]))
                    cursor+=1
                assert all(j.arrival<=r["dispatch"] for j in pending)
                assert cursor==n or specs[cursor]["arrival"]+0.01>=r["dispatch"]
                assert r["depth"]==len(pending) and r["hard"]==sum(j.preferred=="35B" for j in pending)
                j,m,rule=state.pick(pending,r["dispatch"],resident)
                assert all(r[k]==v for k,v in asdict(j).items())
                assert (r["target"],r["rule"],r["resident"],r["task"])==(m,rule,resident,specs[j.seq]["task"])
                assert prev<=r["dispatch"]<=r["start"]<=r["end"]<=doc["duration"]
                pending.remove(j)
                if m not in ("L0","expire",resident):
                    old=server
                    server=next(servers)
                    assert (server["model"],server["before"],server["seq"])==(m,resident,j.seq)
                    assert r["dispatch"]<=server["ready"]<=r["start"]<=server["released"]<=doc["duration"]
                    if old:assert old["released"]<=server["ready"]-server["load"]+.01
                    assert server["folder"] not in seen
                    seen.add(server["folder"])
                    path=folder.parent/server["folder"]
                    info=json.loads((path/"results.json").read_text("utf8"))
                    samples=json.loads((path/"samples.json").read_text("utf8"))
                    assert info["completed"] and info["model"]==m and info["sha256"]==ex.local.MODELS[m]["sha256"]
                    assert samples and not info.get("sensor_error")
                    loads.append(dict(n=n,policy=p,seed=seed,**server,from_dispatch=server["ready"]-r["dispatch"],
                        peak_C=info["max_gpu_C"],min_free_MiB=info["memory_MiB"]["available_min"],
                        gpu_MiB=info["memory_MiB"]["gpu_peak"],sha256=info["sha256"]))
                    resident=m
                assert r["server"]==(server["folder"] if server else None)
                if server:assert r["end"]<=server["released"]
                assert (r["status"]=="expired")==(r["start"]>=j.deadline)
                prev=r["end"]
                reason=validate_reply(r,ex.TASK[r["task"]],db)
                ok=int(reason=="PASS")
                rows.append(dict(n=n,policy=p,rate=rate,share=share,burst=int(burst),seed=seed,position=pos,
                    seq=j.seq,task=r["task"],urgent=int(j.urgent),arrival=j.arrival,max_wait=j.max_wait,
                    preferred=j.preferred,target=m,resident=r["resident"],rule=rule,depth=r["depth"],hard=r["hard"],
                    dispatch=r["dispatch"],start=r["start"],end=r["end"],wait=r["start"]-j.arrival,
                    latency=r["end"]-j.arrival,reason=reason,correct=ok,ontime=int(ok and r["end"]<=j.deadline),
                    expired=int(reason=="EXPIRED"),tin=r["tin"],tout=r["tout"],answer=r["text"],
                    output=json.dumps(r["output"],ensure_ascii=False)))
            assert not pending and cursor==n and next(servers,None) is None
            urg=[r for r in rows if r["urgent"]]
            stat=dict(n=n,policy=p,rate=rate,share=share,burst=int(burst),seed=seed,duration=doc["duration"],
                 correct=sum(r["correct"] for r in rows),ontime=sum(r["ontime"] for r in rows),urgent=len(urg),
                 urgent_hits=sum(r["ontime"] for r in urg),expired=sum(r["expired"] for r in rows),
                 loads=len(doc["servers"]),switches=max(0,len(doc["servers"])-1),
                 moe=sum(r["target"]=="35B" and not r["expired"] for r in rows),
                 peak_depth=max(r["depth"] for r in rows),peak_hard=max(r["hard"] for r in rows),
                 p95=p95([r["latency"] for r in rows]),sha256=hashlib.sha256(file.read_bytes()).hexdigest())
            print(n,p,stat["ontime"],stat["correct"],stat["urgent_hits"],stat["expired"],stat["moe"],round(stat["duration"],1))
            streams.append(stat)
            allrows.extend(rows)
    export("events.csv",allrows,out)
    export("live.csv",streams,out)
    export("servers.csv",loads,out)
    (out/"manifest.json").write_text(json.dumps(dict(meta=meta,folder=folder.name,events=len(allrows),
        answer_sha=hashlib.sha256((ex.ROOT/"06_benchmark/queue81/answers.json").read_bytes()).hexdigest()),indent=2)+"\n","utf8")

if __name__=="__main__":
    audit(ex.ROOT/"08_results"/sys.argv[1])
