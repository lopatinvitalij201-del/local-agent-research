"""Read an independent stream of questions on stdin and emit results on completion."""
import argparse,sys,math,json
from contextlib import redirect_stdout
from stage83 import ROOT,Memory,Encoder,concurrent,router83
from memory7 import ID

def session(path,scope,source,sink,*,forecast=True,reserved=False,predictive=False,calibrated=False,diagnostic=False,remember=False,resident=False,direct35=False,storage=False):
    with Memory(path,None,True) as db:
        if not ID.fullmatch(scope) or not db.archive(scope):
            raise ValueError("Unknown or empty scope")
        if len("\n".join(f"[{k}] {v}" for k,v in db.archive(scope).items()))>8192:
            raise ValueError("Archive exceeds 8192 characters")
    def send(**r):
        sink.write(json.dumps(r,ensure_ascii=False)+"\n")
        sink.flush()
    def inputs(now,halt):
        seq=0
        for line_no,line in enumerate(source,1):
            if halt.is_set():return
            at=now()
            try:
                obj=json.loads(line)
                if type(obj)!=dict:raise ValueError
                text=obj.get("question")
                urgent=obj.get("urgent",False)
                ttl=obj.get("max_wait",20 if urgent else 180)
                if (type(text)!=str or not text.strip() or len(text)>300 or type(urgent)!=bool or
                    type(ttl) not in (int,float) or not 0<ttl<=86400 or not math.isfinite(ttl)):
                    raise ValueError
            except (TypeError,ValueError):
                send(line=line_no,status="invalid")
                continue
            yield (dict(seq=seq,task=line_no,arrival=at,urgent=urgent,max_wait=ttl),
                   dict(scope=scope,prompt=text,files={},slots=[],interface="archive",group="local"))
            seq+=1
    def emit(r):
        extra={}
        if "forecast" in r:
            f=r["forecast"]
            extra=dict(predicted_latency=round(f["eta"]-r["arrival"],5),admission=f["action"])
            if "overload" in f:extra["overload_probability_10s"]=round(f["overload"],4)
            if "low" in f:
                extra.update(interval80=[round(f[k]-r["arrival"],5) for k in ("low","high")],
                             urgent_probability_10s=round(f["p10"],4))
        send(**extra,line=r["task"],status=r["status"],route=r["target"],answer=r["text"],
             wait=round(r["start"]-r["arrival"],5),latency=round(r["end"]-r["arrival"],5),
             within_time=r["status"] not in ("expired","overload") and r["end"]<=r["arrival"]+r["max_wait"])
    with redirect_stdout(sys.stderr):
        cls=router83.Adaptive if forecast else router83.Reactive
        if reserved:
            from router84 import Reserved
            cls=Reserved
        if predictive:
            from router85 import Predictive
            cls=Predictive
        if calibrated:
            from router86 import Calibrated
            cls=Calibrated
        mode="A6.6" if calibrated else "A6.5" if predictive else "A6.4" if reserved else "A6.3"
        if direct35 and not resident:raise ValueError("direct35 requires A6.8")
        if resident or storage:diagnostic=True
        if remember and not diagnostic:raise ValueError("remember requires A6.7")
        if diagnostic:
            from stage83 import local
            from router87 import Diagnostic,load_profile,save_profile
            mode="A6.7"
            perf=ROOT/"08_results/performance87.json"
            fingerprint=["v1",local.BIN.stat().st_mtime_ns]+[local.MODELS[m]["sha256"] for m in ("8B","35B")]
            if direct35:
                perf=ROOT/"08_results/performance88_dio.json"
                fingerprint.append("dio")
            if storage:
                perf=ROOT/"08_results/performance89.json"
                fingerprint.append("storage89")
            state=load_profile(perf,fingerprint) if remember else None
            if storage:
                from router89 import StorageAware
                mode="A6.9"
                cls=lambda:StorageAware(state)
            elif resident:
                from router88 import Resident
                mode="A6.8"
                cls=lambda:Resident(state)
            else:cls=lambda:Diagnostic(state)
        doc=concurrent(path,Encoder(),inputs,mode,20261228,emit,adaptive_factory=cls,direct35=direct35)
        if remember and doc["servers"]:save_profile(perf,fingerprint,**doc["performance"])

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--scope",required=True)
    group=p.add_mutually_exclusive_group()
    group.add_argument("--no-forecast",action="store_true")
    group.add_argument("--a64",action="store_true")
    group.add_argument("--a65",action="store_true")
    group.add_argument("--a66",action="store_true")
    group.add_argument("--a67",action="store_true")
    group.add_argument("--a69",action="store_true")
    group.add_argument("--a68",action="store_true")
    p.add_argument("--remember",action="store_true")
    p.add_argument("--dio35",action="store_true")
    args=p.parse_args()
    if args.dio35 and not args.a68:p.error("--dio35 requires --a68")
    if args.remember and not (args.a67 or args.a68 or args.a69):p.error("--remember requires --a67, --a68 or --a69")
    sys.stdin.reconfigure(encoding="utf-8-sig")
    session(ROOT/"08_results/user_memory.sqlite",args.scope,sys.stdin,sys.stdout,forecast=not args.no_forecast,reserved=args.a64,predictive=args.a65,calibrated=args.a66,diagnostic=args.a67,remember=args.remember,resident=args.a68,direct35=args.dio35,storage=args.a69)
