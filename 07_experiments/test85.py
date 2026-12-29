import unittest
import stage85
from router82 import Job
from router85 import ForecastGate,Predictive,kind

class Tests85(unittest.TestCase):
    def setUp(self):
        self.t=0
        self.g=ForecastGate(lambda:self.t)
    def job(self,i,ttl=160,hard=False):
        return Job(i,self.t,ttl<25,ttl,"35B" if hard else "8B")
    def test_shape(self):
        for key,expected in (("desk1_choice","archive"),("desk1_save","write"),("hub1_join","merge")):
            self.assertEqual(kind(self.job(0),stage85.x.TASK[key]),expected)
    def test_same_depth_different_work(self):
        for i in range(3):self.assertTrue(self.g.admit(self.job(i,26),"merge"))
        self.assertFalse(self.g.admit(self.job(4,26),"merge"))
        self.assertTrue(self.g.admit(self.job(5,26),"archive"))
        self.assertEqual(self.g.forecasts[4]["depth"],self.g.forecasts[5]["depth"])
    def test_job_budget(self):
        for i in range(96):self.assertTrue(self.g.admit(self.job(i,500),"archive"))
        self.assertFalse(self.g.admit(self.job(96,500),"archive"))
        self.assertEqual(self.g.forecasts[96]["action"],"limit")
    def test_estimates(self):
        self.g.admit(self.job(0),"merge")
        self.g.update("switch",0,"8B")
        self.t=4
        self.g.admit(self.job(1),"archive")
        self.assertAlmostEqual(self.g.forecasts[1]["eta"],5.24+5.32+.87)
        self.t=6
        self.g.update("ready",0,"8B")
        self.g.update("start",0,"8B")
        self.t=7
        self.g.admit(self.job(2),"archive")
        self.assertAlmostEqual(self.g.forecasts[2]["eta"],6+5.32+2*.87)
        self.t=10
        self.g.update("release",0,4)
        self.assertAlmostEqual(self.g.cost["8B"]["merge"],4.99)
        self.assertAlmostEqual(self.g.load["8B"],5.62)
        self.assertAlmostEqual(self.g.forecasts[0]["eta"],5.24+5.32)
    def test_moe_and_trend(self):
        jobs=[self.job(i,hard=True) for i in range(12)]
        p=Predictive()
        self.assertEqual(p.choose(jobs,2,"8B",[],78,8000)[1],"35B")
        self.assertEqual(p.choose(jobs,7,"8B",[],84,8000)[1],"8B")
        self.assertEqual(p.stats["projected"],87)
    def test_reservation(self):
        queue=[self.job(i,hard=True) for i in range(7)]+[self.job(i,20) for i in range(7,20)]
        p=Predictive()
        for i in range(2):p.observe_service("8B",2,False)
        self.assertEqual(p.choose(queue,7,"8B",[],75,9000)[0].seq,0)
    def test_schedule(self):
        cases=list(stage85.cases())
        self.assertEqual(len(cases),6)
        for a,b in zip(cases[:3],cases[:2:-1]):
            self.assertEqual(a[1],b[1])
            self.assertEqual(len(stage85.schedule(a[0]))+len(stage85.schedule(b[0])),940)
