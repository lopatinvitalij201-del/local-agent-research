"""Post-grid check near the observed physical transition. Fresh schedules at 0.9/s."""
import sys
from datetime import datetime
import stage82 as ex
from stress82 import Controlled
from quiet82 import Quiet

def cases():
    policies=["A6.2","A6.2-gap","A6.2-8"]
    for i,seed in enumerate([82400,82403]):
        for p in (policies if not i else policies[::-1]):
            yield 100,p,.90,.2,seed,False

def picker(p):
    if p=="A6.2-gap":
        return Quiet("A6.2",3.)
    return Controlled(p)

if __name__=="__main__":
    path=ex.ROOT/"08_results"/(sys.argv[2] if len(sys.argv)>2 else "boundary82_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
    if sys.argv[1]=="audit":
        from analyze82 import audit,OUT
        audit(path,cases,picker,OUT/"boundary")
    elif sys.argv[1]=="run":
        ex.series(path,cases,picker_factory=picker)
    else:raise ValueError("run or audit")
