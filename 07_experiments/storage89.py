"""Session-scoped Windows read locks and direct sequential read timing."""
import ctypes as c
import os,time,hashlib
from contextlib import contextmanager
from pathlib import Path

MB=1024**2

def kernel():
    k=c.WinDLL("kernel32",use_last_error=True)
    k.CreateFileW.restype=c.c_void_p
    k.VirtualAlloc.restype=c.c_void_p
    return k

def open_read(k,path,flags):
    h=c.c_void_p(k.CreateFileW(str(path),0x80000000,1,None,3,flags,None))
    if h.value==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
    return h

def identify(st):
    return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns

class Verified:
    """Pin the file against writes and deletion until the session ends."""
    def __init__(self):
        self.files={}

    def close(self):
        for f,_ in self.files.values():f.close()
        self.files.clear()

    def verify(self,path,digest):
        path=Path(path)
        if path in self.files:
            f,known=self.files[path]
            if not f.closed and known==digest and identify(os.fstat(f.fileno()))==identify(path.stat()):
                return "reuse"
            raise RuntimeError("Pinned model changed")
        locked=False
        if os.name=="nt":
            import msvcrt
            k=kernel()
            try:h=open_read(k,path,0)
            except OSError:pass
            else:
                try:fd=msvcrt.open_osfhandle(h.value,os.O_RDONLY|os.O_BINARY)
                except Exception:
                    k.CloseHandle(h)
                    raise
                f=os.fdopen(fd,"rb")
                locked=True
        if not locked:f=path.open("rb")
        try:
            if hashlib.file_digest(f,"sha256").hexdigest()!=digest:
                raise RuntimeError("GGUF SHA256 mismatch")
            stat=os.fstat(f.fileno())
            if identify(stat)!=identify(path.stat()):raise RuntimeError("Model replaced")
            if locked and stat.st_ino:
                self.files[path]=(f,digest)
                return "pin"
            return "full"
        finally:
            if path not in self.files:f.close()

@contextmanager
def direct(path,offset=0,chunk=4*MB):
    k=kernel()
    h=open_read(k,path,0x20000000) # FILE_FLAG_NO_BUFFERING
    buf=None
    try:
        buf=c.c_void_p(k.VirtualAlloc(None,chunk,0x3000,4))
        if not buf.value:raise c.WinError(c.get_last_error())
        if not k.SetFilePointerEx(h,c.c_longlong(offset),None,0):raise c.WinError(c.get_last_error())
        n=c.c_ulong()
        def read():
            if not k.ReadFile(h,buf,chunk,c.byref(n),None) or n.value!=chunk:
                raise OSError("Incomplete direct read")
        yield read
    finally:
        if buf:k.VirtualFree(buf,0,0x8000)
        k.CloseHandle(h)

def probe(path,number,*,include_open=False):
    offset=(number*769*MB)%(path.stat().st_size//(16*MB)*16*MB)
    start=time.perf_counter()
    try:
        with direct(path,offset) as read:
            opened=time.perf_counter()
            for _ in range(4):read()
            finished=time.perf_counter()
    except OSError:return dict(seconds=time.perf_counter()-start,mib_s=None,offset=offset)
    elapsed=time.perf_counter()-start
    if include_open:return dict(seconds=elapsed,mib_s=16/max(.000001,elapsed),offset=offset)
    return dict(seconds=elapsed,mib_s=16/max(.000001,finished-opened),offset=offset,
                open_s=opened-start,transfer_s=finished-opened)
