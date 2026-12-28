import unittest
from stage82 import router82 as r,stream

class TestOnline(unittest.TestCase):
    def test_deadline(self):
        j=r.Job(0,1,False,8,"35B")
        for p in ("L0+8B","A6.1","A6.2"):
            self.assertEqual(r.Dispatcher(p).pick([j],9,None)[1],"expire")
            with self.assertRaises(ValueError):r.Dispatcher(p).pick([j],0,None)
    def test_batch(self):
        d=r.Dispatcher("A6.2")
        h=[r.Job(i,0,False,180,"35B") for i in range(11)]
        self.assertEqual(d.pick(h,0,"8B")[1],"35B")
        self.assertEqual(d.pick(h[:10],0,"8B")[1],"8B")
        self.assertEqual(d.pick(h[:1],0,"35B")[1],"35B")
        self.assertEqual(d.pick(h,125,"8B")[1],"8B")
        u=r.Job(11,0,True,20,"8B")
        self.assertEqual(d.pick(h+[u],2,"8B")[0],u)
        self.assertEqual(d.pick(h+[u],12,"35B")[0],u)
    def test_repeat(self):
        self.assertEqual(len(set(x["task"] for x in stream(100,2,.2,82100))),72)
