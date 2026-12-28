import unittest
from types import SimpleNamespace
from collections import Counter
from stage8 import router8,queue,direct,TASKS

class RoutingTest(unittest.TestCase):
    def route(self,prompt="Прочитай memo.",slots=(),resident=None,policy="A6",budget=180,archive=None,length=5):
        files={"memo":"Пример"} if archive is None else {}
        enc=SimpleNamespace(encode=lambda text:SimpleNamespace(ids=range(length)))
        return router8.select(prompt,"files" if files else "archive",files,slots,archive,enc,resident,budget,policy)

    def test_t11(self):
        self.assertEqual(self.route().target,"4B")
        self.assertEqual(self.route("Прочитай memo. Запиши в слот result.",["result"],"4B").target,"8B")
        self.assertEqual(self.route(policy="35B").target,"35B")
        self.assertEqual(self.route(length=513).target,"8B")

    def test_budget(self):
        q="Номер объекта «А», затем объекта «Б»."
        self.assertEqual(self.route(q,archive={}).target,"35B")
        self.assertEqual(self.route(q,archive={},budget=35).target,"8B")
        self.assertEqual(self.route(q,archive={},budget=35,resident="35B").target,"35B")
        self.assertEqual(self.route(q,archive={},policy="L0+8B").target,"8B")

    def test_scope(self):
        q="Объект «Река». Укажи поле «берег»."
        a={"f@1:1":"Река-1 | берег | левый"}
        self.assertEqual(self.route(q,archive=a).target,"L0")
        self.assertEqual(direct(a,q)["text"],"НЕТ ДАННЫХ")
        self.assertEqual(self.route(q,archive={**a,"d@1:1":"Свободная запись."}).target,"8B")
        self.assertEqual(self.route(q,archive=a,policy="4B").target,"4B")

    def test_order(self):
        for rep in range(1,4):
            self.assertEqual(Counter(t["id"] for t in queue(rep)),Counter(t["id"] for t in TASKS))
            self.assertEqual(list(queue(rep)),list(queue(rep)))
