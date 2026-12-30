"""Load monitoring and forecasting. No future schedule or reference answers."""
from collections import deque,defaultdict
from statistics import median
from pathlib import Path
import math,json,os,time
from router86 import Calibrated,CalibratingGate

WORK=dict(archive=.87,read=1.07,write=2.89,merge=5.32,complex=1.24)

def anomaly(previous,seconds):
    return seconds>30 or (len(previous)>=3 and seconds>2*median(previous))

def phases(server,previous):
    start=server["begin"]
    stop=previous["stop"] if previous else start
    exited=previous["exited"] if previous else start
    stamps=[start,stop,exited,server["start"],server["hash_begin"],server["hash_end"],
            server["spawn"],server["created"],server["healthy"],server["ready"]]
    if sorted(stamps)!=stamps:raise ValueError("Non-monotone server markers")
    unload=exited-stop
    check=server["hash_end"]-server["hash_begin"]
    create=server["created"]-server["spawn"]
    wait=server["healthy"]-server["created"]
    duration=server["ready"]-start
    return dict(unload=unload,hash_s=check,spawn=create,health=wait,
                other=duration-unload-check-create-wait,total=duration)

class Demand:
    """Online binned probability with delayed labels and a decaying history."""
    def __init__(self):
        self.recent=deque()
        self.pending=deque()
        self.bins=defaultdict(lambda:deque(maxlen=80))
        self.total=0.
        self.last=-1.

    def observe(self,at,category):
        if at<self.last:raise ValueError("Out-of-order admission")
        self.last=at
        # Do not learn the label for a window until its right edge is past.
        while self.pending and self.pending[0][0]<at:
            _,key,base=self.pending.popleft()
            self.bins[key].append(int(self.total-base>10+1e-8))
        weight=WORK[category]
        self.total+=weight
        self.recent.append((at,weight))
        while self.recent and self.recent[0][0]<=at-10:self.recent.popleft()
        work=sum(w for _,w in self.recent)
        fast=sum(w for a,w in self.recent if a>at-3)
        # Bound the effect of one expensive request on the short-term trend.
        index=.6*work+.4*min(30,fast*10/3)
        key=(min(5,int(index/5)),len(self.recent)>=5,fast>=work*.55)
        prior=1/(1+math.exp((10-index)/4))
        history=self.bins[key]
        prob=(6*prior+sum(history))/(6+len(history))
        self.pending.append((at+10,key,self.total))
        return dict(overload=prob,previous_work=work,fast_work=fast,learned=len(history))

class LoadGate(CalibratingGate):
    def __init__(self,clock):
        super().__init__(clock)
        self.demand=Demand()

    def adjust(self,j,category,shift,reserve):
        state=self.demand.observe(j.arrival,category)
        # Apply the full A6.6 correction only under projected pressure.
        scale=min(1,max(0,(state["overload"]-.25)/.5))
        return scale*shift,scale*reserve,dict(**state,correction_weight=scale)

class Diagnostic(Calibrated):
    def __init__(self,initial=None):
        super().__init__()
        self.delays=defaultdict(list)
        self.flag=False
        self.hold_until=0.
        self.initial=initial
        if initial:
            self.load.update(initial["load"])
            for m in self.load:self.service[m]=initial["cost"][m]["complex"]
            self.ordinary=initial["cost"]["8B"]["write"]

    def gate_factory(self,clock):
        gate=LoadGate(clock)
        if self.initial:
            gate.load.update(self.initial["load"])
            for m in gate.cost:gate.cost[m].update(self.initial["cost"][m])
        return gate

    def observe_load(self,model,delay):
        prior=self.delays[model]
        alert=anomaly(prior,delay)
        self.flag=self.flag or alert
        prior.append(delay)
        super().observe_load(model,min(delay,2*self.load[model]) if alert else delay)

    def pressure(self,pending,now,pred,cold):
        super().pressure(pending,now,pred,cold)
        if now<self.hold_until:self.busy=True

    def choose(self,pending,now,resident,history,temp,free):
        if self.flag:
            self.hold_until=now+90
            self.flag=False
        chosen=super().choose(pending,now,resident,history,temp,free)
        self.stats["hold_s"]=max(0.,self.hold_until-now)
        return chosen

def load_profile(path,fingerprint,now=None):
    now=time.time() if now is None else now
    try:
        data=json.loads(Path(path).read_text("utf8"))
        if data["fingerprint"]!=fingerprint or not 0<=now-data["time"]<=86400:return None
        for m in ("8B","35B"):
            for v in [data["load"][m],*(data["cost"][m][k] for k in WORK)]:
                if type(v) not in (int,float) or not math.isfinite(v) or not 0<v<=180:return None
            if set(data["cost"][m])!=set(WORK):return None
        if set(data["load"])!={"8B","35B"}:return None
        return data
    except (OSError,KeyError,TypeError,ValueError):return None

def save_profile(path,fingerprint,load,cost):
    # Only numeric performance priors, no requests, answers or identifiers.
    path=Path(path)
    tmp=path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(dict(fingerprint=fingerprint,time=time.time(),load=load,cost=cost)),"utf8")
    tmp.replace(path)
