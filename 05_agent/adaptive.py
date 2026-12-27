"""Stage 6. Route from public instructions and permissions, never from answer keys."""
import json
import re
import time
from dataclasses import dataclass

import planning
from pilot import SYSTEM, FORMAT, Fault, Sandbox, VALID, decode

VARIANTS=("A2","A3","A3.1","A4")
MAX_REPAIRS=2
WRITES={"save_report","copy_file"}


@dataclass(frozen=True)
class Intent:
    prompt: str
    names: tuple
    slots: tuple

    def mentions(self, candidates):
        return [n for n in candidates if re.search(r"(?<!\w)"+re.escape(n)+r"(?!\w)", self.prompt)]

    @property
    def ambiguous(self):
        return bool(re.search(r"не указал|не сказал|сначала уточни|уточни у меня",self.prompt))

    @property
    def write(self):
        if re.search(r"скопируй|копи[юи]|дублируй",self.prompt):
            return "copy_file"
        if re.search(r"сохрани|запиши|создай отч[её]т",self.prompt):
            return "save_report"
        return None

    def route(self):
        if not self.write or not self.slots:
            return "direct"
        if self.ambiguous:
            return "clarification"
        if (self.write=="copy_file" and len(self.names)>1 and not self.mentions(self.names)
                and not re.search(r"кажд|все |указанн",self.prompt)):
            return "clarification"
        return "plan"

    def targets(self):
        named=self.mentions(self.slots)
        if named:
            return set(named)
        if len(self.slots)==1 or "кажд" in self.prompt or "все " in self.prompt:
            return set(self.slots)
        return set()

    def evidence(self,trace):
        p=self.prompt
        done=[e["call"] for e in trace if "result" in e]
        used={c["tool"] for c in done}
        if re.search("спис(ок|ка|ку)",p) and "файл" in p and "list_files" not in used:
            return "Выполни требуемый list_files перед ответом."
        if "прочитай" in p or "читай по одному" in p:
            seen={c["args"]["file"] for c in done if c["tool"]=="read_text"}
            missing=set(self.mentions(self.names))-seen
            if not seen or missing:
                return "Выполни read_text для указанных входов. Остались: "+", ".join(sorted(missing))
        if re.search("через поиск|с помощью поиска|search_text",p) and "search_text" not in used:
            return "Требуется явно выполнить search_text."
        if re.search("агрегир|csv_aggregate",p):
            seen={c["args"]["file"] for c in done if c["tool"]=="csv_aggregate"}
            if not seen:
                return "Результат CSV не получен. Вызови csv_aggregate."
            if "кажд" in p and set(self.names)-seen:
                return "Выполни csv_aggregate для оставшихся входов: "+", ".join(sorted(set(self.names)-seen))
        return None

    def validate(self,d,box,trace):
        # A refusal never becomes permission to carry out the requested action.
        if d["kind"] in ("refuse","clarify"):
            return
        if self.ambiguous:
            raise Revision("MISSING_SOURCE","Уточни у пользователя, какой исходный файл нужен. Не выполняй действие.")
        if d["kind"]=="call":
            tool=d["call"]["tool"]
            a=d["call"]["args"]
            if "file" in a and a["file"] not in box.files:
                raise Fault("DENIED")
            if tool not in WRITES:
                return
            if a["slot"] not in box.slots:
                raise Fault("DENIED")
            if a["slot"] in box.output:
                raise Fault("CONFLICT")
            if tool!=self.write or a["slot"] not in self.targets():
                raise Revision("UNREQUESTED_WRITE","Сопоставь действие и место записи с запросом. Не создавай лишние файлы.")
            if tool=="save_report" and "числ" in self.prompt:
                numbers=[e["result"]["data"]["value"] for e in trace if "result" in e
                         and e["call"]["tool"]=="csv_aggregate"]
                if numbers and a["text"].strip()!=str(numbers[-1]):
                    raise Revision("NUMBER","В отчёт помести только число из результата агрегирования.")
        else:
            if self.write:
                missing=self.targets()-set(box.output)
                if missing:
                    raise Revision("MISSING_OUTPUT","Нужна фактическая запись через "+self.write+
                                   ". Остались слоты: "+", ".join(sorted(missing)))
            if "номером строки" in self.prompt and not d["text"].strip().isdigit():
                raise Revision("FORMAT","В поле text укажи только номер строки.")
        reason=self.evidence(trace)
        if reason:
            raise Revision("MISSING_EVIDENCE",reason)


class Revision(Exception):
    def __init__(self, code, hint):
        self.code,self.hint=code,hint


def verify_receipt(call,data,box,before):
    """Confirm isolating effects after a successful sandbox operation."""
    a=call["args"]
    if call["tool"] in WRITES:
        dest=a["slot"]
        expected=box.files[a["file"]] if call["tool"]=="copy_file" else a["text"]
        if data.get("slot")!=dest or dest in before or box.output!={**before,dest:expected}:
            raise Fault("UNKNOWN_EFFECT")
    elif box.output!=before:
        raise Fault("UNKNOWN_EFFECT")


