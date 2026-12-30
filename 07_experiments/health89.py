"""Read NVMe SMART health page via Windows storage property query. No device writes."""
import ctypes as c
import struct,time,sys,json
from pathlib import Path
import psutil

def health():
    k=c.WinDLL("kernel32",use_last_error=True)
    k.CreateFileW.restype=c.c_void_p
    h=c.c_void_p(k.CreateFileW(r"\\.\PhysicalDrive0",0,3,None,3,0,None))
    if h.value==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
    try:
        # StorageDeviceProtocolSpecificProperty / NVMe / LogPage / SMART.
        buf=c.create_string_buffer(struct.pack("<12I",50,0,3,2,2,0,40,512,0,0,0,0),560)
        size=c.c_ulong()
        if not k.DeviceIoControl(h,0x2d1400,buf,560,buf,560,c.byref(size),None):
            raise c.WinError(c.get_last_error())
        header=struct.unpack_from("<12I",buf.raw)
        if size.value<560 or header[:8]!=(48,48,3,2,2,0,40,512):raise OSError("Invalid SMART response")
        page=buf.raw[48:]
        def val(i,n=4):return int.from_bytes(page[i:i+n],"little")
        def temp(i):return val(i,2)-273 if 200<val(i,2)<450 else None
        return dict(temp=temp(1),warning=page[0],wear=page[5],read_units=val(32,16),write_units=val(48,16),
                    media_errors=val(160,16),errors=val(176,16),warm_min=val(192),critical_min=val(196),
                    sensors=[temp(i) for i in range(200,216,2)],throttle1=val(216),throttle2=val(220),
                    seconds1=val(224),seconds2=val(228))
    finally:k.CloseHandle(h)

if __name__=="__main__":
    path=Path(sys.argv[1])
    until=time.monotonic()+6*3600
    with path.open("a",encoding="utf8") as out:
        while time.monotonic()<until and not path.with_suffix(".stop").exists():
            try:data=health()
            except OSError:data={}
            io=psutil.disk_io_counters()
            print(json.dumps(dict(ts=time.time(),read=io.read_bytes,write=io.write_bytes,**data)),file=out,flush=True)
            time.sleep(1)
