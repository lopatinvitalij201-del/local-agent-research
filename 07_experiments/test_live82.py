import io,json,unittest
from types import SimpleNamespace
from online_cli import session

class StreamCliTests(unittest.TestCase):
    def test_direct_and_invalid(self):
        db=SimpleNamespace(archive=lambda _:{"d@1:1":"Порт | сектор | С"},
             encoder=SimpleNamespace(tokenizer=SimpleNamespace(encode=lambda _:SimpleNamespace(ids=[1]))))
        src=io.StringIO('{"question":"Для объекта «Порт» укажи поле «сектор»."}\n'
                        '{"question":"Сколько?","max_wait":-1}\n'
                        '{"question":"Объект «Порт». Найди поле «зал».","urgent":true}\n')
        sink=io.StringIO()
        session(db,"sample",src,sink)
        data={r["line"]:r for r in map(json.loads,sink.getvalue().splitlines())}
        self.assertEqual(data[1]["answer"],"С [d@1:1]")
        self.assertEqual(data[2]["status"],"invalid")
        self.assertEqual(data[3]["answer"],"НЕТ ДАННЫХ")
    def test_empty(self):
        sink=io.StringIO()
        session(SimpleNamespace(archive=lambda _:{"d@1:1":"a"}),"sample",io.StringIO(),sink)
        self.assertEqual(sink.getvalue(),"")
