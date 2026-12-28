import unittest
import stage71
from citation_guard import guard

class CitationTest(unittest.TestCase):
    def check(self,line,answer="75 [s@1:1]",q="Для площадки «Вега» какое число мест?",visible=True):
        return guard({"s@1:1":line},q,dict(status="finish",output={},text=answer,
                        visible=["s@1:1"] if visible else []))["action"]

    def test_name(self):
        self.assertEqual(self.check("Вега-2. Мест 75."),"entity")
        self.assertEqual(self.check("Вега. Мест 75."),"matched")
        self.assertEqual(self.check("Вега | Мест | 75"),"matched")

    def test_wrong_label(self):
        self.assertEqual(self.check("Вега | Номер | 75"),"field")

    def test_values(self):
        for x in ("175","75-В","75,25","12:75"):
            self.assertEqual(self.check(f"Вега. Мест {x}."),"value")

    def test_field_is_not_value(self):
        self.assertEqual(self.check("Вега. номер: 75.",answer="номер [s@1:1]"),"value")
        self.assertEqual(self.check("Вега. срок: 11:15.",answer="11:15 [s@1:1]"),"matched")

    def test_visibility(self):
        self.assertEqual(self.check("Вега. Мест 75.",visible=False),"citation")
        self.assertEqual(self.check("Вега. Мест 75.",answer="75 [s@2:1]"),"citation")
        self.assertEqual(self.check("Вега. Мест 75.",answer="75 [s@1:1] / 80"),"citation")

    def test_ambiguity(self):
        self.assertEqual(self.check("Вега. Мест 75.",q="Для объекта «Вега» и объекта «А»?"),"ambiguous")
