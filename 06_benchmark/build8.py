import json
import random
from pathlib import Path
root=Path(__file__).parent/"queue8"
root.mkdir(exist_ok=True)
rng=random.Random(8026)
tasks=[]
sources=[]
gold={}
for n,name in enumerate(["Каскад","Сирень","Каскад 9","Кристалл","Парус","Зелёный бор"],1):
    scope=f"desk{n}"
    twin=name+"-К"
    refs={}
    ids=iter(rng.sample(range(100,999),40))
    for obj in (name,twin):
        for field in ("кабинет","пост","номер заявки","номер договора","зал","шкаф","линия","смена"):
            doc=f"m{next(ids)}"
            value=str(rng.randrange(1000,9999))
            refs[obj,field]=dict(ref=doc+"@1:1",value=value)
            sources.append(dict(scope=scope,doc=doc,text=f"{obj} | {field} | {value}",kind="doc",session="past"))
    def add(group,q,key,files=None,slots=None):
        k=scope+"_"+group
        tasks.append(dict(id=k,scope=scope,group=group,prompt=q,files=files or {},slots=slots or [],
                          interface="files" if files else "archive"))
        gold[k]=key
    a,b=f"«{name}»",f"«{twin}»"
    add("literal",f"Для объекта {a} укажи поле «кабинет».",[refs[name,"кабинет"]])
    add("missing",f"Объект {b}. Найди поле «инвентарный код».",[])
    add("choice",f"Нужен номер договора объекта {a}. Не перепутай с номером заявки.",[refs[name,"номер договора"]])
    add("dual",f"Верни пост объекта {b}, затем пост объекта {a}. Сохрани порядок.",[refs[twin,"пост"],refs[name,"пост"]])
    v="R"+str(rng.randrange(1000,9999))
    add("read","Прочитай sheet и верни только значение поля «индекс».",
        dict(kind="finish",answer=v,steps=[["read_text",{"file":"sheet"}]],output={}),
        {"sheet":f"пункт={name}\\nиндекс={v}\\nкод=Д{n}".replace("\\n","\n")})
    code="T-"+str(rng.randrange(1000,9999))
    add("save","Прочитай ticket. Запиши в слот result только код обращения без пояснений.",
        dict(kind="finish",answer=None,steps=[["read_text",{"file":"ticket"}]],output={"result":code}),
        {"ticket":f"Обращение {code} по объекту {name}. Смена {n}."},["result"])
for k,v in [("queries",tasks),("sources",sources),("answers",gold)]:
    (root/(k+".json")).write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n","utf8")
