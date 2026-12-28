"""Deterministic evidence check for a restricted record/query language."""
import re
import time

NAME=r"[\w][\w .-]{0,79}"
RECORD=re.compile(fr"({NAME})[|] *({NAME})[|] *([^|\[\]/\n]{{1,120}})")
TAG=re.compile(r"\[([a-z][a-z0-9_]*@[1-9]\d*:[1-9]\d*)\]")
QUOTE=fr"«({NAME})»"
QUESTION=re.compile(fr"(?:Для объекта|Объект) {QUOTE}[.:,]? (?:укажи|найди|верни) (?:значение поля |поля |поле )?{QUOTE}(?:(?: и |, затем ){QUOTE})?[.?]?",re.I)
ABSENT="НЕТ ДАННЫХ"

def norm(s):
    return " ".join(s.casefold().split())

def parse(question):
    m=QUESTION.fullmatch(" ".join(question.split()))
    if m:
        entity,*fields=m.groups()
        return norm(entity),[norm(f) for f in fields if f]
    return None

def verify(archive,question,base):
    """Evaluate only the current scope snapshot. Do not mutate the model trace."""
    start=time.monotonic()
    def decision(action,text,status,refs=()):
        return dict(action=action,text=text,status=status,evidence=list(refs),
                    check_s=time.monotonic()-start)
    def clarify(reason):
        return decision(reason,"Уточните объект и поля или проверьте формат архива.","clarify")
    if base["status"] not in ("finish","clarify") or base["output"]:
        return decision("error",base["text"],base["status"])
    spec=parse(question)
    if not spec:
        return clarify("unsupported_query")
    entity,fields=spec
    candidates={f:[] for f in fields}
    for ref,line in archive.items():
        rec=RECORD.fullmatch(line)
        if not rec:
            return clarify("unsupported_record")
        obj,key,value=rec.groups()
        value=value.strip()
        if not value or norm(value)==norm(ABSENT):
            return clarify("unsupported_value")
        if norm(obj)==entity and norm(key) in candidates:
            candidates[norm(key)].append((value,ref))
    if any(len({norm(v) for v,r in choices})>1 for choices in candidates.values()):
        return decision("conflict",ABSENT,"finish")
    if any(not choices for choices in candidates.values()):
        return decision("missing",ABSENT,"finish")
    selected=[]
    pieces=base["text"].strip().rstrip(".").split("/")
    for i,f in enumerate(fields):
        choices=candidates[f]
        part=pieces[i].strip() if i<len(pieces) else ""
        matches=[(v,r) for v,r in choices if r in base["visible"] and
                 TAG.findall(part)==[r] and norm(TAG.sub("",part))==norm(v)]
        selected.append(matches[0] if matches else choices[0])
    answer=" / ".join(f"{v} [{r}]" for v,r in selected)
    accepted=all(r in base["visible"] for _,r in selected) and base["status"]=="finish" and norm(base["text"].strip().rstrip("."))==norm(answer)
    return decision("confirmed" if accepted else "recovered",answer,"finish",[r for v,r in selected])
