"""Application-scoped SQLite memory. Document IDs are versioned within a workspace."""
from pathlib import Path
import hashlib
import json
import re
import sqlite3
import time

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT=Path(__file__).resolve().parents[1]
ASSETS=json.loads((ROOT/"03_environment/assets7.json").read_text("utf8"))
MODEL=ROOT/"04_models/cache/e5"
SIGNATURE="e5-v1:"+":".join(m["sha256"] for m in ASSETS)
ID=re.compile(r"[a-z][a-z0-9_]{0,47}")

class Encoder:
    def __init__(self):
        for m in ASSETS:
            with (MODEL/m["file"]).open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=m["sha256"]:
                    raise ValueError("Embedding model checksum mismatch")
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=3
        opts.inter_op_num_threads=1
        self.session=ort.InferenceSession(str(MODEL/"model_quantized.onnx"),sess_options=opts,
                                          providers=["CPUExecutionProvider"])
        self.tokenizer=Tokenizer.from_file(str(MODEL/"tokenizer.json")).compile()

    def embed(self,text,query=False):
        ids=self.tokenizer.encode(("query: " if query else "passage: ")+text).ids
        if len(ids)>512:
            raise ValueError("Split into smaller passages before indexing")
        x=np.asarray([ids],dtype=np.int64)
        h=self.session.run(None,{"input_ids":x,"attention_mask":np.ones_like(x),
                                 "token_type_ids":np.zeros_like(x)})[0][0]
        # No padding in a batch of one.
        v=h.mean(axis=0)
        norm=np.linalg.norm(v)
        if not np.isfinite(norm) or norm<=0:
            raise ValueError("Invalid embedding")
        return (v/norm).astype("<f4")


class Memory:
    def __init__(self,path,encoder,readonly=False):
        self.encoder=encoder
        self.db=sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro" if readonly else path,uri=readonly)
        self.db.row_factory=sqlite3.Row
        if not readonly:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS meta(signature TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS revisions(
                    scope TEXT,doc TEXT,version INTEGER,kind TEXT,session TEXT,created REAL,
                    PRIMARY KEY(scope,doc,version));
                CREATE TABLE IF NOT EXISTS chunks(
                    id INTEGER PRIMARY KEY, scope TEXT,doc TEXT,version INTEGER,part INTEGER,
                    body TEXT,vector BLOB,UNIQUE(scope,doc,version,part));
                CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(body,tokenize='unicode61');
                CREATE TABLE IF NOT EXISTS turns(
                    id INTEGER PRIMARY KEY,scope TEXT,session TEXT,created REAL,role TEXT,body TEXT);
            """)
            with self.db:
                self.db.execute("INSERT INTO meta SELECT ? WHERE NOT EXISTS(SELECT 1 FROM meta)",(SIGNATURE,))
        if self.db.execute("SELECT signature FROM meta").fetchone()[0]!=SIGNATURE:
            self.db.close()
            raise ValueError("Rebuild index for the new embedding model")

    def __enter__(self):return self
    def __exit__(self,*args):self.db.close()

    def log(self,scope,session,role,text):
        if role not in ("user","assistant"):
            raise ValueError("Invalid role")
        with self.db:
            self.db.execute("INSERT INTO turns(scope,session,created,role,body) VALUES(?,?,?,?,?)",
                            (scope,session,time.time(),role,text))

    def history(self,scope,session=None):
        q="SELECT session,role,body FROM turns WHERE scope=?"
        args=[scope]
        if session is not None:
            q+=" AND session=?"
            args.append(session)
        return [dict(r) for r in self.db.execute(q+" ORDER BY id",args)]

    def put(self,scope,doc,text,kind="doc",session="local"):
        if not scope or not ID.fullmatch(doc) or kind not in ("doc","note"):
            raise ValueError("Invalid document metadata")
        parts=[s.strip() for s in text.splitlines() if s.strip()]
        if not parts:
            raise ValueError("Empty document")
        vectors=[self.encoder.embed(p).tobytes() for p in parts]
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            version=self.db.execute("SELECT COALESCE(MAX(version),0)+1 FROM revisions WHERE scope=? AND doc=?",
                                    (scope,doc)).fetchone()[0]
            self.db.execute("INSERT INTO revisions VALUES(?,?,?,?,?,?)",
                            (scope,doc,version,kind,session,time.time()))
            for i,(p,vec) in enumerate(zip(parts,vectors),1):
                cur=self.db.execute("INSERT INTO chunks(scope,doc,version,part,body,vector) VALUES(?,?,?,?,?,?)",
                                    (scope,doc,version,i,p,vec))
                self.db.execute("INSERT INTO search(rowid,body) VALUES(?,?)",(cur.lastrowid,p))
            if kind=="note":
                self.db.execute("INSERT INTO turns(scope,session,created,role,body) VALUES(?,?,?,?,?)",
                                (scope,session,time.time(),"user",text))
        return version

    def current(self,scope):
        return [dict(r) for r in self.db.execute("""
            SELECT c.*,r.kind,r.session FROM chunks c JOIN revisions r USING(scope,doc,version)
            WHERE c.scope=? AND c.version=(SELECT MAX(v.version) FROM revisions v
                WHERE v.scope=c.scope AND v.doc=c.doc) ORDER BY c.doc,c.part""",(scope,))]

    @staticmethod
    def reference(r):
        return f"{r['doc']}@{r['version']}:{r['part']}"

    def archive(self,scope):
        return {self.reference(r):r["body"] for r in self.current(scope)}

    def retrieve(self,scope,query,k=5):
        rows=self.current(scope)
        if not rows:
            return {"lexical":[],"dense":[],"hybrid":[]}
        refs={r["id"]:self.reference(r) for r in rows}
        # Match only visible rows. Compute local BM25 from the permitted subset.
        tokens=list(dict.fromkeys(re.findall(r"\w+",query.casefold())))[:64]
        import math
        raw={i:0.0 for i in refs}
        lengths={r["id"]:max(1,len(re.findall(r"\w+",r["body"]))) for r in rows}
        avg=sum(lengths.values())/len(lengths)
        for token in tokens:
            found=[(r[0],r[1].count("\x01")) for r in self.db.execute(
                "SELECT rowid,highlight(search,0,char(1),char(2)) FROM search WHERE search MATCH ? AND rowid IN ("+
                ",".join("?" for _ in refs)+")",('"'+token+'"',*refs))]
            idf=math.log(1+(len(refs)-len(found)+.5)/(len(found)+.5))
            for i,tf in found:
                raw[i]+=idf*tf*2.2/(tf+1.2*(.25+.75*lengths[i]/avg))
        lex=sorted((i for i in refs if raw[i]>0),key=lambda i:(-raw[i],refs[i]))
        q=self.encoder.embed(query,True)
        cos={r["id"]:float(np.frombuffer(r["vector"],dtype="<f4")@q) for r in rows}
        dense=sorted(refs,key=lambda i:(-cos[i],refs[i]))
        fusion={i:0 for i in refs}
        for ranking in [lex,dense]:
            for rank,i in enumerate(ranking,1):
                fusion[i]+=1/(30+rank)
        mixed=sorted(refs,key=lambda i:(-fusion[i],refs[i]))
        return {key:[refs[i] for i in ranking[:k]] for key,ranking in
                (("lexical",lex),("dense",dense),("hybrid",mixed))}
