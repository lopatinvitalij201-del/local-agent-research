"""One decision per request. No task IDs, keys, benchmark groups or answers."""
from dataclasses import dataclass
import re
import evidence

@dataclass(frozen=True)
class Decision:
    target:str
    rule:str
    resident:str|None
    tokens:int

def select(prompt,interface,files,slots,archive,tokenizer,resident=None,budget=180,policy="A6"):
    count=len(tokenizer.encode(prompt).ids)
    def choose(target,rule):
        return Decision(target,rule,resident,count)
    if policy in ("4B","8B","35B"):
        return choose(policy,"fixed")
    if policy not in ("A6","L0+8B"):
        raise ValueError(policy)
    if interface=="archive" and not slots and evidence.parse(prompt) and archive:
        if all(evidence.RECORD.fullmatch(v) for v in archive.values()):
            return choose("L0","exact-record")
    if policy=="L0+8B":
        return choose("8B","fixed-fallback")
    if slots:
        return choose("8B","write")
    if interface=="files" and len(files)==1 and count<=512:
        name=re.escape(next(iter(files)))
        if re.fullmatch(fr"Прочитай {name}(?: и верни только значение поля «[^»]+»)?[.]?",prompt,re.I):
            return choose("4B","one-read")
    if interface=="archive" and len(set(re.findall(r"объект[а-я]*\s+«([^»]+)»",prompt.casefold())))>1:
        if resident=="35B" or budget>=45:
            return choose("35B","multiple-entities")
    return choose("8B","general")
