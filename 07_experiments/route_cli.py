"""Run a local archive queue against one explicitly selected read-only scope."""
import argparse
import json
import tempfile
from pathlib import Path
from stage8 import ROOT,Memory,Encoder,run
from memory7 import ID
import router81

def answer(db,scope,questions,policy):
    if not ID.fullmatch(scope) or not db.archive(scope):
        raise ValueError("Нет доступных записей в указанном пространстве")
    if not questions or any(not q.strip() for q in questions):
        raise ValueError("Пустой запрос")
    requests=[dict(prompt=q,scope=scope,files={},slots=[],interface="archive",
                   id=f"q{i}",group="local") for i,q in enumerate(questions,1)]
    with tempfile.TemporaryDirectory() as tmp:
        run(db,1,policy,Path(tmp),requests=requests,planner=router81.plan if policy=="A6.1" else None)
        rows=json.loads((Path(tmp)/f"1_{policy}.json").read_text("utf8"))["rows"]
        return sorted(rows,key=lambda r:r.get("arrival_index",r["position"]))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--scope",required=True)
    parser.add_argument("--policy",choices=["A6.1","A6","L0+8B","4B","8B","35B"],default="A6")
    parser.add_argument("questions",nargs="+")
    args=parser.parse_args()
    with Memory(ROOT/"08_results/user_memory.sqlite",Encoder(),True) as db:
        for row in answer(db,args.scope,args.questions,args.policy):
            print(row["task"],row["decision"]["target"],row["status"],row["text"])
            if row["decision"]["target"]!="L0":
                print("Ответ модели требует сверки с первоисточником.")
