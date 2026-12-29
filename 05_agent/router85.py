"""Admission by predicted completion time. All clock values are monotonic seconds."""
import threading
from router82 import priority
from router84 import Reserved

def kind(job,task):
    # Public input shape only, without task IDs or answers.
    if job.preferred=="35B":return "complex"
    if task["interface"]=="archive":return "archive"
    if not task["slots"]:return "read"
    return "merge" if len(task["files"])>1 else "write"

class ForecastGate:
    """A single ordered ledger for the input thread and the server."""
    limit=96 # emergency bound, including the executing job
    def __init__(self,clock):
        self.clock=clock
        self.lock=threading.Lock()
        self.log=[]
        self.live={}
        self.classes={}
        self.forecasts={}
        self.model=None
        self.switch=None
        self.running=None
        self.skips=0
        self.load={"8B":5.24,"35B":20.22}
        self.cost={"8B":dict(archive=.87,read=1.07,write=2.89,merge=5.32,complex=1.24),
                   "35B":dict(archive=2.,read=2.5,write=6.,merge=10.,complex=2.70)}

    def estimate(self,job,category,now):
        # Conditional forecast: no unseen arrivals, and no new speculative switches
        # except an isolated large group when the server is idle.
        queue=list(self.live.values())+[job]
        model=self.model or "8B"
        t=now
        skips=self.skips
        if self.switch:
            model,since=self.switch
            t+=max(.1,self.load[model]-(now-since))
        elif self.model is None:
            t+=self.load[model]
        if self.running:
            i,since=self.running
            active=self.live[i]
            t+=max(.05,self.cost[model][self.classes[i]]-(now-since))
            queue.remove(active)
            skips=0 if active.preferred=="35B" else min(2,skips+1)
        if model=="8B" and self.model=="8B" and not self.switch and len(queue)>=10 and all(
                j.preferred=="35B" and j.deadline-t>self.load["35B"]+len(queue)*self.cost["35B"]["complex"]+3 for j in queue):
            model="35B"
            t+=self.load[model]
        while queue:
            first=min(queue,key=priority)
            hard=[j for j in queue if j.preferred=="35B"]
            oldest=min(hard,key=lambda j:(j.arrival,j.seq)) if hard else None
            if model=="35B" and not hard:
                t+=self.load["8B"]
                model="8B"
            selected=first
            if oldest and (skips>=2 or (model=="35B" and not first.urgent)):
                selected=oldest
            queue.remove(selected)
            key=category if selected==job else self.classes[selected.seq]
            duration=self.cost[model][key]
            if selected==job:return t+duration,model,duration
            if t>=selected.deadline:continue
            t+=duration
            skips=0 if selected.preferred=="35B" else min(2,skips+1)
        raise RuntimeError("candidate missing")

    def admit(self,j,category):
        with self.lock:
            now=self.clock()
            eta,m,service=self.estimate(j,category,now)
            action="limit" if len(self.live)>=self.limit else "reject" if eta>j.deadline else "accept"
            self.forecasts[j.seq]=dict(at=now,eta=eta,model=m,service=service,depth=len(self.live),
                                       category=category,action=action)
            if action=="accept":
                self.live[j.seq]=j
                self.classes[j.seq]=category
            self.log.append((now,j.seq,action,category))
            return action=="accept"

    def completed(self,i,now):
        pass

    def update(self,event,i,value):
        with self.lock:
            now=self.clock()
            self.log.append((now,i,event,value))
            if event=="switch":
                self.switch=(value,now)
            elif event=="ready":
                m,start=self.switch
                assert value==m
                self.load[m]=.5*(self.load[m]+now-start)
                self.model=m
                self.switch=None
            elif event=="start":
                assert self.running is None and self.model==value
                self.running=(i,now)
            elif event=="release":
                job=self.live.pop(i)
                key=self.classes.pop(i)
                if value is not None:
                    assert self.running[0]==i
                    self.completed(i,now)
                    costs=self.cost[self.model]
                    costs[key]=.75*costs[key]+.25*max(.05,value)
                    self.skips=0 if job.preferred=="35B" else min(2,self.skips+1)
                    self.running=None
            else:raise ValueError(event)

class Predictive(Reserved):
    gate_factory=ForecastGate

    def __init__(self):
        super().__init__()
        self.last_sensor=None

    def pressure(self,pending,now,pred,cold):
        # Switch to deadline order when work (in seconds) threatens slack.
        work=0.
        tight=False
        for j in sorted(pending,key=priority):
            work+=self.service["8B"] if j.preferred=="35B" else self.ordinary
            if now+work+3>=j.deadline:tight=True
        if tight or work>=cold or work+pred*self.ordinary>=2*cold:self.busy=True
        elif work<.7*cold:self.busy=False
        # An isolated long-deadline group can use the MoE despite a recent burst.
        if not tight and all(j.preferred=="35B" for j in pending) and work<cold*2:
            self.busy=False

    def choose(self,pending,now,resident,history,temp,free):
        # Project a short rising trend. A cooling trend never bypasses a sensor limit.
        projected=temp
        if temp is not None:
            if self.last_sensor:
                at,prior=self.last_sensor
                projected=temp+min(3,max(0,5*(temp-prior)/max(1,now-at)))
            self.last_sensor=(now,temp)
        result=super().choose(pending,now,resident,history,projected,free)
        self.stats["temp"]=temp
        self.stats["projected"]=projected
        return result
