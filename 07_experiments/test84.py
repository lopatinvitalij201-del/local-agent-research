import unittest
import stage84
from router84 import Gate,Reserved
from router82 import Job

def job(i,hard=False,urgent=False,ttl=160):
    return Job(i,i/100,urgent,ttl,"35B" if hard else "8B")

class Test84(unittest.TestCase):
    def test_admission(self):
        g=Gate(lambda:1)
        for i in range(18):self.assertTrue(g.admit(job(i)))
        self.assertFalse(g.admit(job(18)))
        self.assertTrue(g.admit(job(19,urgent=True)))
        for i in range(20,25):self.assertTrue(g.admit(job(i,True)))
        self.assertFalse(g.admit(job(25,True)))
        g.release(job(19))
        self.assertTrue(g.admit(job(26,True)))

    def test_oldest_survives_urgent_flood(self):
        p=Reserved()
        queue=[job(i,True) for i in range(5)]+[job(i,False,True,25) for i in range(6,20)]
        starts=[]
        for i in range(15):
            j,m,_=p.choose(queue,1+i,"8B",[],70,8000)
            queue.remove(j)
            starts.append(j.seq)
            p.observe_service(m,1,j.preferred=="35B")
        self.assertEqual(starts[2::3],list(range(5)))

    def test_protection_across_load(self):
        for m in ("35B","8B"):
            p=Reserved()
            for i in range(2):p.observe_service("8B",1,False)
            p.observe_load(m,20)
            j,model,_=p.choose([job(0,True),job(1,urgent=True,ttl=5)],2,m,[],70,8000)
            self.assertEqual((j.seq,model),(0,m))

    def test_deadline(self):
        p=Reserved()
        self.assertEqual(p.choose([job(0,True,ttl=3)],3,None,[],70,8000)[1],"expire")

    def test_age_and_sensors(self):
        def model(now,temp=70,ram=8000):
            return Reserved().choose([job(i,True) for i in range(5)],now,"8B",[(now,True)],temp,ram)[1]
        self.assertEqual(model(10),"8B")
        self.assertEqual(model(16),"35B")
        self.assertEqual(model(16,temp=None),"8B")
        self.assertEqual(model(16,temp=86),"8B")
        self.assertEqual(model(16,ram=5600),"8B")

    def test_backlog(self):
        p=Reserved()
        for n,expected in [(18,True),(12,True),(7,False)]:
            p.choose([job(i,True) for i in range(n)],2,"8B",[],55,8000)
            self.assertEqual(p.busy,expected)

    def test_schedule(self):
        for k,n in enumerate((460,480)):
            rows=stage84.schedule(str(k))
            self.assertEqual(len(rows),n)
            self.assertEqual(rows[-1]["arrival"],596)
            self.assertTrue(all(x["task"] in stage84.x.TASK for x in rows))
