"""Local stage 3 smoke benchmark. Run using .venv/Scripts/python."""
import argparse
import hashlib
import json
import socket
import re
import sys
import subprocess
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import psutil
import pynvml as nv

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / "03_environment"
BIN = ENV / "runtime/bin/llama-server.exe"
MODELS = dict(zip(["4B", "8B", "35B"], json.loads((ENV / "assets.json").read_text("utf8"))[2:], strict=True))
TASKS = [
    ("peak", "Нагрузка по часам в Мбит/с: 08:00 — 61, 09:00 — 92, 10:00 — 74. В какой час был пик? Верни только время в формате ЧЧ:ММ.", "09:00"),
    ("extract", 'Из заметки «Завтра Марина проверит отчёт по сети» извлеки исполнителя и действие. Верни только JSON с ключами name и action. Действие запиши одним глаголом точно как в заметке.', {"name":"Марина","action":"проверит"}),
    ("missing", "Заявка: «Поставь встречу на пятницу». Для регистрации нужны день и время. Если данных достаточно, ответь ГОТОВО, иначе ответь УТОЧНИТЬ. Одно слово.", "УТОЧНИТЬ"),
    ("filter", "По строкам А=18, Б=20, В=27, Г=21 выбери только значения строго больше 20. Верни буквы строк в исходном порядке через запятую без пробелов.", "В,Г"),
    ("report", "Напиши на русском языке отчёт из пяти подробных предложений о суточной нагрузке сети. Утром было 60 Мбит/с, днём 85, вечером 95, ночью 15. Сопоставь периоды, укажи максимум и минимум.", None)
]
client = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def request(url, payload=None, timeout=180):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data, {"Content-Type":"application/json"})
    with client.open(req, timeout=timeout) as r:
        return json.load(r)


def check(answer, expected):
    if expected is None:
        return None
    if isinstance(expected, dict):
        try:
            return json.loads(answer) == expected
        except ValueError:
            return False
    return answer == expected


