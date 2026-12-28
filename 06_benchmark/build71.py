"""Fresh controlled archives, no imports from the agent or evaluator."""
import json
import random
from pathlib import Path

out=Path(__file__).parent/"memory71"
out.mkdir(exist_ok=True)
rng=random.Random(72105)
sources=[]
questions=[]
keys={}
for n,name in enumerate(["Ладога","Ладога-2","Полюс","Маяк 3","Речной порт","Маяк","Янтарь","Полюс Восток"],1):
    scope=f"unit{n}"
    other={"Ладога-2":"Ладога","Маяк 3":"Маяк","Полюс Восток":"Полюс"}.get(name,name+"-2")
    ids=iter(rng.sample(range(10,99),35))
    def put(obj,key,value,doc=None,version=1):
        doc=doc or "r"+str(next(ids))
        sources.append(dict(scope=scope,doc=doc,text=f"{obj} | {key} | {value}",
                            kind="note" if key in ["смена","канал"] else "doc",session=f"s{version}"))
        return dict(value=str(value),ref=f"{doc}@{version}:1")
    def code():
        return str(rng.randrange(1000,9999))
    def task(group,query,*answer):
        key=scope+"_"+group
        questions.append(dict(id=key,scope=scope,group=group,question=query))
        keys[key]=answer
    for field in ["смена","маршрут","канал","секция","тариф","резерв","вместимость","телефон","линия"]:
        put(other,field,code())
    a=put(name,"маршрут",code())
    b=put(name,"канал",code())
    c=put(name,"секция",code())
    d=put(name,"линия",code())
    put(name,"вместимость склада",code())
    put(name,"телефон диспетчера",code())
    put(name,"тариф",code())
    put(name,"тариф",code())
    old="r"+str(next(ids))
    put(name,"смена",code(),old)
    e=put(name,"смена",code(),old,2)
    f=put(name,"позывной",rng.choice(["Клён","Тигр","Филин","Кедр"]))
    q=f"Для объекта «{name}»"
    task("single",q+" укажи значение поля «маршрут».",a)
    task("updated",f"Объект «{name}». Верни поле «смена».",e)
    task("pair",q+" найди поля «канал», затем «секция».",b,c)
    task("free",f"Какой позывной у объекта «{name}»?",f)
    task("near",q+" укажи поле «вместимость».")
    task("partial",q+" найди поля «линия» и «резерв».")
    task("conflict",q+" верни значение поля «тариф».")
    task("unknown",f"Объект «{name}-7». Укажи поле «телефон».")
for file,data in zip(["sources","queries","answers"],[sources,questions,keys]):
    (out/(file+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n","utf8")

