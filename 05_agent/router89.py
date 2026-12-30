"""Check direct I/O before paying for model eviction."""
from router88 import Resident

class StorageAware(Resident):
    def __init__(self,initial=None,probe=None):
        super().__init__(initial)
        self.probe=probe
        self.retry_at=0.
        self.attempts=0

    def choose(self,pending,now,resident,history,temp,free):
        remaining=self.remaining
        j,target,rule=super().choose(pending,now,resident,history,temp,free)
        if target!="35B" or resident=="35B":return j,target,rule
        if now<self.retry_at:
            reason="io-hold"
        else:
            sample=self.probe(self.attempts) if self.probe else None
            self.attempts+=1
            self.stats["probe89"]=sample
            rate=sample and sample["mib_s"]
            if rate is None:return j,target,rule
            # One weight pass at minimum. A short probe is only a risk indicator.
            lower=10864/max(1,rate)
            self.stats["read_projection"]=lower
            if lower<=max(30,1.6*self.load["35B"]) and lower+sample["seconds"]+self.service["35B"]<j.deadline-now:
                return j,target,rule
            self.retry_at=now+min(120,max(30,lower))
            reason="io-slow"
        self.stats["io_hold"]=self.retry_at-now
        self.moe_starts.pop()
        self.remaining=remaining
        return j,"8B",reason
