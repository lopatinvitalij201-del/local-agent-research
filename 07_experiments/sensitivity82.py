"""Out-of-grid event profiles and sensitivity to load cost, with paired bootstraps."""
from sim82 import trial,stream,export,summary
import random
import statistics as st
def run():
    rows=[]
    for n in [50,100]:
        for rate in [.75,.8,.85,.9,.95,1.,1.25,2.]:
            for share,burst in ((.2,False),(.2,True),(.5,False),(.5,True)):
                for scale in ([.7,1.,1.3] if share==.2 and not burst else [1.]):
                    obs=[]
                    for k in range(50):
                        seed=920000+n*100+k
                        specs=stream(n,rate,share,seed,burst)
                        obs.append({p:trial(specs,p,seed,scale) for p in ("A6.2","A6.2-8")})
                    r=summary(n,rate,share,"A6.2",obs)
                    diffs=[(x["A6.2"]["ontime"]-x["A6.2-8"]["ontime"])*100/n for x in obs]
                    rng=random.Random(20261227)
                    samples=sorted(sum(rng.choices(diffs,k=50))/50 for _ in range(2000))
                    r.update(burst=int(burst),load_multiplier=scale,lo=round(samples[49],3),hi=round(samples[1949],3),
                             delta_time=round(st.mean(x["A6.2"]["duration"]-x["A6.2-8"]["duration"] for x in obs),3))
                    rows.append(r)
    export("sensitivity.csv",rows)
if __name__=="__main__":run()
