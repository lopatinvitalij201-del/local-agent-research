"""Exploratory two-stage evaluation of a recently-active-stream guard."""
import statistics as st
from sim82 import trial,stream,export,router82

class Quiet(router82.Dispatcher):
    def __init__(self,policy,quiet=3.):
        super().__init__(policy)
        self.quiet=quiet
        self.last=-float("inf")
    def pick(self,pending,now,resident):
        self.last=max(self.last,max(j.arrival for j in pending))
        j,target,rule=super().pick(pending,now,resident)
        if rule=="batch-fits" and now-self.last<self.quiet:
            return j,"8B","recent-arrival"
        return j,target,rule

def run():
    rows=[]
    for phase in ("explore","check"):
        for rate in (.8,.85,.9,.95,1.,1.25,2.):
            for burst in (False,True):
                for delay in ([0.,1.,3.,6.] if phase=="explore" else [0.,3.]):
                    trials=[]
                    for i in range(40):
                        seed=(1000000 if phase=="explore" else 2000000)+i
                        spec=stream(100,rate,.2,seed,burst)
                        trials.append(trial(spec,"A6.2",seed,dispatch_cls=lambda p:Quiet(p,delay)))
                    mean=lambda k:st.mean(t[k] for t in trials)
                    rows.append(dict(phase=phase,rate=rate,burst=int(burst),gap=delay,
                        ontime_pct=round(mean("ontime"),3),urgent_pct=round(5*mean("urgent_hit"),3),
                        loads=round(mean("loads"),3),moe=round(mean("moe"),2),seconds=round(mean("duration"),3)))
    export("quiet.csv",rows)
if __name__=="__main__":run()
