"""Append six new workspaces, retaining all stage 8 inputs and gold data verbatim."""
import json
import random
from pathlib import Path

base=Path(__file__).parent
out=base/"queue81"
out.mkdir(exist_ok=True)
tasks,sources,keys=[json.loads((base/"queue8"/(n+".json")).read_text("utf8"))
                    for n in ("queries","sources","answers")]
rng=random.Random(8107)
for n,name in enumerate(["Зенит","Купол-3","Северная линия","Ландыш","Восток 8","Мост"],1):
    scope=f"hub{n}"
    other=name+"-Д"
    ids=iter(rng.sample(range(100,999),50))
    refs={}
    def put(obj,label,v):
        doc="f"+str(next(ids))
        sources.append(dict(scope=scope,doc=doc,text=f"{obj} | {label} | {v}",kind="doc",session="v1"))
        refs[obj,label]=dict(ref=doc+"@1:1",value=v)
    for j,obj in enumerate([name,other]):
        for word in ("лифт","подъезд","место","ряд","телефон","кабинет","этаж"):
            put(obj,word,str(rng.randrange(100,999)))
        put(obj,"начало",f"{8+n+j:02d}:20")
        put(obj,"конец",f"{14+n+j:02d}:45")
    put(name,"телефон",str(rng.randrange(1001,1999)))
    def add(group,q,gold,files=None,slots=None):
        k=f"{scope}_{group}"
        tasks.append(dict(id=k,scope=scope,group=group,prompt=q,files=files or {},slots=slots or [],
                          interface="files" if files else "archive"))
        keys[k]=gold
    a,b=f"«{name}»",f"«{other}»"
    add("pair",f"Для объекта {a} найди поля «ряд», затем «место».",[refs[name,"ряд"],refs[name,"место"]])
    add("conflict",f"Объект {a}. Верни поле «телефон».",[])
    add("mixed",f"Укажи лифт объекта {a} и подъезд объекта {b} в этом порядке.",[refs[name,"лифт"],refs[other,"подъезд"]])
    add("hours",f"У объекта {b} найди конец, а у объекта {a} начало. Верни два времени в этом порядке.",[refs[other,"конец"],refs[name,"начало"]])
    v="K"+str(rng.randrange(100,999))
    add("lookup","Прочитай book и верни только значение поля «артикул».",
        dict(kind="finish",answer=v,steps=[["read_text",{"file":"book"}]],output={}),
        {"book":f"подразделение={other}\nартикул={v}\nсерия=K{n}"})
    files={"left":"D"+str(400+n),"right":"R"+str(20+n)}
    add("join","Прочитай left и right. Соедини их содержимое в порядке left затем right через один дефис без пробелов. Сохрани строку в слот report.",
        dict(kind="finish",answer=None,steps=[["read_text",{"file":k}] for k in files],
             output={"report":"-".join(files.values())}),files,["report"])
for name,data in zip(("queries","sources","answers"),(tasks,sources,keys)):
    (out/(name+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n","utf8")
