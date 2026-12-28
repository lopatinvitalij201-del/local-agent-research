import unittest
from stage71 import evidence

class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.data={"a@1:1":"Порт | зона | 17","b@1:1":"Порт-2 | зона | 26","c@2:1":"Порт | зал | 9"}
        self.question="Для объекта «Порт» укажи поле «зона»."

    def check_answer(self,question=None,text="26 [b@1:1]",status="finish"):
        return evidence.verify(self.data,question or self.question,
            dict(status=status,output={},text=text,visible=["b@1:1"]))

    def test_wrong_entity(self):
        self.assertEqual(self.check_answer()["text"],"17 [a@1:1]")
        self.assertEqual(self.check_answer(text="17 [a@1:1]")["action"],"recovered")
    def test_pair(self):
        self.assertEqual(self.check_answer("Для объекта «Порт» найди поля «зал», затем «зона».")["text"],
                         "9 [c@2:1] / 17 [a@1:1]")
    def test_partial(self):
        self.assertEqual(self.check_answer("Для объекта «Порт» найди поля «зал» и «код».")["action"],"missing")
    def test_conflict(self):
        self.data["d@1:1"]="ПОРТ | зона | 27"
        self.assertEqual(self.check_answer()["action"],"conflict")
    def test_unknown(self):
        self.assertEqual(self.check_answer("Какой зал?")["status"],"clarify")
        self.data["x@1:1"]="Порт. зона 27"
        self.assertEqual(self.check_answer()["status"],"clarify")
    def test_limits(self):
        self.assertEqual(self.check_answer(status="LIMIT")["status"],"LIMIT")

