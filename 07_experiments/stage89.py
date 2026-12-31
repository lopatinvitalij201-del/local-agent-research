"""Replay one identical nonperiodic trace in opposite orders."""
import sys
import stage88,stage84
import telemetry88

MODES=("A6.3","A6.7","A6.8","A6.9")
def cases():
    for p in ("first","second"):
        for m in (MODES if p=="first" else MODES[::-1]):
            yield p,m,88001

def generate(p):return stage88.generate("first")
def schedule(p):return generate(p)[0]

if __name__=="__main__":
    telemetry88.Trace.system_io=True
    stage84.run(stage84.x.ROOT/"08_results"/sys.argv[1],sys.argv[2] if len(sys.argv)>2 else None,
                series=cases,schedule_fn=schedule,profile_startup=True,probe_includes_open=True)
