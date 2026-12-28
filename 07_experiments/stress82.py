"""Paired physical stress profiles. Same prompt sequence and generation seed."""
from datetime import datetime
import sys
import stage82 as ex

class Controlled(ex.router82.Dispatcher):
    def __init__(self,policy):
        self.disable=policy=="A6.2-8"
        super().__init__("A6.2" if self.disable else policy)
    def pick(self,pending,now,resident):
        j,m,rule=super().pick(pending,now,resident)
        if self.disable and m=="35B":
            return j,"8B","ablation-no-moe"
        return j,m,rule

def cases():
    for i,(rate,share,burst) in enumerate(((.75,.2,False),(1.,.2,False),(1.25,.2,False),(2.,.2,False),(2.,.5,True))):
        pair=["A6.2","A6.2-8"]
        for policy in (pair[::-1] if i%2 else pair):
            yield 100,policy,rate,share,82100+3*(i+1),burst

def inputs(n,rate,share,seed,burst):
    # Case IDs increment by three to keep the exact generation seed.
    return ex.stream(n,rate,share,82100,burst)

if __name__=="__main__":
    path=ex.ROOT/"08_results"/(sys.argv[2] if len(sys.argv)>2 else "stress82_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
    if sys.argv[1]=="audit":
        from analyze82 import audit,OUT
        audit(path,cases,Controlled,OUT/"stress",inputs)
    elif sys.argv[1]=="run":
        ex.series(path,cases,regen=inputs,picker_factory=Controlled)
    else:raise ValueError("run or audit")
