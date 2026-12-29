"""Aggregate NVML event flags by physical server, including startup samples."""
import json
from pathlib import Path
import pynvml as nv
from sim82 import table,export,OUT,ROOT
def main():
    rows=[]
    for series in (OUT,OUT/"stress",OUT/"boundary"):
        for server in table(series/"servers.csv"):
            samples=json.loads((ROOT/"08_results"/server["folder"]/"samples.json").read_text("utf8"))
            flags=[x[7] for x in samples if x[7] is not None]
            rows.append(dict(series=series.name,folder=server["folder"],policy=server["policy"],
                      model=server["model"],peak_C=server["peak_C"],samples=len(samples),measured=len(flags),
                      software=sum(bool(v&nv.nvmlClocksEventReasonSwThermalSlowdown) for v in flags),
                      hardware=sum(bool(v&nv.nvmlClocksEventReasonHwThermalSlowdown) for v in flags)))
    export("thermal.csv",rows)
if __name__=="__main__": main()
