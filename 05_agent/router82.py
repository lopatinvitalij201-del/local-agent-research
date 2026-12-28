"""Online non-preemptive, single-server scheduling. No benchmark IDs or future jobs."""
from dataclasses import dataclass
from math import isfinite
from router81 import optimize, LOAD, MULTI, CREDIT

@dataclass(frozen=True)
class Job:
    seq:int
    arrival:float
    urgent:bool
    max_wait:float
    preferred:str

    def __post_init__(self):
        if self.preferred not in ("4B","8B","35B","L0") or not (
            isfinite(self.arrival) and self.arrival>=0 and isfinite(self.max_wait) and self.max_wait>0):
            raise ValueError("Invalid request")
    @property
    def deadline(self):
        return self.arrival+self.max_wait

def priority(j):
    return (j.deadline,not j.urgent,j.seq)

class Dispatcher:
    def __init__(self,policy):
        if policy not in ("L0+8B","A6.1","A6.2"):
            raise ValueError(policy)
        self.policy=policy
        self.batch=[]

    def pick(self,pending,now,resident):
        if not pending or any(j.arrival>now for j in pending):
            raise ValueError("Pass only ready requests")
        expired=[j for j in pending if j.deadline<=now]
        if expired:
            return min(expired,key=priority),"expire","max-wait"
        if self.policy=="L0+8B":
            j=min(pending,key=lambda x:x.seq)
            return j,("L0" if j.preferred=="L0" else "8B"),"fifo"
        if self.policy=="A6.1":
            # Gate the closed-batch scheduler to the backlog known at this instant.
            live={j.seq:j for j in pending}
            self.batch=[p for p in self.batch if p[0] in live]
            if not self.batch:
                prefs=[j.preferred for j in pending]
                best,_=optimize(prefs.count("4B"),prefs.count("8B"),prefs.count("35B"),resident)
                targets={"L0":"L0","4B":best["read"],"8B":"8B","35B":best["multi"]}
                self.batch=[(j.seq,m) for m in ["L0",*best["order"]] for j in pending if targets[j.preferred]==m]
            seq,target=self.batch.pop(0)
            return live[seq],target,"snapshot"
        return self.dynamic(pending,now,resident)

    def dynamic(self,pending,now,resident):
        direct=[j for j in pending if j.preferred=="L0"]
        if direct:
            return min(direct,key=priority),"L0","immediate"
        hard=sorted((j for j in pending if j.preferred=="35B"),key=priority)
        normal=sorted((j for j in pending if j.preferred!="35B"),key=priority)
        first=min(pending,key=priority)
        rush=[j for j in pending if j.urgent or j.deadline-now<=15]
        if resident=="35B" and hard:
            if not normal or normal[0].deadline-now>LOAD["8B"]+MULTI["35B"]+3:
                return hard[0],"35B","reuse-moe"
        if rush:
            chosen=min(rush,key=priority)
            if first.deadline-now<=5:chosen=first
            return chosen,"8B","urgent-or-aging"
        if normal:
            # Don't defer a complex job beyond a feasible switch window.
            if hard and hard[0].deadline-now<LOAD["35B"]+MULTI["35B"]+5:
                return hard[0],"8B","wait-protection"
            return normal[0],"8B","drain-ordinary"
        extra=LOAD["35B"]-(LOAD["8B"] if resident is None else 0)
        worthwhile=extra<=len(hard)*(CREDIT-MULTI["35B"]+MULTI["8B"])
        feasible=all(now+LOAD["35B"]+(i+1)*MULTI["35B"]+3<=j.deadline for i,j in enumerate(hard))
        if worthwhile and feasible:
            return hard[0],"35B","batch-fits"
        return hard[0],"8B","small-or-tight"
