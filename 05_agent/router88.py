"""Single-resident scheduler with hysteresis, switch budget and deadline escape."""
import math
from collections import deque
from router82 import priority
from router87 import Diagnostic

class Resident(Diagnostic):
    def __init__(self,initial=None):
        super().__init__(initial)
        self.arrived=None
        self.since=0.
        self.moe_starts=deque()
        self.roundtrip_until=0.

    def observe_load(self,model,delay):
        super().observe_load(model,delay)
        self.arrived=model

    def choose(self,pending,now,resident,history,temp,free):
        # Use the first decision after readiness, including any thermal pause.
        if self.arrived:
            self.since=now
            if self.arrived=="8B" and self.delays["35B"]:
                self.roundtrip_until=now+max(120.,4*sum(self.load.values()))
            self.arrived=None
        while self.moe_starts and self.moe_starts[0]<=now-600:
            self.moe_starts.popleft()
        remaining=self.remaining
        job,target,why=super().choose(pending,now,resident,history,temp,free)
        # Require a batch worth the measured outbound and return cost. The
        # quality credit (seconds per complex job) follows the 8.3 convention.
        gain=5+self.service["8B"]-self.service["35B"]
        cost=sum(self.load.values()) if resident=="8B" else self.load["35B"]
        need=max(7,math.ceil(cost/gain)) if gain>0 else math.inf
        self.stats.update(starts600=len(self.moe_starts),age_model=now-self.since,
                          protect=max(0.,self.roundtrip_until-now),
                          break_even=need if math.isfinite(need) else None,proposal=target)
        if target=="expire":return job,target,why
        if target=="35B" and resident!="35B":
            blocked=now<self.roundtrip_until or len(self.moe_starts)>=2
            if blocked or self.stats["batch"]<need:
                self.remaining=remaining
                return job,"8B","stay-budget" if blocked else "stay-cost"
            self.moe_starts.append(now)
        elif resident=="35B" and target=="8B":
            # Reuse the large server for a short queue instead of paying
            # immediate restart cost. Never sleep to enforce a lease.
            first=min(pending,key=priority)
            slack=first.deadline-now
            safe=temp is not None and temp<86 and free is not None and free>=1700
            short=len(pending)<=3 and now-self.since<35
            urgent=first.urgent and slack<=self.load["8B"]+3
            if safe and slack>0 and (short or urgent):
                return job,"35B","keep-urgent" if urgent else "keep-small"
        return job,target,why
