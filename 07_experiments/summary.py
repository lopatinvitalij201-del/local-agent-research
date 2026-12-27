"""Summarize one successful run per model without pooling different profiles."""
import argparse
import json
from pathlib import Path
from statistics import median

def summary(path):
    data = json.loads((path/"results.json").read_text(encoding="utf8"))
    if not data.get("completed") or data.get("sensor_error"):
        raise ValueError(f"Incomplete run {path}")
    rows = data["rows"]
    tasks = ("peak","extract","missing","filter")
    groups = {t:[r for r in rows if r["task"]==t] for t in (*tasks,"report")}
    for t, group in groups.items():
        if [r["repeat"] for r in group] != [1,2,3]:
            raise ValueError(f"Expected three repeats: {path}, {t}")
    samples = json.loads((path/"samples.json").read_text())
    reports = groups["report"]
    memory = data["memory_MiB"]
    return {
        "run":path.name, "model":data["model"],"ready_s":data["ready_s"],
        "generation_tps":round(median(r["timings"]["predicted_per_second"] for r in reports),2),
        "report_s":round(median(r["seconds"] for r in reports),3),
        "report_tokens":[r["usage"]["completion_tokens"] for r in reports],
        "report_finish":[r["finish"] for r in reports],
        "exact_matches":{t:sum(r["match"] for r in groups[t]) for t in tasks},
        "all_three":sum(all(r["match"] for r in groups[t]) for t in tasks),
        "max_gpu_C":data["max_gpu_C"],"placement":data["placement"],
        "swap_increase_MiB":round(memory["swap_peak"]-memory["swap_start"],1),
        "samples":len(samples),**memory,
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("runs",nargs="+",type=Path)
    args = parser.parse_args()
    print(json.dumps([summary(p) for p in args.runs],indent=2))
