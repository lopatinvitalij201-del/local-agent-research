"""Local memory, separate from frozen research snapshots. No network calls beyond llama.cpp loopback."""
import argparse
from pathlib import Path
import json
import sys

import local
sys.path.insert(0,str(local.ROOT/"05_agent"))
from memory7 import Encoder,Memory,ID
import rag7, evidence, citation_guard

def pieces(text):
    # Reserve enough tokens even for scripts with several tokens per symbol.
    for raw in text.splitlines():
        s=raw.strip()
        while s:
            split=len(s) if len(s)<=300 else max(s.rfind(" ",150,301),0) or 300
            yield s[:split]
            s=s[split:].strip()

def main(database=None):
    p=argparse.ArgumentParser()
    p.add_argument("--scope",default="personal")
    p.add_argument("--session",default="local")
    sub=p.add_subparsers(dest="command",required=True)
    add=sub.add_parser("remember")
    add.add_argument("id")
    add.add_argument("text")
    doc=sub.add_parser("import")
    doc.add_argument("id")
    doc.add_argument("file",type=Path)
    query=sub.add_parser("search")
    query.add_argument("text")
    ask=sub.add_parser("ask")
    ask.add_argument("text")
    ask.add_argument("--check",action="store_true",help="Сверить объект, видимость ссылки и присутствие значения")
    ask.add_argument("--model",choices=local.MODELS,default="8B")
    exact=sub.add_parser("lookup",help="Проверка записей вида Объект | Поле | Значение без генерации")
    exact.add_argument("text")
    sub.add_parser("history")
    sub.add_parser("list")
    args=p.parse_args()
    if not ID.fullmatch(args.scope):
        p.error("Use a lower-case Latin workspace ID")
    path=database or local.ROOT/"08_results/user_memory.sqlite"
    path.parent.mkdir(exist_ok=True)
    with Memory(path,Encoder() if args.command not in ("list","history","lookup") else None) as memory:
        if args.command in ("remember","import"):
            if not ID.fullmatch(args.id):
                p.error("Use a lower-case Latin document ID")
            text=args.text if args.command=="remember" else args.file.read_text("utf-8-sig")
            version=memory.put(args.scope,args.id,"\n".join(pieces(text)),
                               "note" if args.command=="remember" else "doc",args.session)
            print(f"{args.id}@{version}")
        elif args.command=="history":
            for record in memory.history(args.scope):
                print(record["session"],record["role"],record["body"])
        elif args.command=="list":
            for ref,text in memory.archive(args.scope).items():
                print(f"[{ref}] {text}")
        elif args.command=="search":
            index=memory.archive(args.scope)
            for ref in memory.retrieve(args.scope,args.text)["hybrid"]:
                print(f"[{ref}] {index[ref]}")
        elif args.command=="lookup":
            archive=memory.archive(args.scope)
            result=evidence.verify(archive,args.text,dict(status="finish",text="",visible=[],output={}))
            print(result["status"],result["text"])
            if result["action"]=="conflict":
                print("В действующих записях есть противоречие.")
            for ref in result["evidence"]:
                print(f"[{ref}] {archive[ref]}")
        elif args.command=="ask":
            archive=memory.archive(args.scope)
            if not archive:
                p.error("Сначала добавьте заметку или документ")
            if len("\n".join(f"[{k}] {v}" for k,v in archive.items()))>8192:
                p.error("Архив превышает лимит пилота. Используйте search или отдельное пространство.")
            def experiment(base,out,samples,elapsed):
                def generate(messages,fmt,limit,timeout):
                    payload=dict(model="local",messages=messages,response_format=fmt,temperature=0.2,
                                 seed=20261228,max_tokens=limit,cache_prompt=False)
                    return local.request(base+"/v1/chat/completions",payload,timeout=timeout)
                row=rag7.execute(memory,args.scope,args.text,"A5",generate)
                if args.check:
                    check=citation_guard.guard(archive,args.text,row)
                    row.update(check)
                    print("Проверка",check["action"])
                print(row["status"],row["text"])
                if row["status"]=="finish" and row["text"]!=evidence.ABSENT and not row["citation_ok"]:
                    print("Нет проверяемой ссылки на видимый источник.")
                for ref in row["cited"]:
                    if ref in row["visible"]:
                        print(f"[{ref}] {archive[ref]}")
                memory.log(args.scope,args.session,"user",args.text)
                memory.log(args.scope,args.session,"assistant",row["text"])
            args.serve=False
            args.context=4096
            args.reserve=256
            args.auto_load=False
            args.cpu_moe=0
            args.track_clocks=True
            local.run(args,experiment)

if __name__=="__main__":
    main()
