import unittest
import stage86
from router82 import Job
from router86 import CalibratingGate,Calibrated,risk,radius

class Tests86(unittest.TestCase):
    def test_stream(self):
        rows=stage86.schedule("long")
        self.assertEqual(len(rows),1401)
        self.assertEqual(rows[-1]["arrival"],1800.)
        self.assertEqual([r["seq"] for r in rows],list(range(1401)))
        self.assertEqual(sorted(rows,key=lambda r:r["arrival"]),rows)
        self.assertEqual(len(list(stage86.cases())),4)

    def test_probability(self):
        quiet=risk([],50,10)
        self.assertEqual(quiet,risk([(19,True),(51,True),(45,False)],50,10))
        self.assertLess(quiet,risk([(42,True)],50,10))
        self.assertGreater(quiet,0)
        self.assertLess(risk([(42,True)],50,30),1)

    def test_radius(self):
        self.assertEqual(radius([1],4),4)
        self.assertEqual(radius(list(range(1,11)),0),9)

    def test_learning_uses_completions(self):
        now=0.
        g=CalibratingGate(lambda:now)
        g.update("switch",0,"8B")
        now=5.
        g.update("ready",0,"8B")
        for i in range(16):
            self.assertTrue(g.admit(Job(i,now,False,90,"8B"),"archive"))
            f=g.forecasts[i]
            self.assertEqual(f["local"],i)
            self.assertLessEqual(f["low"],f["eta"])
            self.assertGreaterEqual(f["high"],f["eta"])
            now+=1
            g.update("start",i,"8B")
            now+=.87
            g.update("release",i,.87)
        self.assertGreater(f["shift"],.5)
        self.assertEqual(g.forecasts[0]["shift"],0)
        self.assertEqual(g.cost["35B"]["archive"],2.)
        self.assertAlmostEqual(g.cost["8B"]["merge"],5.32)
        g.update("switch",16,"35B")
        now+=20
        g.update("ready",16,"35B")
        g.admit(Job(16,now,False,90,"35B"),"complex")
        self.assertEqual(g.forecasts[16]["count"],0)

    def test_reservation(self):
        js=[Job(i,0,False,160,"35B") for i in range(12)]
        ctl=Calibrated()
        self.assertEqual(ctl.choose(js,10,"8B",[],60,8000)[1],"35B")
        cold=ctl.budget
        ctl.choose(js,11,"8B",[(i,True) for i in range(8)],60,8000)
        self.assertLess(ctl.budget,cold)
        self.assertEqual(ctl.choose(js,15,"8B",[],86,8000)[1],"8B")
        self.assertEqual(ctl.choose(js,16,"8B",[],65,5100)[1],"8B")
        for i in range(2):ctl.observe_service("8B",1,False)
        urgent=Job(20,16,True,10,"8B")
        self.assertEqual(ctl.choose(js+[urgent],17,"8B",[],72,8000)[0].seq,0)

    def test_slowdown(self):
        ctl=Calibrated()
        for temp,delay in [(70,1.),(85,1.4)]:
            ctl.degrees=temp
            for _ in range(6):ctl.observe_service("8B",delay,True)
        self.assertAlmostEqual(ctl.slowdown("8B",86),1.4)
        self.assertAlmostEqual(ctl.slowdown("35B",86),1.1)
        self.assertEqual(ctl.slowdown("8B",70),1)
