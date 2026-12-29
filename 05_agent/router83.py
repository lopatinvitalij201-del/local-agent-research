"""Hardware-aware online dispatcher. Inputs contain observed arrivals only."""
import math
import re
import pilot
from router82 import priority

def field_read(task):
    """One exact key=value field via the existing read-only sandbox, or no decision."""
    if task["interface"]!="files" or task["slots"] or len(task["files"])!=1:
        return None
    m=re.fullmatch(r"Прочитай ([a-z][a-z0-9_]*) и верни только значение поля «([^«»=\n]+)»[.]?",task["prompt"],re.I)
    if not m or m[1] not in task["files"]:return None
    call=dict(tool="read_text",args={"file":m[1]})
    try:
        receipt=pilot.Sandbox(task).invoke(call)
    except pilot.Fault:
        return None
    if receipt["truncated"]:return None
    values=[]
    for line in receipt["text"].splitlines():
        if not line.strip():continue
        key,sep,v=line.partition("=")
        if not sep or not key.strip() or not v.strip():return None
        if key.strip().casefold()==m[2].strip().casefold():values.append(v.strip())
    if len(values)!=1:return None
    return dict(status="finish",text=values[0],output={},trace=[dict(call=call,result=receipt)],
                calls=1,tin=0,tout=0)

class Adaptive:
    def __init__(self):
        # Prior delays (seconds) from stage 8.2 and conservative decoding estimates.
        self.load={"8B":5.24,"35B":20.22}
        self.service={"8B":1.2,"35B":3.0}
        self.remaining=0
        self.stats={}

    def observe_load(self,model,delay):
        self.load[model]=.5*self.load[model]+.5*delay

    def observe_service(self,model,delay,multi):
        if multi:
            self.service[model]=.7*self.service[model]+.3*delay
        if model=="35B":self.remaining=max(0,self.remaining-1)

    @staticmethod
    def predict(history,now,horizon):
        # Window intensity with inactivity decay. History excludes CPU-only requests.
        recent=[x for x in history if now-15<=x[0]<=now]
        if not recent:return 0.,0.
        scale=horizon/15*math.exp(-(now-recent[-1][0])/3)
        return len(recent)*scale,sum(int(x[1]) for x in recent)*scale

    def choose(self,pending,now,resident,history,temp,free):
        hard=sorted((j for j in pending if j.preferred=="35B"),key=priority)
        other=sorted((j for j in pending if j.preferred!="35B"),key=priority)
        first=min(pending,key=priority)
        back=self.load["8B"]
        cold=self.load["35B"]
        cost=0 if resident=="35B" else cold
        predicted,rush=self.predict(history,now,cold)
        per=max(.3,self.service["35B"])
        premium=5.+self.service["8B"]-per
        incremental=max(0,cost-(back if resident is None else 0))
        minimum=max(1,math.ceil(incremental/premium)) if premium>0 else None
        safe=0
        for i,j in enumerate(hard):
            if now+cost+(i+1)*per+3>j.deadline:break
            safe+=1
        # Limit the share of a busy interval reserved for one model.
        cap=max(1,int(80/(per*(1+min(2,rush)))))
        if temp is None or free is None or temp>=86 or free<5700:
            cap=0 if resident!="35B" else min(2,cap)
        elif temp>=82 or free<6400:
            cap=min(cap,12)
        batch=min(cap,safe)
        self.stats=dict(temp=temp,ram=free,forecast=predicted,urgent_forecast=rush,horizon=cold,
            load8=back,gen8=self.service["8B"],gen35=per,minimum=minimum,safe=safe,cap=cap,batch=batch)
        if first.deadline<=now:return first,"expire","max-wait"
        if resident=="35B" and hard:
            if not other and self.remaining<=0:
                self.remaining=min(len(hard),max(1,batch))
            if not other or (self.remaining and other[0].deadline-now>back+per+3 and not other[0].urgent):
                return hard[0],"35B","resident"
        urgent=[j for j in pending if j.urgent or j.deadline-now<15]
        if urgent:return min(urgent,key=priority),"8B","deadline"
        if other:
            if hard and hard[0].deadline-now<cold+per+5:return hard[0],"8B","reserve"
            return other[0],"8B","ordinary"
        if predicted>=1 or rush>.2:return first,"8B","arrivals"
        if not cap:return first,"8B","resources"
        if minimum is None or batch<minimum:return first,"8B","cost-or-limit"
        self.remaining=batch
        return first,"35B","adaptive-batch"


class Reactive(Adaptive):
    """Identical policies with the arrival estimate disabled."""
    @staticmethod
    def predict(history,now,horizon):
        return 0.,0.
