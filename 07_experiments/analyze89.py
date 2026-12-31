"""Reproduce scheduling decisions and align SMART with wall-clock launch markers."""
from datetime import datetime
import sys,json
import stage89,analyze88
from sim82 import export,table

OUT=analyze88.OUT.with_name("pilot89")
MB=2**20

def load_health(folder):
    return [json.loads(line) for line in (folder/"health.jsonl").read_text("utf8").splitlines() if line.endswith("}")]

def main(folder,partial=False):
    def cases():
        for p,m,seed in stage89.cases():
            if not partial or (folder/f"{p}_{m}.json").exists():yield p,m,seed
    analyze88.main(folder,cases,OUT,stage89)
    health=load_health(folder)
    until=0
    phases={x["folder"]:x for x in table(OUT/"phases.csv")}
    io=[]
    probes=[]
    tests=[]
    for p,m,_ in cases():
        doc=json.loads((folder/f"{p}_{m}.json").read_text("utf8"))
        first=doc["servers"][0]
        t0=datetime.fromisoformat(json.loads((folder.parent/first["folder"]/"results.json").read_text("utf8"))["time"]).timestamp()-first["spawn"]
        until=max(until,t0+doc["duration"])
        pinned=set()
        starts=[]
        for d in doc["decisions"]:
            e=d["estimates"]
            if e.get("probe89"):
                probes.append(dict(profile=p,at=d["at"],rule=d["rule"],target=d["target"],
                    projected=e.get("read_projection"),**e["probe89"]))
        for s in doc["servers"]:
            f=folder.parent/s["folder"]
            x=phases[f.name]
            data=json.loads((f/"startup88.json").read_text("utf8"))
            t=datetime.fromisoformat(json.loads((f/"results.json").read_text("utf8"))["time"]).timestamp()
            start=t+s["start"]-s["spawn"]
            end=t+s["healthy"]-s["spawn"]
            if s["model"]=="35B":starts.append(s["begin"])
            verify=s.get("verification","full")
            if verify=="pin":pinned.add(s["model"])
            if verify=="reuse":assert s["model"] in pinned
            samples=[h for h in health if start<=h["ts"]<=end and h.get("temp") is not None]
            def peak(i):
                return max((h["sensors"][i] for h in samples if h["sensors"][i]!=None),default=None)
            a,b=data[0],data[-1]
            dt=b["t"]-a["t"]
            def rate(k):
                return sum(r[k] for r in data[1:])/MB/dt if dt else None
            io.append(dict(profile=p,mode=m,folder=f.name,model=s["model"],verification=verify,
                start=start,end=end,hash_s=x["hash_s"],health_s=x["health"],total=x["total"],flag=x["flag"],
                observed=dt,physical_mib=(b["disk_read"]-a["disk_read"])/MB,
                written_mib=(b["disk_write"]-a["disk_write"])/MB,
                other_read_mibs=rate("other_read"),other_write_mibs=rate("other_write"),
                missed=max(r["unavailable"] for r in data),samples=len(samples),
                initial=samples[0]["temp"] if samples else None,peak=peak(0),peak2=peak(1),
                queue_max=max((r.get("disk_queue") or 0) for r in data)))
        if m in ("A6.8","A6.9"):assert all(b-a>=600 for a,b in zip(starts,starts[2:]))
    export("storage.csv",io,OUT)
    if probes:export("probes.csv",probes,OUT)
    health=[r for r in health if r["ts"]<=until]
    export("health.csv",[dict(ts=h["ts"],temp=h["temp"],second=h["sensors"][1],
        warning=h["warning"],throttle1=h["throttle1"],throttle2=h["throttle2"],
        media_errors=h["media_errors"],errors=h["errors"],
        read_mibs=(h["read"]-a["read"])/MB/(h["ts"]-a["ts"]),
        write_mibs=(h["write"]-a["write"])/MB/(h["ts"]-a["ts"]))
        for a,h in zip(health,health[1:]) if h.get("temp") and h["ts"]>a["ts"]],OUT)
    if len(list(cases()))==8:
        for profile in ("first","second","all"):
            costs=table(OUT/"cost.csv")
            for metric in ("setup","hit","hard_hit","urgent_hit","switches","flagged"):
                def value(m):
                    return sum(float(r[metric]) for r in costs if r["mode"]==m and profile in ("all",r["profile"]))
                a,b=value("A6.8"),value("A6.9")
                tests.append(dict(profile=profile,metric=metric,a68=a,a69=b,delta=b-a))
        export("comparison.csv",tests,OUT)
        for name in ("control","buffer","cold","link"):
            path=folder/(name+".jsonl")
            if not path.exists():continue
            data=[json.loads(line) for line in path.read_text("utf8").splitlines()]
            if name=="link":data=[r for r in data if r["ts"]<=until]
            if data:
                keys=dict.fromkeys(k for r in data for k in r)
                export(name+".csv",[keys|r for r in data],OUT)

if __name__=="__main__":
    main(stage89.stage84.x.ROOT/"08_results"/sys.argv[1],"--partial" in sys.argv)