def run(args, experiment=None):
    m = MODELS[args.model]
    path = ROOT / "04_models/cache" / m["file"]
    if not path.exists() or path.stat().st_size != m["bytes"]:
        raise RuntimeError("Missing or incomplete GGUF")
    mark=getattr(args,"mark",lambda name:None)
    mark("hash_begin")
    if getattr(args,"verified89",None) is not None:
        args.record89["verification"]=args.verified89.verify(path,m["sha256"])
    else:
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != m["sha256"]:
                raise RuntimeError("GGUF SHA256 mismatch")
    mark("hash_end")
    nv.nvmlInit()
    gpu = nv.nvmlDeviceGetHandleByIndex(0)
    if args.serve and not args.check_ui:
        port = args.port
    else:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
    base = "http://127.0.0.1:" + str(port)
    flags = ["--offline", "--host","127.0.0.1","--port",str(port),"-np","1",
             "-c",str(args.context),"-b","256","-ub","128","-t","6","-ngl","auto",
             "--fit","on","--fit-target",str(args.reserve),"--no-mmproj",
             "--no-cache-prompt","--cache-ram","0","--reasoning","off","--no-agent",
             "--cors-origins","localhost","--no-ui-mcp-proxy","-lv","4"]
    if not args.serve:
        flags.append("--no-ui")
    if not args.auto_load:
        flags.extend(['--load-mode',getattr(args,'probe_loader','none'),'--no-repack'])
    if args.cpu_moe:
        flags.extend(["--n-cpu-moe",str(args.cpu_moe)])
    out = ROOT / "08_results" / (args.model+"_"+datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True)
    log = (out / "server.log").open("wb")
    result = dict(model=args.model,sha256=m["sha256"],time=datetime.now().astimezone().isoformat(),
                  flags=flags,rows=[],interval_sec=0.25)
    mark("spawn")
    start = time.monotonic()
    elapsed = lambda: round(time.monotonic() - start, 4)
    samples = []
    stop = threading.Event()
    proc = subprocess.Popen([str(BIN),"-m",str(path),*flags],stdout=log,stderr=log,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    mark("created")
    trace=getattr(args,"trace88",None)
    if trace:trace.proc=psutil.Process(proc.pid)
    def monitor():
        try:
            p = psutil.Process(proc.pid)
            while proc.poll() is None:
                available = psutil.virtual_memory().available
                samples.append([elapsed(), p.memory_info().rss,available,
                                nv.nvmlDeviceGetMemoryInfo(gpu).used,psutil.swap_memory().used, nv.nvmlDeviceGetTemperature(gpu, nv.NVML_TEMPERATURE_GPU)])
                if getattr(args, "track_clocks", False):
                    try:
                        samples[-1].extend([nv.nvmlDeviceGetClockInfo(gpu,nv.NVML_CLOCK_GRAPHICS),
                                            nv.nvmlDeviceGetCurrentClocksEventReasons(gpu)])
                    except nv.NVMLError:
                        samples[-1].extend([None,None])
                if len(samples) >= 8 and max(x[2] for x in samples[-8:]) < 750*2**20:
                    result["stop_reason"] = "low RAM"
                    proc.terminate()
                    return
                if stop.wait(.25):
                    return
        except Exception as e:
            if proc.poll() is None and not stop.is_set():
                result["sensor_error"] = str(e)
                proc.terminate()
    thread = threading.Thread(target=monitor,daemon=True)
    thread.start()
    try:
        while True:
            if proc.poll() is not None or elapsed()>180:
                raise RuntimeError(f"Startup failed, see {out}")
            try:
                if request(base+"/health", timeout=1).get("status")=="ok":
                    break
            except OSError:
                pass
            time.sleep(.1)
        mark("healthy")
        if trace:trace.done.set()
        result["ready_s"] = elapsed()
        print(out, "ready", elapsed(),flush=True)
        if experiment is not None:
            experiment(base, out, samples, elapsed)
            result["completed"] = True
            return
        if args.serve:
            print(base,"Ctrl+C to stop",flush=True)
            if args.check_ui:
                with client.open(urllib.request.Request(base+"/",headers={"Accept":"text/html","Accept-Encoding":"gzip, br","Sec-Fetch-Mode":"navigate"}), timeout=10) as page:
                    assert page.status == 200 and "text/html" in page.headers["Content-Type"]
                    print("UI HTTP 200", len(page.read()))
                result["ui_verified"] = True
            else:
                try:
                    proc.wait()
                except KeyboardInterrupt:
                    print("Stopped")
            return
        for repeat in range(1,args.repeats+1):
            for name, prompt, expected in TASKS:
                t = elapsed()
                response = request(base+"/v1/chat/completions",dict(
                    model="local",messages=[{"role":"user","content":prompt}],seed=42,
                    temperature=0,max_tokens=320 if expected is None else 64,
                    cache_prompt=False))
                duration = round(elapsed()-t,4)
                c = response["choices"][0]
                answer = (c["message"].get("content") or "").strip()
                row = dict(repeat=repeat,task=name,start=t,seconds=duration,
                           response=answer,match=check(answer,expected),finish=c["finish_reason"],
                           timings=response.get("timings"),usage=response["usage"])
                result["rows"].append(row)
                print(repeat,name,duration,row["match"],answer[:50],flush=True)
        result["completed"] = True
    finally:
        mark("stop")
        stop.set()
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=15)
        mark("exited")
        thread.join(3)
        if trace:
            trace.out=out
            trace.finish(out)
        log.close()
        logtext = (out/"server.log").read_text("utf8",errors="replace")
        result["placement"] = [re.sub(r"^.*?load_tensors: *", "", line) for line in logtext.splitlines()
                               if "load_tensors:" in line and ("offloaded" in line or "model buffer size" in line)]
        if samples:
            result["max_gpu_C"] = max(r[5] for r in samples)
            result["memory_MiB"] = {k:round(v/2**20,1) for k,v in {
                "process_peak":max(r[1] for r in samples),"available_min":min(r[2] for r in samples),
                "gpu_start":samples[0][3],"gpu_peak":max(r[3] for r in samples),
                "swap_start":samples[0][4],"swap_peak":max(r[4] for r in samples)}.items()}
        (out/"samples.json").write_text(json.dumps(samples))
        (out/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
        nv.nvmlShutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model",choices=MODELS)
    parser.add_argument("--context",type=int,default=4096)
    parser.add_argument("--reserve",type=int,default=256)
    parser.add_argument('--auto-load',action='store_true')
    parser.add_argument("--cpu-moe",type=int,default=0)
    parser.add_argument("--repeats",type=int,default=3)
    parser.add_argument("--serve",action="store_true")
    parser.add_argument("--check-ui", action="store_true")
    parser.add_argument("--port",type=int,default=8080)
    run(parser.parse_args())
