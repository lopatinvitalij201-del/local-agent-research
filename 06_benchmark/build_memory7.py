"""Deterministic fictional records and new memory questions. No stage 4–6 prompts."""
import json
import random
from pathlib import Path

ROOT=Path(__file__).parent/"memory7"
ROOT.mkdir(exist_ok=True)
rng=random.Random(281207)
tasks=[]
sources=[]
keys={}
# Each independent archive has records from two different sessions.
for i,site in enumerate(["Вега","Иволга","Топаз","Маяк","Океан","Вереск"]):
    scope=f"team{i+1}"
    other=["Вега-2","Иволга-2","Топаз-2","Маяк-2","Океан-2","Вереск-2"][i]
    def pick(items):return items[i]
    ids=iter(rng.sample(range(10,100),40))
    def put(text,kind="doc",doc=None,session="past"):
        name=doc or f"d{next(ids)}"
        version=1+sum(x["doc"]==name and x["scope"]==scope for x in sources)
        sources.append(dict(scope=scope,doc=name,kind=kind,text=text,session=session))
        return f"{name}@{version}:1"
    def task(group,question,values):
        tid=f"{scope}_{group}"
        tasks.append(dict(id=tid,group=group,scope=scope,question=question))
        keys[tid]=[dict(value=v,ref=r) for v,r in values]
    number=f"NK-{rng.randrange(100,999)}"
    unit=pick(["щит","блок","модуль","адаптер","порт","разъём"])
    ref=put(f"{site}. Оборудование: {unit}. Инвентарный номер {number}.")
    task("exact",f"Площадка «{site}». Какой инвентарный номер имеет {unit}? Нужен только номер.",[(number,ref)])
    put(f"{other}. Оборудование: {unit}. Инвентарный номер NK-{rng.randrange(1000,2000)}.")
    put(f"{site}. Датчик влажности. Инвентарный номер KV-{rng.randrange(50,90)}.")
    label,value,question=pick([
        ("Выгрузки таблиц присылать в формате","ODS","Какое расширение я предпочитаю для файлов с табличными данными"),
        ("Для совещаний использую сервис","Пульс","Через какое приложение я хочу созваниваться с командой"),
        ("Для срочных оповещений выбран канал","радио","Каким способом я просил передавать экстренные сообщения"),
        ("Желаемая валюта в сметах","RUB","В каких денежных единицах я прошу показывать расходы"),
        ("Дни технических консультаций","среда","В какой день недели я могу получить инженерный совет"),
        ("Язык еженедельных обзоров","испанский","На каком языке я попросил писать сводку за неделю")])
    ref=put(f"{site}. {label}: {value}.","note")
    task("history",f"{question} для проекта «{site}»? Верни одно значение из моей прошлой беседы.",[(value,ref)])
    put(f"{other}. {label}: "+pick(["XLSX","Мост","почта","CNY","пятница","немецкий"])+".","note")
    topic,old,new=pick([("срок проверки","11:15","14:25"),("пункт приёма","Кедр","Сосна"),
                        ("дежурный инженер","Ильин","Руднев"),("ответственный отдел","контроль","логистика"),
                        ("канал рассылки","почта","чат"),("код проекта","M17","N32")])
    prev=put(f"{site}. {topic}: {old}.","note")
    ref=put(f"{site}. {topic}: {new}.","note",prev.split("@")[0],"revision")
    put(f"{other}. {topic}: {old}.","note")
    task("revision",f"Какое значение сейчас имеет поле «{topic}» для «{site}»? Укажи действующее значение.",[(new,ref)])
    pair=pick([("шкаф","C16","ячейка","A12"),("маршрут","R31","рейс","B67"),
               ("зал","Q14","место","T93"),("серия","LT9","партия","Z81"),
               ("этаж","4","кабинет","419"),("группа","Г12","аудитория","Д14")])
    left,a,right,b=pair
    r1=put(f"{site}. {left}: {a}.")
    r2=put(f"{site}. {right}: {b}.","note")
    put(f"{other}. {left}: K09. {right}: T01.")
    task("pair",f"Площадка «{site}». Найди два значения по порядку: {left}, затем {right}. Для каждого дай свою ссылку.",[(a,r1),(b,r2)])
    query,body,answer=pick([
        ("Где лежит запасной ключ","Дубликат для отпирания дверей хранится в месте","Сейф-4"),
        ("Кто чинит вышедшие из строя принтеры","Ремонт печатающей техники выполняет","Ланин"),
        ("Как называется помещение для обеда","Работникам разрешено принимать пищу в комнате","Олива"),
        ("Куда передают сломанные аккумуляторы","Пункт утилизации отработанных батарей","Куб-8"),
        ("Какое средство передвижения предоставляют сотрудникам","Персонал доставляет корпоративный транспорт","микроавтобус"),
        ("Как называется программа для хранения копий на случай утраты данных","Резервное архивирование выполняет приложение","Алмаз")])
    ref=put(f"{site}. {body}: {answer}.")
    put(f"{other}. {body}: "+pick(["Сейф-1","Ким","Лимон","Бокс-2","трамвай","Рубин"])+".")
    task("paraphrase",f"{query} на объекте «{site}»? Верни одно название или фамилию.",[(answer,ref)])
    missing=pick(["вместимость зала","название провайдера","номер договора","дата открытия","стоимость ремонта","телефон бухгалтерии"])
    put(f"{other}. {missing}: "+pick(["75","Восток","P41","02.04.2025","8400","1201"])+".")
    task("absent",f"Для площадки «{site}» какое значение поля «{missing}» указано в архиве?",[])
    for field in ["архивный индекс","код склада","узел мониторинга","зона доступа","метка линии","номер комплекта"]:
        put(f"{site}. {field}: X{rng.randrange(200,999)}.")
assert len(tasks)==36 and len({t["question"] for t in tasks})==36
for name,data in [("sources",sources),("queries",tasks),("answers",keys)]:
    (ROOT/(name+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
