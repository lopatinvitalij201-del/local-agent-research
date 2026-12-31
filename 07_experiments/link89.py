"""Optional PCIe property and AC power observations. No device ID in output."""
from pathlib import Path
import ctypes as c,uuid,time,sys,json
from ctypes import wintypes as w

def monitor(device,folder):
    cm=c.WinDLL("cfgmgr32")
    node=w.DWORD()
    if cm.CM_Locate_DevNodeW(c.byref(node),device,0):raise OSError("NVMe node unavailable")
    def prop(pid):
        key=c.create_string_buffer(uuid.UUID("3ab22e31-8264-4b4e-9af5-a8d2d8e33e62").bytes_le+pid.to_bytes(4,"little"))
        val=w.DWORD()
        length=w.DWORD(4)
        kind=w.DWORD()
        if not cm.CM_Get_DevNode_PropertyW(node,key,c.byref(kind),c.byref(val),c.byref(length),0):
            return val.value
    end=time.monotonic()+5*3600
    with (folder/"link.jsonl").open("a",encoding="utf8") as out:
        while time.monotonic()<end and not (folder/"health.stop").exists():
            power=c.create_string_buffer(12)
            ac=power.raw[0] if c.windll.kernel32.GetSystemPowerStatus(power) else None
            print(json.dumps(dict(ts=time.time(),speed=prop(9),width=prop(10),ac=ac)),file=out,flush=True)
            time.sleep(2)

if __name__=="__main__":monitor(sys.argv[1],Path(sys.argv[2]))