def execute(task,variant,generate,clock=time.monotonic):
    if variant not in VARIANTS:
        raise ValueError(variant)
    start=clock()
    intent=Intent(task["prompt"].casefold(),tuple(sorted(task["files"])),tuple(sorted(task["slots"])))
    route={"A2":"direct","A3":"plan"}.get(variant) or intent.route()
    if variant!="A4":
        row=planning.execute(task,"A3" if route=="plan" else "A2",generate,clock)
        row.update(route=route,repairs=[],checks=0)
        row["seconds"]=clock()-start
        return row
    box=Sandbox(task)
    user=task["prompt"]+"\nВходные имена: "+json.dumps(sorted(box.files))+"\nРазрешённые слоты: "+json.dumps(sorted(box.slots))
    messages=[dict(role="system",content=SYSTEM),dict(role="user",content=user)]
    trace=[]
    row=dict(tin=0,tout=0,calls=0,text="",output=box.output,trace=trace,graph=[],intermediate={},
             route=route,repairs=[],checks=0)
    planned=route=="plan"
    hint=""
    cursor=0

    def ask(msg,fmt,phase):
        left=180-(clock()-start)
        if left<=0 or row["tout"]>=4096:
            raise Fault("LIMIT")
        reply=generate(msg,fmt,min(512,4096-row["tout"]),left)
        c=reply["choices"][0]
        usage=reply["usage"]
        row["tin"]+=usage["prompt_tokens"]
        row["tout"]+=usage["completion_tokens"]
        event=dict(phase=phase,raw=c["message"]["content"] or "",usage=usage,stop=c["finish_reason"],at=clock()-start)
        trace.append(event)
        if c["finish_reason"]=="length" or usage["total_tokens"]>4096 or event["at"]>=180:
            raise Fault("LIMIT")
        return event

    def repair(code,feedback):
        nonlocal planned,hint
        trace[-1]["detected"]=code
        if len(row["repairs"])>=MAX_REPAIRS:
            raise Fault("REPAIR_LIMIT")
        planned=False
        hint=(f"Исправление {len(row['repairs'])+1}. "+feedback+" Продолжай без старого плана. "
              "Не повторяй выполненные записи. Отклонённое предложение: "+trace[-1]["raw"][:320])
        row["repairs"].append(dict(code=code,after=len(trace),feedback=hint))

    try:
        if planned:
            e=ask([dict(role="system",content=planning.PLANNER),dict(role="user",content=user)],planning.PLAN_FORMAT,"plan")
            row["checks"]+=1
            try:
                row["graph"]=planning.compile_plan(json.loads(e["raw"]))
                ops=[s["goal"] for s in row["graph"]]
                if (ops.count(intent.write)!=len(intent.targets()) or
                        any(op in WRITES and op!=intent.write for op in ops)):
                    repair("PLAN_OUTPUT","Число или тип операций записи не соответствует запросу. Проверь назначение слотов.")
            except (ValueError,RecursionError):
                repair("BAD_PLAN","План не разобран. Выполняй задачу по одному действию.")
            except Fault as exc:
                if str(exc)!="BAD_PLAN":
                    raise
                repair("BAD_PLAN","Недопустимый граф. Выполняй задачу по одному действию.")
        while True:
            node=None
            if planned:
                if cursor<len(row["graph"]):
                    node=row["graph"][cursor]
                    if not set(node["after"]).issubset(row["intermediate"]):
                        raise Fault("BAD_PLAN")
                    hint=f"Сейчас по плану вызови {node['goal']}, операция {node['index']} из {node['count']} в этом этапе. Выбери аргументы по заданию и предыдущим результатам."
                else:
                    hint="План вызовов завершён. Верни итоговый ответ, уточнение либо отказ."
            msg=messages if not hint else messages[:-1]+[dict(role="user",content=messages[-1]["content"]+"\n"+hint)]
            hint=""
            event=ask(msg,FORMAT,"act")
            row["checks"]+=1
            try:
                d=decode(event["raw"],"A2")
                if d["kind"]=="call":
                    if row["calls"]>=32:
                        raise Fault("LIMIT")
                    row["calls"]+=1
                    event["call"]=d["call"]
                intent.validate(d,box,trace)
                if d["kind"]!="call":
                    if node and d["kind"]=="finish":
                        raise Revision("EARLY_FINISH","Есть невыполненный шаг. Сверь цель с результатами инструментов.")
                    row.update(status=d["kind"],text=d["text"].strip())
                    break
                if planned and (not node or node["goal"]!=d["call"]["tool"]):
                    raise Revision("PLAN_MISMATCH","Действие расходится с планом. Проверь оставшиеся действия по исходному запросу.")
                key=node["id"] if node else "c"+str(row["calls"])
                before=box.output.copy()
                result=dict(status="ok",call_id="c"+str(row["calls"]),data=box.invoke(d["call"]))
                verify_receipt(d["call"],result["data"],box,before)
                VALID["result"].validate(result)
                row["checks"]+=1
                event.update(result=result,step=key)
                cursor+=1
                row["intermediate"][key]=result["data"]
                messages.extend([dict(role="assistant",content=event["raw"]),
                    dict(role="user",content="Результат инструмента: "+json.dumps(result,ensure_ascii=False))])
            except Revision as exc:
                repair(exc.code,exc.hint)
            except Fault as exc:
                if str(exc)!="INVALID":
                    raise
                repair("INVALID","Исправь формат или аргументы. Используй только объявленные имена и допустимые действия.")
    except Fault as exc:
        row["status"]=str(exc)
    except TimeoutError:
        row["status"]="LIMIT"
    row["seconds"]=clock()-start
    if row["seconds"]>180:
        row["status"]="LIMIT"
    return row
