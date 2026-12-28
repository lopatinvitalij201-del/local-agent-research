"""Conservative check for cited records prefixed by 'Object. ...' or 'Object | ...'."""
import re
from evidence import norm, TAG, ABSENT

ENTITY=re.compile(r"\b(?:объект(?:а|е|у)?|площадк(?:а|и|е|у)|проект(?:а|е|у)?|для)\s+«([^»]+)»",re.I)

def guard(archive,question,base,*,check_field=True):
    def reject(reason):
        return dict(status="clarify",text="Не удалось подтвердить ответ по источникам. Уточните объект и поле.",
                    action=reason,cited=[])
    if base["status"]!="finish" or base["output"]:
        return dict(status=base["status"],text=base["text"],action="unchanged",cited=[])
    if norm(base["text"].strip().rstrip("."))==norm(ABSENT):
        return dict(status="finish",text=ABSENT,action="abstain",cited=[])
    entities={norm(v) for v in ENTITY.findall(question)}
    if len(entities)!=1:
        return reject("ambiguous")
    obj=entities.pop()
    refs=[]
    for part in base["text"].strip().rstrip(".").split("/"):
        tags=TAG.findall(part)
        if len(tags)!=1 or tags[0] not in base["visible"] or tags[0] not in archive:
            return reject("citation")
        ref=tags[0]
        line=norm(archive[ref])
        prefix=re.match(re.escape(obj)+r"(?:\.\s+|\s*\|\s*)",line)
        if not prefix:
            return reject("entity")
        body=line[prefix.end():]
        # In a labelled record only the payload can support an answer.
        if "|" in body:
            label,body=body.split("|",1)
            if check_field:
                # Mixed structured records and free questions require an explicit field.
                if not re.search(r"(?<![\w-])"+re.escape(norm(label))+r"(?![\w-])",
                                 norm(question).replace("«"+obj+"»","")):
                    return reject("field")
        elif ":" in body and not re.search(r"\d:",body.split(":",1)[0]+":"):
            body=body.split(":",1)[1]
        value=norm(TAG.sub("",part))
        if not value or not re.search(r"(?<![\w-])(?<!\d[.,:])"+re.escape(value)+r"(?![\w-]|[.,:]\d)",body):
            return reject("value")
        refs.append(ref)
    return dict(status="finish",text=base["text"],action="matched",cited=refs)
