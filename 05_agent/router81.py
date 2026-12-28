"""Single-server planning over an explicitly independent, closed request batch."""
from dataclasses import asdict
from itertools import product
import router8

# Stage 8 medians, seconds including local integrity checks.
LOAD={"4B":6.1824,"8B":9.6447,"35B":31.7446}
READ={"4B":.70265,"8B":1.06981}
MULTI={"8B":1.15646,"35B":3.00144}
CREDIT=5.0

def optimize(reads,ordinary,complex_count,resident=None,credit=CREDIT):
    """Compare complete placements; one contiguous block per used language model."""
    if min(reads,ordinary,complex_count,credit)<0 or resident not in (None,*LOAD):
        raise ValueError("Invalid workload")
    choices=[]
    for small,large in product(("8B","4B") if reads else ("8B",),
                               ("8B","35B") if complex_count else ("8B",)):
        used=set()
        if reads:used.add(small)
        if ordinary:used.add("8B")
        if complex_count:used.add(large)
        order=sorted(used,key=lambda m:(m!=resident,list(LOAD).index(m)))
        load=sum(LOAD[m] for m in order if m!=resident)
        # Common ordinary work cancels in every comparison.
        cost=load+reads*READ[small]+complex_count*MULTI[large]
        score=cost-(credit*complex_count if large=="35B" else 0)
        choices.append(dict(read=small,multi=large,order=order,load=load,variable_s=cost,score=score))
    return min(choices,key=lambda c:(c["score"],len(c["order"]))),choices

def plan(public,db,resident=None,credit=CREDIT):
    # Access only public inputs. The caller certifies no inter-request dependencies.
    rules=[]
    for t in public:
        a=db.archive(t["scope"]) if t["interface"]=="archive" else {}
        d=router8.select(t["prompt"],t["interface"],t["files"],t["slots"],a,db.encoder.tokenizer,resident)
        rules.append(d)
    preferred=[r.target for r in rules]
    best,alts=optimize(preferred.count("4B"),preferred.count("8B"),preferred.count("35B"),resident,credit)
    placement={"L0":"L0","4B":best["read"],"8B":"8B","35B":best["multi"]}
    schedule=[]
    prior=resident
    for model in ["L0"]+best["order"]:
        for index,r in enumerate(rules):
            if placement[r.target]!=model:continue
            rule={"4B":"cost-read","35B":"cost-multiple"}.get(r.target,r.rule)
            schedule.append((index,router8.Decision(model,rule,prior,r.tokens)))
            if model!="L0":prior=model
    return schedule,dict(credit=credit,preferred=preferred,best=best,alternatives=alts)
