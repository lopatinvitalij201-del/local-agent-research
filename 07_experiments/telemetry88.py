"""Short-lived read-only Windows performance logging for model preparation."""
import ctypes as c
import psutil,time,threading,json
from pathlib import Path

class Value(c.Structure):
    _fields_=[("status",c.c_uint32),("value",c.c_double)]

COUNTERS=dict(pages_in=r"\Memory\Pages Input/sec",pages_out=r"\Memory\Pages Output/sec",
              page_reads=r"\Memory\Page Reads/sec",disk_queue=r"\PhysicalDisk(_Total)\Current Disk Queue Length",
              read_s=r"\PhysicalDisk(_Total)\Avg. Disk sec/Read",active=r"\PhysicalDisk(_Total)\% Disk Time")

class Counters:
    def __init__(self):
        self.p=c.WinDLL("pdh")
        self.handle=c.c_void_p()
        self.keys={}
        if self.p.PdhOpenQueryW(None,0,c.byref(self.handle)):raise OSError("PDH unavailable")
        for k,name in COUNTERS.items():
            h=c.c_void_p()
            if not self.p.PdhAddEnglishCounterW(self.handle,name,0,c.byref(h)):self.keys[k]=h

    def read(self):
        self.p.PdhCollectQueryData(self.handle)
        result={}
        for k,h in self.keys.items():
            v=Value()
            code=self.p.PdhGetFormattedCounterValue(h,0x8200,None,c.byref(v))
            result[k]=v.value if not code and v.status in (0,1) else None
        return result

    def close(self):self.p.PdhCloseQuery(self.handle)

class Trace:
    system_io=False

    def background(self, pid):
        current={}
        read=write=missing=0
        for proc in psutil.process_iter():
            if proc.pid in (0,4,pid,self.owner.pid):continue
            try:
                io=proc.io_counters()
                pair=io.read_bytes,io.write_bytes
                old=self.previous.get(proc.pid,pair)
                read+=max(0,pair[0]-old[0])
                write+=max(0,pair[1]-old[1])
                current[proc.pid]=pair
            except (psutil.Error,OSError):missing+=1
        self.previous=current
        return dict(other_read=read,other_write=write,unavailable=missing,tracked=len(current))

    def __init__(self):
        self.rows=[]
        self.previous={}
        self.owner=psutil.Process()
        self.proc=None
        self.done=threading.Event()
        self.t=time.monotonic()
        self.worker=threading.Thread(target=self.sample,daemon=True)
        self.worker.start()

    def sample(self):
        try:perf=Counters()
        except OSError:perf=None
        try:
            while not self.done.is_set():
                p=self.proc or self.owner
                try:
                    cpu=p.cpu_times()
                    io=p.io_counters()
                    mem=p.memory_info()
                    disk=psutil.disk_io_counters()
                    row=dict(t=time.monotonic()-self.t,phase="server" if p is not self.owner else "hash",
                        read=io.read_bytes,reads=io.read_count,cpu=cpu.user+cpu.system,faults=mem.num_page_faults,
                        rss=mem.rss,available=psutil.virtual_memory().available,swap=psutil.swap_memory().used,
                        disk_read=disk.read_bytes,disk_write=disk.write_bytes,system_cpu=psutil.cpu_percent(),
                        **(perf.read() if perf else {}))
                    if self.system_io:row.update(self.background(p.pid))
                    self.rows.append(row)
                except (psutil.Error,OSError):pass
                self.done.wait(.5)
        finally:
            if perf:perf.close()

    def finish(self,out):
        self.done.set()
        self.worker.join(3)
        Path(out,"startup88.json").write_text(json.dumps(self.rows),"utf8")
