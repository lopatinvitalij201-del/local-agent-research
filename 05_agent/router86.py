"""Causal calibration and time-based reservations for a single local server."""
import math
from collections import defaultdict,deque
from statistics import median
from router85 import ForecastGate,Predictive

def risk(history,now,horizon):
    """Smoothed Poisson probability of an urgent model arrival."""
    n=sum(bool(urgent) for at,urgent in history if now-30<=at<=now)
    return -math.expm1(-(n+.25)*horizon/35)

def radius(values,prior):
    # Rolling absolute errors, finite-sample rank for nominal 80% coverage.
    if len(values)<8:return prior
    return sorted(values)[min(len(values),math.ceil(.8*(len(values)+1)))-1]

class CalibratingGate(ForecastGate):
    def __init__(self,clock):
        super().__init__(clock)
        self.past=defaultdict(lambda:deque(maxlen=64))
        self.incoming=deque()

    def completed(self,i,now):
        # Only observations already returned by the executing server are usable.
        f=self.forecasts[i]
        residual=now-f["base"]
        error=abs(now-f["eta"])
        for category in (f["category"],"*"):
            self.past[f["model"],category,f["busy"]].append((residual,error))

    def adjust(self,j,category,shift,reserve):
        return shift,reserve,{}

    def admit(self,j,category):
        with self.lock:
            now=self.clock()
            while self.incoming and self.incoming[0][0]<now-30:self.incoming.popleft()
            p=risk(self.incoming,now,10.)
            self.incoming.append((now,j.urgent))
            raw,model,service=self.estimate(j,category,now)
            busy=raw-now>10 or len(self.live)>=8
            local=self.past[model,category,busy]
            pooled=self.past[model,"*",busy]
            history=local if len(local)>=12 else pooled
            n=len(history)
            bias=median(r for r,_ in history) if n else 0.
            # Shrink the correction during warm-up and limit its influence.
            shift=bias*n/(n+6)
            shift=max(-.4*(raw-now),min(shift,20.))
            # An urgent request can displace non-urgent work.
            reserve=0 if j.urgent or not busy else p*min(3.,self.cost["8B"]["merge"]/2)
            shift,reserve,extra=self.adjust(j,category,shift,reserve)
            eta=max(now+service*.5,raw+shift+reserve)
            width=radius([e for _,e in history],max(1.,.45*(raw-now)))
            lower=max(now,eta-width)
            upper=eta+width
            # Do not discard a feasible long-deadline job just because the
            # point estimate is slightly late. Keep a bounded grace margin.
            grace=min(width*.25,service,2.) if not j.urgent else 0.
            action="limit" if len(self.live)>=self.limit else "reject" if eta-grace>j.deadline else "accept"
            self.forecasts[j.seq]=dict(at=now,eta=eta,model=model,service=service,depth=len(self.live),
                category=category,action=action,base=raw,low=lower,high=upper,busy=busy,
                count=n,local=len(local),p10=p,shift=shift,reserve=reserve,grace=grace,**extra)
            if action=="accept":
                self.live[j.seq]=j
                self.classes[j.seq]=category
            self.log.append((now,j.seq,action,category))
            return action=="accept"

class Calibrated(Predictive):
    gate_factory=CalibratingGate

    def __init__(self):
        super().__init__()
        self.times=defaultdict(lambda:deque(maxlen=40))
        self.degrees=None
        self.penalty=1.
        self.budget=0.
        self.p=0.

    def observe_service(self,model,delay,multi):
        super().observe_service(model,delay,multi)
        # Same class and same model on both sides of the temperature comparison.
        if multi and self.degrees is not None:
            self.times[model,self.degrees>=83].append(delay)

    def slowdown(self,model,projected):
        cool=self.times[model,False]
        hot=self.times[model,True]
        ratio=1.10
        if len(cool)>=4 and len(hot)>=4:
            ratio=max(1.,min(1.6,median(hot)/max(.05,median(cool))))
        exposure=1. if projected is None else max(0.,min(1.,(projected-80)/6))
        return 1+(ratio-1)*exposure

    def quota(self,per,rush):
        # Protect a fraction of the interval for future urgent work.
        return max(1,int(self.budget/(per*self.penalty*(1+min(1,rush)*.25))))

    def pressure(self,pending,now,pred,cold):
        super().pressure(pending,now,pred,cold)
        if self.penalty>1 and any(j.deadline-now<self.penalty*cold for j in pending):
            self.busy=True

    def choose(self,pending,now,resident,history,temp,free):
        self.degrees=temp
        self.p=risk(history,now,self.load["35B"])
        projected=temp
        if temp is not None and self.last_sensor:
            at,prior=self.last_sensor
            projected=temp+min(3,max(0,5*(temp-prior)/max(1,now-at)))
        self.penalty=self.slowdown(resident or "8B",projected)
        slack=min((j.deadline-now for j in pending if j.preferred!="35B"),default=180.)
        available=max(0.,slack-self.load["8B"]-3-(0 if resident=="35B" else self.load["35B"]))
        self.budget=min(available,80*(1-.65*self.p))
        planned=super().choose(pending,now,resident,history,temp,free)
        self.stats.update(p_urgent=self.p,slowdown=self.penalty,reserve_s=self.budget)
        return planned
