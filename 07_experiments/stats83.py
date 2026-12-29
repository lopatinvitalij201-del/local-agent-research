"""Summarize measurements and compare forecast error with a fixed window."""
import json,csv,statistics as st
from analyze83 import OUT,exp,p95,export

def read(path):
    with path.open(encoding="utf-8-sig") as f:return list(csv.DictReader(f))
def summarize(sub):
    l0=[float(r["latency"]) for r in sub if r["preferred"]=="L0"]
    cpu=[r for r in sub if r["cpu"]=="1"]
    hard=[r for r in sub if r["preferred"]=="35B"]
    hits=lambda rows:sum(int(x["hit"]) for x in rows)
    return dict(n=len(sub),hit=hits(sub),expired=sum(x["reason"]=="EXPIRED" for x in sub),
        late=sum(int(x["ok"])-int(x["hit"]) for x in sub),cpu=len(cpu),cpu_hit=hits(cpu),
        hard=len(hard),hard_hits=hits(hard),l0_p95_ms=round(p95(l0)*1000,3),l0=len(l0),
        l0_hit=hits([x for x in sub if x["preferred"]=="L0"]),
        urgent=hits([x for x in sub if x["urgent"]=="1"]),
        start=sum(int(x["startup"]) for x in sub),process=sum(int(x["process_start"]) for x in sub),
        http=sum(int(x["inference"]) for x in sub))

def main():
    rows=read(OUT/"events.csv")
    modes=["A6.2","CPU","A6.3"]
    data=[dict(mode=m,**summarize([x for x in rows if x["mode"]==m])) for m in modes]
    export("totals.csv",data,OUT)
    cap=read(OUT/"capacity/events.csv")
    curve=[dict(rate=rate,**summarize([x for x in cap if x["profile"].split("_")[1]==rate]))
          for rate in sorted({x["profile"].split("_")[1] for x in cap},key=float)]
    export("curve.csv",curve,OUT)
    forecasts=[]
    for profile in ("uniform","paced"):
        xs=[float(x["arrival"]) for x in rows if x["mode"]=="A6.3" and x["profile"]==profile and x["cpu"]=="0"]
        pred=[x for x in read(OUT/"forecast.csv") if x["profile"]==profile]
        horizon={float(x["at"]):float(x["horizon"]) for x in read(OUT/"decisions.csv") if x["profile"]==profile}
        for x in pred:
            t=float(x["at"])
            actual=int(x["actual"])
            steady=horizon[t]*sum(t-15<=a<=t for a in xs)/15
            forecasts.append(dict(profile=profile,at=t,actual=actual,forecast=float(x["forecast"]),
                constant=steady,error=abs(actual-float(x["forecast"])),error_constant=abs(actual-steady)))
    export("errors.csv",forecasts,OUT)
    for p in ("uniform","paced"):
        print(p,"MAE current, steady",*[round(st.mean(x[k] for x in forecasts if x["profile"]==p),3)
                                      for k in ("error","error_constant")])
    for f in [OUT,OUT/"waves",OUT/"capacity"]:
        ss=read(f/"servers.csv")
        print(f.name,len(ss),max(float(x["peak"]) for x in ss),min(float(x["min_free"]) for x in ss),
              sum(int(x["thermal"]) for x in ss),sum(int(x["measured"]) for x in ss))
if __name__=="__main__":main()
