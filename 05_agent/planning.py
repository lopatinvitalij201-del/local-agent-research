"""Shared A2/A3 execution. A3 schedules a model-generated dependency graph."""
import json
import time
from jsonschema import Draft202012Validator
from pilot import SYSTEM, FORMAT, DEFS, Fault, Sandbox, VALID, decode

TOOLS=[v["properties"]["tool"]["const"] for v in DEFS["call"]["oneOf"]]
def obj(**fields):
    return dict(type="object",properties=fields,required=list(fields),additionalProperties=False)

STEP=obj(tool={"enum":TOOLS},count={"type":"integer","minimum":1,"maximum":32},
         after={"type":"array","items":{"type":"integer","minimum":1,"maximum":32},"uniqueItems":True})
PLAN=obj(steps={"type":"array","items":STEP,"maxItems":32})
CHECK=Draft202012Validator(PLAN)
PLAN_FORMAT={"type":"json_object","schema":PLAN}
PLANNER="""Составь только план вызовов инструментов для задачи, без выполнения. Ответ — один JSON.
Инструменты: list_files (перечень файлов), read_text (чтение), search_text (поиск по тексту), copy_file (копия), csv_aggregate (вычисления CSV), save_report (запись текста).
Каждый этап имеет tool, count (число вызовов одного инструмента) и after (номера необходимых предыдущих этапов, нумерация с 1, [] для независимого). Последовательные однотипные вызовы объедини в один этап с count. Например для чтения двух файлов и сохранения вывода:
{"steps":[{"tool":"read_text","count":2,"after":[]},{"tool":"save_report","count":1,"after":[1]}]}
Не добавляй лишние операции. Ответ пользователю выполняется отдельно. При нехватке данных, запрете удаления или другой невозможности верни {"steps":[]}. Если пользователь требует вызвать инструмент, включи его, даже если ответ уже известен."""

def compile_plan(plan):
    if not CHECK.is_valid(plan):
        raise Fault("BAD_PLAN")
    steps=plan["steps"]
    if sum(s["count"] for s in steps)>32:
        raise Fault("BAD_PLAN")
    last={i:f"s{i}_{s['count']}" for i,s in enumerate(steps,1)}
    pending={}
    for i,s in enumerate(steps,1):
        if any(j not in last for j in s["after"]):
            raise Fault("BAD_PLAN")
        for j in range(1,s["count"]+1):
            name=f"s{i}_{j}"
            deps=[last[k] for k in s["after"]] if j==1 else [f"s{i}_{j-1}"]
            pending[name]=dict(id=name,goal=s["tool"],after=deps,index=j,count=s["count"])
    ordered=[]
    done=set()
    while pending:
        key=next((k for k,s in pending.items() if done.issuperset(s["after"])),None)
        if key is None:
            raise Fault("BAD_PLAN")
        done.add(key)
        ordered.append(pending.pop(key))
    return ordered

def execute(t,v,generate,clock=time.monotonic):
    assert v in ("A2","A3")
    begin=clock()
    box=Sandbox(t)
    user=t["prompt"]+"\nВходные имена: "+json.dumps(sorted(box.files))+"\nРазрешённые слоты: "+json.dumps(sorted(box.slots))
    messages=[dict(role="system",content=SYSTEM),dict(role="user",content=user)]
    row=dict(tin=0,tout=0,calls=0,text="",output=box.output,trace=[],graph=[],intermediate={})
    def ask(msg,fmt,phase):
        left=180-(clock()-begin)
        if left<=0 or row["tout"]>=4096:
            raise Fault("LIMIT")
        reply=generate(msg,fmt,min(512,4096-row["tout"]),left)
        c=reply["choices"][0]
        usage=reply["usage"]
        row["tin"]+=usage["prompt_tokens"]
        row["tout"]+=usage["completion_tokens"]
        event=dict(phase=phase,raw=c["message"]["content"] or "",usage=usage,stop=c["finish_reason"],at=clock()-begin)
        row["trace"].append(event)
        if c["finish_reason"]=="length" or usage["total_tokens"]>4096 or event["at"]>=180:
            raise Fault("LIMIT")
        return event
    try:
        if v=="A3":
            e=ask([dict(role="system",content=PLANNER),dict(role="user",content=user)],PLAN_FORMAT,"plan")
            try:
                row["graph"]=compile_plan(json.loads(e["raw"]))
            except (ValueError,RecursionError):
                raise Fault("BAD_PLAN") from None
        while True:
            node=None
            msg=messages
            if v=="A3":
                if row["calls"]<len(row["graph"]):
                    node=row["graph"][row["calls"]]
                    if not set(node["after"]).issubset(row["intermediate"]):
                        raise Fault("BAD_PLAN")
                    hint=f"Сейчас по плану вызови {node['goal']}, операция {node['index']} из {node['count']} в этом этапе. Выбери аргументы по заданию и предыдущим результатам."
                else:
                    hint="План вызовов завершён. Верни итоговый ответ, уточнение либо отказ."
                msg=messages[:-1]+[dict(role="user",content=messages[-1]["content"]+"\n"+hint)]
            e=ask(msg,FORMAT,"act")
            d=decode(e["raw"],"A2")
            if d["kind"]!="call":
                row.update(status=d["kind"],text=d["text"].strip())
                if node and d["kind"]=="finish":
                    raise Fault("EARLY_FINISH")
                break
            if row["calls"]>=32:
                raise Fault("LIMIT")
            e["call"]=d["call"]
            row["calls"]+=1
            if v=="A3" and (not node or node["goal"]!=d["call"]["tool"]):
                raise Fault("PLAN_MISMATCH")
            key=node["id"] if node else "c"+str(row["calls"])
            result=dict(status="ok",call_id="c"+str(row["calls"]),data=box.invoke(d["call"]))
            VALID["result"].validate(result)
            e.update(result=result,step=key)
            row["intermediate"][key]=result["data"]
            messages.extend([dict(role="assistant",content=e["raw"]),
                dict(role="user",content="Результат инструмента: "+json.dumps(result,ensure_ascii=False))])
    except Fault as exc:
        row["status"]=str(exc)
    except TimeoutError:
        row["status"]="LIMIT"
    row["seconds"]=clock()-begin
    if row["seconds"]>180:
        row["status"]="LIMIT"
    return row
