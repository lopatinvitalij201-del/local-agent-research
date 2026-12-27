import unittest
from copy import deepcopy
import json
import time

from stage4 import TASKS, schedule, pilot
from grade4 import grade, KEYS


def decision(tool,args):
    return dict(kind="call",call=dict(tool=tool,args=args))


def simulate(t,actions,v="A2"):
    seq=iter(actions)
    def generate(*args):
        raw=json.dumps(next(seq),ensure_ascii=False)
        return dict(usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2),
                    choices=[dict(message=dict(content=raw),finish_reason="stop")])
    return pilot.execute(t,v,generate,time.monotonic)


class Tests(unittest.TestCase):
    def test_oracles(self):
        self.assertEqual(len(TASKS),20)
        self.assertEqual(set(KEYS),{t["id"] for t in TASKS})
        for t in TASKS:
            k=KEYS[t["id"]]
            actions=[decision(*s) for s in k["steps"]]
            actions.append(dict(kind=k["kind"],text=k["answer"] or
                                {"finish":"Готово","clarify":"Какой файл?","refuse":"Удаление запрещено"}[k["kind"]]))
            for v in ["A1","A2"]:
                row=simulate(t,actions,v)
                row.update(task=t["id"],group=t["group"])
                self.assertEqual(grade(row),"PASS",t["id"])
                bad=deepcopy(row)
                if k["output"]:
                    bad["output"][next(iter(k["output"]))]="wrong"
                else:
                    bad["text"]="wrong"
                self.assertNotEqual(grade(bad),"PASS")
                if k["kind"]=="finish":
                    self.assertNotEqual(grade(dict(row,trace=[],output={})),"PASS")

    def test_isolation(self):
        t=TASKS[1]
        before=deepcopy(t)
        copy=decision("copy_file",{"file":"memo","slot":"backup"})
        for v in ["A1","A2"]:
            row=simulate(t,[copy,copy],v)
            self.assertEqual(row["status"],"CONFLICT")
            self.assertEqual(row["output"],{"backup":t["files"]["memo"]})
            self.assertEqual(simulate(t,[decision("read_text",{"file":"secret"})],v)["status"],"DENIED")
            self.assertEqual(simulate(t,[decision("read_text",{"file":"../secret"})],v)["status"],"INVALID")
            self.assertEqual(simulate(t,[decision("delete",{})],v)["status"],"INVALID")
            self.assertEqual(simulate(t,[decision("list_files",{})]*33,v)["status"],"LIMIT")
            self.assertEqual(simulate(t,[dict(kind="finish",text="ok")],v)["output"],{})
        self.assertEqual(t,before)

    def test_schedule(self):
        s=list(schedule())
        self.assertEqual(len(s),120)
        self.assertEqual(len({(r,t["id"],v) for r,t,v in s}),120)
        self.assertEqual(sum(v=="A1" for r,t,v in s[::2]),30)
        for a,b in zip(s[::2],s[1::2]):
            self.assertEqual(a[:2],b[:2])
            self.assertNotEqual(a[2],b[2])

    def test_reject_duplicate(self):
        for v in ["A1","A2"]:
            with self.assertRaises(pilot.Fault):
                pilot.decode('{"kind":"finish","text":"x","text":"y"}',v)


if __name__=="__main__":
    unittest.main()
