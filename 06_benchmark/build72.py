"""New holdout for cf051a2, independent of inference and grading code."""
import json
from pathlib import Path
import random
rng=random.Random(72912)
root=Path(__file__).parent/"mix72"
root.mkdir(exist_ok=True)
sources=[]
questions=[]
answers={}
for i,name in enumerate(["Гранит 4","Сосны","Заря-1","Тихая бухта","Листопад","Туман"],1):
    scope=f"hold{i}"
    twin=name+"-Б"
    ids=iter(rng.sample(range(100,900),30))
    def add(entity,key,value,id=None,v=1):
        doc=id or "p"+str(next(ids))
        sources.append(dict(scope=scope,doc=doc,text=f"{entity} | {key} | {value}",kind="doc",session=f"q{v}"))
        return dict(value=value,ref=f"{doc}@{v}:1")
    def task(g,q,*expected):
        k=f"{scope}_{g}"
        questions.append(dict(id=k,question=q,scope=scope,group=g))
        answers[k]=expected
    def code():
        return str(rng.randrange(10000,99999))
    fields=["куратор","индекс","номер акта","дата осмотра","дата выдачи","ширина","высота","вход","выход","номер рейса"]
    ref={}
    for obj in (name,twin):
        for j,key in enumerate(fields):
            value=code()
            if j==0:value=rng.choice(["Миронов","Седов","Агапова","Федотов"]) if obj==name else "Борисова"
            if j in (3,4):value=f"{10+i+(obj==twin)*7:02d}.0{j}.2026"
            if j==2:
                doc="p"+str(next(ids))
                add(obj,key,code(),doc)
                ref[obj,key]=add(obj,key,value,doc,2)
            else:ref[obj,key]=add(obj,key,value)
    add(name,"вход",code())
    add(twin,"глубина",code())
    a=f"«{name}»"
    b=f"«{twin}»"
    task("version",f"Объект {a}. Найди поле «номер акта».",ref[name,fields[2]])
    task("pair",f"Для объекта {a} верни поля «высота» и «ширина».",ref[name,"высота"],ref[name,"ширина"])
    task("absent",f"Для объекта {a} укажи поле «глубина».")
    task("conflict",f"Объект {a}. Найди поле «вход».")
    task("synonym",f"Кто курирует объект {a}? Нужна фамилия.",ref[name,"куратор"])
    task("negation",f"Для объекта {a} нужен не индекс, а номер рейса. Верни только его.",ref[name,"номер рейса"])
    task("dates",f"У объекта {a} записаны дата осмотра и дата выдачи. Укажи вторую.",ref[name,"дата выдачи"])
    task("cross",f"Назови индекс объекта {b}, затем индекс объекта {a}.",ref[twin,"индекс"],ref[name,"индекс"])
    task("partial",f"Скажи ширину и глубину для объекта {a}. Если одного значения нет, верни НЕТ ДАННЫХ.")
    task("other",f"Какой выход указан для объекта «{name} В»?")
for k,data in zip(["sources","queries","answers"],[sources,questions,answers]):
    (root/(k+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n","utf8")
