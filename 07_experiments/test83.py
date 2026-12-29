import unittest
import stage83 as x

class Tests83(unittest.TestCase):
    def test_ambiguous(self):
        t=x.TASK["desk1_read"]
        self.assertIsNotNone(x.router83.field_read(t))
        for text in ("индекс=1\nиндекс=2","произвольный текст","индекс=","индекс="+"z"*8192):
            self.assertIsNone(x.router83.field_read(dict(t,files={"sheet":text})))
        self.assertIsNone(x.router83.field_read(dict(t,slots=["result"])))

    def test_predictions(self):
        history=[(i,True) for i in range(10)]
        policy=x.router83.Adaptive()
        self.assertEqual(policy.predict(history,9,15),(10.,10.))
        self.assertEqual(policy.predict(history,26,15),(0.,0.))
        self.assertLess(policy.predict(history,14,15)[0],10)

    def test_hardware_cost_and_forecast(self):
        ctl=x.router83.Adaptive()
        js=[x.router82.Job(i,0,False,180,"35B") for i in range(12)]
        def decide(c=55,mem=7000,history=()):
            return ctl.choose(js,25,"8B",history,c,mem)[1]
        self.assertEqual(decide(),"35B")
        self.assertEqual(decide(87),"8B")
        self.assertEqual(decide(mem=5000),"8B")
        self.assertEqual(decide(None),"8B")
        self.assertEqual(decide(history=[(24,True)]),"8B")
        self.assertEqual(decide(83),"35B")
        self.assertEqual(ctl.stats["cap"],12)
        ctl.observe_load("35B",80)
        self.assertEqual(decide(),"8B")
        ctl.observe_service("35B",10,True)
        self.assertGreater(ctl.service["35B"],3)

    def test_limit(self):
        j=x.router82.Job(0,0,True,1,"8B")
        self.assertEqual(x.router83.Adaptive().choose([j],1,None,[],45,8000)[1],"expire")

    def test_resolution(self):
        # No scheduled arrival can be admitted on a premature wake-up.
        times=iter([0.,.9,1.])
        class Event:
            def wait(self,n):return False
            def is_set(self):return False
        spec=dict(seq=0,arrival=1.,task="desk1_choice")
        self.assertEqual(list(x.release([spec])(lambda:next(times),Event()))[0][0],spec)

    def test_reactive(self):
        self.assertEqual(x.router83.Reactive.predict([(1.,True)],2.,30.),(0.,0.))

    def test_live_input(self):
        from online83 import session
        import io,json
        sink=io.StringIO()
        request={"question":"Для объекта «Каскад» укажи поле «кабинет».","urgent":True}
        src=io.StringIO(json.dumps(request)+"\n"+json.dumps(dict(request,max_wait=-1))+"\n")
        session(x.DB,"desk1",src,sink,forecast=False)
        a,b=map(json.loads,sink.getvalue().splitlines())
        self.assertEqual(a["route"],"L0")
        self.assertTrue(a["within_time"])
        self.assertEqual(b["status"],"invalid")
