"""Bounded model admission and a service reservation for the oldest hard job."""
from threading import Lock
from router83 import Adaptive
from router82 import priority

class Gate:
    # Count the inbox, pending list and job being served together.
    limit=24
    protected=6

    def __init__(self,clock):
        self.clock=clock
        self.live=set()
        self.log=[]
        self.lock=Lock()

    def admit(self,j):
        with self.lock:
            cap=self.limit if j.urgent or j.preferred=="35B" else self.limit-self.protected
            accepted=len(self.live)<cap
            if accepted:self.live.add(j.seq)
            self.log.append((self.clock(),j.seq,"accept" if accepted else "reject",len(self.live)))
            return accepted

    def release(self,j):
        with self.lock:
            self.live.remove(j.seq)
            self.log.append((self.clock(),j.seq,"release",len(self.live)))

class Reserved(Adaptive):
    gate_factory=Gate

    def __init__(self):
        super().__init__()
        self.skips=0
        self.fresh=False
        self.busy=False
        self.ordinary=1.6

    def observe_load(self,model,delay):
        super().observe_load(model,delay)
        self.fresh=True

    def observe_service(self,model,delay,multi):
        super().observe_service(model,delay,multi)
        self.skips=0 if multi else min(2,self.skips+1)
        if not multi and model=="8B":
            self.ordinary=.7*self.ordinary+.3*delay
        self.fresh=False

    def quota(self,per,rush):
        return max(1,int(80/(per*(1+min(2,rush)))))

    def pressure(self,pending,now,pred,cold):
        n=len(pending)
        if n>=18 or (n>=10 and pred*self.ordinary>cold):self.busy=True
        elif n<=7:self.busy=False

    def choose(self,pending,now,resident,history,temp,free):
        first=min(pending,key=priority)
        hard=sorted((j for j in pending if j.preferred=="35B"),key=lambda j:(j.arrival,j.seq))
        plain=sorted((j for j in pending if j.preferred!="35B"),key=priority)
        cold=self.load["35B"]
        per=max(.3,self.service["35B"])
        pred,rush=self.predict(history,now,cold)
        self.pressure(pending,now,pred,cold)
        age=now-hard[0].arrival if hard else 0.
        cost=0 if resident=="35B" else cold
        safe=0
        for i,h in enumerate(hard):
            if now+cost+(i+1)*per+3>h.deadline:break
            safe+=1
        cap=self.quota(per,rush)
        if temp is None or free is None or temp>=86 or free<5700:cap=0
        elif temp>=82 or free<6400:cap=min(cap,12)
        batch=min(safe,cap)
        minimum=4 if age>=15 else 7
        self.stats=dict(temp=temp,ram=free,forecast=pred,urgent_forecast=rush,horizon=cold,
            load8=self.load["8B"],gen8=self.service["8B"],gen35=per,minimum=minimum,safe=safe,
            cap=cap,batch=batch,skips=self.skips,age=age,busy=self.busy)
        if first.deadline<=now:return first,"expire","max-wait"
        due=hard and self.skips>=2
        urgent=first.urgent or first.deadline-now<15
        # A fresh server always does useful work before another change.
        if resident=="35B":
            if hard and (due or not plain or self.remaining and not self.busy and not urgent):
                return hard[0],resident,"quota" if due else "moe-batch"
            if self.fresh or (urgent and not self.busy and self.remaining):
                return first,resident,"ready"
            return (hard[0] if due else first),"8B","drain"
        # Preserve slack for other queued work when starting the large model.
        guard=all(now+cold+batch*per+self.load["8B"]+3+(i+1)*self.ordinary<=j.deadline
                  for i,j in enumerate(plain))
        if (not self.fresh and not self.busy and not urgent and batch>=minimum and guard
                and (not plain or age>=15) and (pred<1 or age>=15 or batch>=10)):
            self.remaining=batch
            return hard[0],"35B","reserve-moe"
        if due:return hard[0],"8B","quota"
        if urgent:return first,"8B","deadline"
        if hard and (not plain or age>=15 and not self.busy):
            return hard[0],"8B","age"
        return (first if self.busy else plain[0]),"8B","drain" if self.busy else "ordinary"
