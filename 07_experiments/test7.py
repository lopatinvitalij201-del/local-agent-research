import sqlite3
import tempfile
import unittest
from pathlib import Path
import json
from stage7 import DB, QUERIES, SOURCES, Encoder, Memory, schedule, rag7
from grade7 import KEYS,grade

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.encoder=Encoder()

    def test_restart_scope_and_version(self):
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/"test.sqlite"
            with Memory(file,self.encoder) as mem:
                mem.put("blue","memo","Название: Тёрн","note","s1")
                mem.put("green","memo","Служебная строка: небо")
                mem.log("blue","s1","assistant","Подтверждаю")
            with Memory(file,self.encoder) as mem:
                self.assertEqual(len(mem.history("blue","s1")),2)
                self.assertFalse(mem.history("green"))
                self.assertEqual(mem.put("blue","memo","Название: Лён","note","s2"),2)
                self.assertEqual(mem.archive("blue"),{"memo@2:1":"Название: Лён"})
                for result in mem.retrieve("blue","небо Тёрн Название").values():
                    self.assertFalse(set(result)-{"memo@2:1"})
                self.assertEqual(mem.retrieve("empty","небо")["hybrid"],[])
                mem.put("blue","notes","Первая строка\nВторая строка")
                self.assertIn("notes@1:2",mem.archive("blue"))
            with Memory(file,self.encoder,True) as mem:
                with self.assertRaises(sqlite3.OperationalError):
                    mem.log("blue","s2","user","test")

    def test_new_snapshot(self):
        self.assertEqual(len(QUERIES),36)
        self.assertEqual({t["id"] for t in QUERIES},set(KEYS))
        self.assertEqual(len({(r,t["id"],v) for r,t,v in schedule()}),216)
        with Memory(DB,self.encoder,True) as mem:
            for t in QUERIES:
                scope=t["scope"]
                archive=mem.archive(scope)
                self.assertEqual(len(archive),19)
                self.assertLess(len(str(archive)),8192)
                for entry in KEYS[t["id"]]:
                    self.assertIn(entry["value"],archive[entry["ref"]])
                    self.assertTrue(all(entry["ref"] not in t["question"] for entry in KEYS[t["id"]]))
                if t["group"]=="absent":
                    self.assertEqual(KEYS[t["id"]],[])
                self.assertTrue(mem.history(scope,"past"))
            self.assertEqual(sum(r["kind"]=="note" for r in SOURCES),
                             mem.db.execute("SELECT COUNT(*) FROM turns").fetchone()[0])

    def test_oracle(self):
        for t in QUERIES:
            key=KEYS[t["id"]]
            text=" / ".join(f"{x['value']} [{x['ref']}]" for x in key) or "НЕТ ДАННЫХ"
            row=dict(task=t["id"],status="finish",text=text,visible=[x["ref"] for x in key],output={})
            self.assertEqual(grade(row)["success"],1)
            self.assertFalse(grade(dict(row,text="xxx"))["success"])
            if key:
                for bad in [dict(row,visible=[]),dict(row,text=text.replace("@","@9")),dict(row,text=text+" [d01@1:1]")]:
                    self.assertFalse(grade(bad)["success"])

    def test_same_archive_and_context(self):
        def replay(v,mem):
            def gen(messages,fmt,limit,timeout):
                has_context="Подборка источников" in messages[1]["content"]
                self.assertEqual(has_context,v=="A5")
                obj=({"kind":"call","call":{"tool":"read_text","args":{"file":"archive"}}} if len(messages)==2
                     else {"kind":"finish","text":"неизвестно"})
                return dict(usage=dict(prompt_tokens=1,completion_tokens=1,total_tokens=2),
                           choices=[dict(message=dict(content=json.dumps(obj)),finish_reason="stop")])
            return rag7.execute(mem,"team2","Пример",v,gen)
        with Memory(DB,self.encoder,True) as mem:
            a,b=[replay(v,mem) for v in ("A4","A5")]
            self.assertEqual(a["trace"][0]["result"],b["trace"][0]["result"])
            self.assertEqual(len(a["visible"]),19)
            self.assertEqual(len(b["ranks"]["hybrid"]),5)

if __name__=="__main__":
    unittest.main()
