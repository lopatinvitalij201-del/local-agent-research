import time,tempfile,unittest
from pathlib import Path
import stage87
from router87 import Demand,Diagnostic,LoadGate,anomaly,phases,save_profile,load_profile
from router82 import Job

class Tests87(unittest.TestCase):
    def test_order(self):
        xs=list(stage87.cases())
        self.assertEqual([x[1] for x in xs[:4]],[x[1] for x in xs[4:][::-1]])
        rows=stage87.schedule("forward")
        self.assertEqual(rows,stage87.schedule("reverse"))
        self.assertEqual((len(rows),rows[-1]["arrival"]),(1421,1800))
    def test_labels(self):
        d=Demand()
        d.observe(0,"archive")
        d.observe(1,"merge")
        d.observe(10,"merge")
        self.assertEqual(sum(map(len,d.bins.values())),0)
        d.observe(10.1,"read")
        self.assertEqual([v for xs in d.bins.values() for v in xs],[1])
        self.assertRaises(ValueError,d.observe,9,"read")
    def test_demand(self):
        d=Demand()
        for k in range(6):high=d.observe(k/4,"read")
        low=d.observe(15,"read")
        self.assertGreater(high["overload"],.5)
        self.assertLess(low["overload"],.5)
        self.assertAlmostEqual(low["previous_work"],1.07)
    def test_markers(self):
        r=dict(begin=3,start=5,hash_begin=6,hash_end=10,spawn=11,created=12,healthy=16,ready=17)
        d=phases(r,dict(stop=3.5,exited=4.5))
        self.assertEqual((d["hash_s"],d["health"],d["other"],d["unload"]),(4,4,4,1))
        self.assertRaises(ValueError,phases,dict(r,created=10),None)
    def test_alert(self):
        self.assertFalse(anomaly([5,6],12))
        self.assertTrue(anomaly([5,6,5],12))
        self.assertTrue(anomaly([],31))
        p=Diagnostic()
        p.observe_load("8B",80)
        p.observe_service("8B",1,False)
        js=[Job(i,0,False,280,"35B") for i in range(12)]
        self.assertEqual(p.choose(js,80,"8B",[],60,8000)[1],"8B")
        self.assertEqual(p.stats["hold_s"],90)
        self.assertEqual(p.choose(js,171,"8B",[],60,8000)[1],"35B")
    def test_profile(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"perf.json"
            g=LoadGate(lambda:0)
            g.cost["8B"]["merge"]=4.4
            save_profile(path,["v1"],g.load,g.cost)
            state=load_profile(path,["v1"])
            self.assertEqual(Diagnostic(state).gate_factory(lambda:0).cost["8B"]["merge"],4.4)
            self.assertIsNone(load_profile(path,["old"]))
            self.assertIsNone(load_profile(path,["v1"],time.time()+86500))
            path.write_text("not json")
            self.assertIsNone(load_profile(path,["v1"]))
