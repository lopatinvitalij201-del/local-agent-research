import unittest
import stage88
from router82 import Job
from router88 import Resident

class Tests88(unittest.TestCase):
    def jobs(self,t,n):
        return [Job(i,t,False,160,"35B") for i in range(n)]

    def test_counterbalance(self):
        xs=list(stage88.cases())
        self.assertEqual(len(xs),8)
        self.assertEqual([x[1] for x in xs[:4]],[x[1] for x in xs[4:][::-1]])
        for p,n in [("first",1370),("second",1325)]:
            rows,windows=stage88.generate(p)
            self.assertEqual(rows,stage88.schedule(p))
            self.assertEqual((len(rows),rows[-1]["arrival"]),(n,1800))
            self.assertEqual(rows,sorted(rows,key=lambda s:s["arrival"]))
            self.assertTrue(all(r["task"] in stage88.x.TASK for r in rows))
            self.assertGreater(len({r["end"]-r["begin"] for r in windows}),5)

    def test_roundtrip(self):
        ctl=Resident()
        def choose(t):return ctl.choose(self.jobs(t,13),t,"8B",[],60,8000)
        self.assertEqual(choose(1)[1],"35B")
        ctl.observe_load("35B",20)
        ctl.observe_load("8B",5)
        choose(40)
        ctl.observe_service("8B",1,False)
        self.assertEqual(choose(41)[2],"stay-budget")
        self.assertEqual(choose(170)[1],"35B")
        self.assertEqual(choose(400)[2],"stay-budget")
        self.assertEqual(choose(610)[1],"35B")
    def test_economics(self):
        p=Resident()
        p.load["35B"]=45
        self.assertEqual(p.choose(self.jobs(0,8),1,"8B",[],60,8000)[2],"stay-cost")
        self.assertEqual(p.remaining,0)
        self.assertEqual(p.choose(self.jobs(0,15),2,"8B",[],87,8000)[1],"8B")
    def test_resident_return(self):
        p=Resident()
        p.observe_load("35B",22)
        j=Job(0,22,False,160,"8B")
        p.choose([j],22,"35B",[],60,5000)
        p.observe_service("35B",2,False)
        self.assertEqual(p.choose([j],25,"35B",[],60,5000)[2],"keep-small")
        self.assertEqual(p.choose([j],26,"35B",[],60,1500)[1],"8B")
        self.assertEqual(p.choose([j],65,"35B",[],60,5000)[1],"8B")
        u=Job(1,65,True,5,"8B")
        self.assertEqual(p.choose([u],65,"35B",[],60,5000)[2],"keep-urgent")
        self.assertEqual(p.choose([u],70,"35B",[],60,5000)[1],"expire")
    def test_quota(self):
        p=Resident()
        p.observe_service("35B",1,False)
        p.observe_service("35B",1,False)
        j=Job(1,65,True,5,"8B")
        hard=Job(0,0,False,160,"35B")
        self.assertEqual(p.choose([j,hard],65,"35B",[],60,5000)[0],hard)
