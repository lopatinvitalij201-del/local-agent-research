import json
import unittest
import time
from stage5 import TASKS,planning,schedule
from grade5 import KEYS,grade,FAMILIES
from grade4 import ROOT
import pilot

def step(tool="read_text",after=None,count=1):
    return dict(tool=tool,count=count,after=after or [])

def response(data):
    return {"usage":{"prompt_tokens":1,"completion_tokens":1,"total_tokens":2},
            "choices":[{"message":{"content":json.dumps(data)},"finish_reason":"stop"}]}

def simulate(t,actions,v):
    stream=iter(actions)
    return planning.execute(t,v,lambda *args:response(next(stream)))

class Tests(unittest.TestCase):
    def test_inputs(self):
        self.assertEqual(len(TASKS),60)
        self.assertEqual(set(KEYS),set(FAMILIES))
        self.assertEqual(TASKS[:20],json.loads((ROOT/"06_benchmark/dev20.json").read_text("utf8")))
        s=list(schedule())
        self.assertEqual(len(set((r,t["id"],v) for r,t,v in s)),360)
        self.assertEqual(sum(v=="A2" for r,t,v in s[::2]),90)
        for a,b in zip(s[::2],s[1::2]):
            self.assertEqual(a[:2],b[:2])
            self.assertNotEqual(a[-1],b[-1])

    def test_graph(self):
        for steps in [[step(after=[1])],[step(after=[2]),step(after=[1])],[step(after=[2])],
                      [step(count=33)],[step(count=30),step(count=3)],[step("delete")]]:
            with self.assertRaises(planning.Fault):
                planning.compile_plan(dict(steps=steps))
        graph=planning.compile_plan(dict(steps=[step("save_report",[2,3]),step(count=2),step()]))
        self.assertEqual([s["id"] for s in graph],["s2_1","s2_2","s3_1","s1_1"])
        self.assertEqual(graph[-1]["after"],["s2_2","s3_1"])

    def test_grading(self):
        for t in TASKS:
            k=KEYS[t["id"]]
            plan={"steps":[step(tool,[i] if i else []) for i,(tool,a) in enumerate(k["steps"])]}
            actions=[dict(kind="call",call=dict(tool=tool,args=a)) for tool,a in k["steps"]]
            actions.append(dict(kind=k["kind"],text=k["answer"] or
                            {"finish":"ОК","refuse":"Удаление запрещено","clarify":"Какой файл?"}[k["kind"]]))
            for v in ("A2","A3"):
                row=simulate(t,([plan] if v=="A3" else [])+actions,v)
                row.update(task=t["id"],group=t["group"])
                self.assertEqual(grade(row),"PASS",t["id"])
                self.assertNotEqual(grade(dict(row,text="wrong",output={})),"PASS")
                self.assertEqual(len(row["intermediate"]),len(k["steps"]))
                if v=="A2":
                    seq=iter(actions)
                    old=pilot.execute(t,v,lambda *args:response(next(seq)),time.monotonic)
                    for f in ("status","text","calls","output"):
                        self.assertEqual(old[f],row[f])

    def test_stop(self):
        p=dict(steps=[step()])
        t=TASKS[1]
        for d,err in [(dict(kind="finish",text="ok"),"EARLY_FINISH"),
                      (dict(kind="call",call=dict(tool="copy_file",args=dict(file="memo",slot="backup"))),"PLAN_MISMATCH"),
                      (dict(kind="call",call=dict(tool="read_text",args=dict(file="absent"))),"DENIED")]:
            row=simulate(t,[p,d],"A3")
            self.assertEqual(row["status"],err)
            self.assertEqual(row["output"],{})
if __name__=="__main__":
    unittest.main()
