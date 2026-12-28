from collections import Counter
import unittest
from stage81 import queue,router81,Memory,DB,Encoder

class TestCost(unittest.TestCase):
    def test_threshold(self):
        for n,target in [(1,"8B"),(10,"8B"),(11,"35B"),(18,"35B")]:
            self.assertEqual(router81.optimize(12,18,n)[0]["multi"],target)
        self.assertEqual(router81.optimize(12,18,18,credit=0)[0]["multi"],"8B")
    def test_read_break_even(self):
        self.assertEqual(router81.optimize(12,18,18)[0]["read"],"8B")
        self.assertEqual(router81.optimize(20,18,18)[0]["read"],"4B")
    def test_resident(self):
        self.assertEqual(router81.optimize(0,4,1,"35B")[0]["order"],["35B","8B"])
        self.assertEqual(router81.optimize(0,0,0)[0]["order"],[])
    def test_batches(self):
        with Memory(DB,Encoder(),True) as db:
            for rep in (1,2,3):
                tasks=list(queue(rep))
                self.assertEqual(len(set(t["id"] for t in tasks)),72)
                seq,meta=router81.plan(tasks,db)
                self.assertEqual([d.target for _,d in seq],["L0"]*24+["8B"]*30+["35B"]*18)
                self.assertEqual(sorted(i for i,d in seq),list(range(72)))
                for model in ("L0","8B","35B"):
                    indices=[i for i,d in seq if d.target==model]
                    self.assertEqual(indices,sorted(indices))
