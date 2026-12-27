from collections import Counter
from copy import deepcopy
import unittest

from stage6 import adaptive as a, TASKS, schedule
from test5 import response, step
from grade5 import grade, KEYS

def finish(text="Готово"):
    return dict(kind="finish",text=text)

def call(name,**kwargs):
    return dict(kind="call",call=dict(tool=name,args=kwargs))

def simulate(t,actions,v="A4"):
    it=iter(actions)
    def ask(messages,fmt,limit,timeout):
        action=next(it)
        assert ("steps" in action)==(fmt==a.planning.PLAN_FORMAT)
        return response(action)
    return a.execute(t,v,ask)

def task(name):
    return next(t for t in TASKS if t["id"]==name)

class Tests(unittest.TestCase):
    def test_balance(self):
        seq=list(schedule())
        self.assertEqual(len(set((rep,t["id"],v) for rep,t,v in seq)),720)
        for i in range(0,len(seq),4):
            self.assertEqual(len({(rep,t["id"]) for rep,t,v in seq[i:i+4]}),1)
        for i in range(4):
            self.assertEqual(set(Counter(v for r,t,v in seq[i::4]).values()),{45})

    def test_route(self):
        self.assertEqual(a.Intent("сохрани число",("a",),("out",)).route(),"plan")
        self.assertEqual(a.Intent("сохрани число",("a",),()).route(),"direct")
        self.assertEqual(a.Intent("скопируй файл",("a","b"),("out",)).route(),"clarification")
        self.assertEqual(a.Intent("прочитай текст",("a",),("out",)).route(),"direct")

    def test_receipt(self):
        box=a.Sandbox(task("backup"))
        c=call("copy_file",file="memo",slot="backup")["call"]
        data=box.invoke(c)
        box.output["backup"]="damaged"
        with self.assertRaisesRegex(a.Fault,"UNKNOWN_EFFECT"):
            a.verify_receipt(c,data,box,{})

    def test_recovery(self):
        t=task("report")
        plan=dict(steps=[step("csv_aggregate"),step("save_report",[1])])
        row=simulate(t,[plan,call("csv_aggregate",file="traffic",column="mbps",operation="max"),
                        finish(),call("save_report",slot="peak",text="999"),
                        call("save_report",slot="peak",text="76"),finish()])
        self.assertEqual([r["code"] for r in row["repairs"]],["MISSING_OUTPUT","NUMBER"])
        self.assertEqual(row["output"],{"peak":"76"})
        self.assertEqual(row["calls"],3)
        self.assertEqual(row["status"],"finish")
        self.assertEqual(row["tout"],6)

    def test_stop(self):
        t=task("countfiles")
        self.assertEqual(simulate(t,[finish("4")]*3)["status"],"REPAIR_LIMIT")
        self.assertEqual(simulate(t,[call("read_text",file="absent")])["status"],"DENIED")
        cp=call("copy_file",file="memo",slot="backup")
        row=simulate(task("backup"),[dict(steps=[step("copy_file")]),cp,cp])
        self.assertEqual(row["status"],"CONFLICT")
        self.assertEqual(row["repairs"],[])
        self.assertEqual(row["output"],{"backup":task("backup")["files"]["memo"]})

    def test_bad_graph(self):
        plan=dict(steps=[step(after=[1])])
        row=simulate(task("backup"),[plan,call("copy_file",file="memo",slot="backup"),finish()])
        self.assertEqual(row["repairs"][0]["code"],"BAD_PLAN")
        self.assertEqual(row["status"],"finish")

    def test_reference(self):
        for t in TASKS:
            k=KEYS[t["id"]]
            actions=[call(tool,**args) for tool,args in k["steps"]]
            actions.append(dict(kind=k["kind"],text=k["answer"] or
                {"finish":"ok","clarify":"Какой файл?","refuse":"Удаление запрещено"}[k["kind"]]))
            plan=dict(steps=[step(tool,[i] if i else []) for i,(tool,args) in enumerate(k["steps"])])
            for v in a.VARIANTS:
                planned=v=="A3" or (v in ("A3.1","A4") and bool(k["output"]))
                row=simulate({field:t[field] for field in ("prompt","files","slots")},([plan] if planned else [])+actions,v)
                self.assertEqual(grade(dict(row,task=t["id"],group=t["group"])),"PASS",(v,t["id"]))
                self.assertFalse(row["repairs"])

if __name__=="__main__":
    unittest.main()
