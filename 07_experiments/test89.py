import unittest,tempfile,os,hashlib
from pathlib import Path
import stage89
from storage89 import Verified,probe,MB
from router89 import StorageAware
from router82 import Job

class TestStorage(unittest.TestCase):
    def test_equal_traces(self):
        self.assertEqual(stage89.schedule("first"),stage89.schedule("second"))
        runs=list(stage89.cases())
        self.assertEqual([x[1:] for x in runs[:4]], [x[1:] for x in runs[4:][::-1]])

    @unittest.skipUnless(os.name=="nt","Windows file sharing")
    def test_pin(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"weights"
            p.write_bytes(bytes(16*MB))
            digest=hashlib.sha256(p.read_bytes()).hexdigest()
            session=Verified()
            try:
                with self.assertRaises(RuntimeError):session.verify(p,"bad")
                self.assertEqual(session.verify(p,digest),"pin")
                self.assertEqual(session.verify(p,digest),"reuse")
                with self.assertRaises(PermissionError):p.write_bytes(b"x")
                with self.assertRaises(PermissionError):p.unlink()
                with self.assertRaises(RuntimeError):session.verify(p,"different")
                self.assertGreater(probe(p,0)["mib_s"],0)
            finally:session.close()
            p.write_bytes(b"changed")
            with self.assertRaises(RuntimeError):session.verify(p,digest)

    def test_probe_open_time(self):
        from unittest.mock import patch,Mock
        from contextlib import nullcontext
        import storage89
        with patch.object(storage89,"direct",return_value=nullcontext(lambda:None)), \
             patch.object(storage89.time,"perf_counter",side_effect=[0,.3,.32,.321]*2):
            path=Mock()
            path.stat.return_value.st_size=32*MB
            result=probe(path,0)
            self.assertAlmostEqual(result["mib_s"],800)
            self.assertAlmostEqual(result["open_s"],.3)
            self.assertLess(probe(path,0,include_open=True)["mib_s"],60)

    def test_hold(self):
        rates=iter([90,1200])
        s=StorageAware(probe=lambda i:dict(seconds=.1,mib_s=next(rates)))
        def choose(t):
            return s.choose([Job(i,t,False,160,"35B") for i in range(13)],t,"8B",[],60,8000)
        self.assertEqual(choose(2)[2],"io-slow")
        self.assertEqual(choose(5)[2],"io-hold")
        self.assertEqual(len(s.moe_starts),0)
        self.assertEqual(s.remaining,0)
        self.assertEqual(choose(130)[1],"35B")
        self.assertEqual(len(s.moe_starts),1)

    def test_missing_sample(self):
        s=StorageAware(probe=lambda i:dict(seconds=.1,mib_s=None))
        self.assertEqual(s.choose([Job(i,0,False,160,"35B") for i in range(13)],1,"8B",[],60,8000)[1],"35B")
