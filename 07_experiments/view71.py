"""Offline browser for paired outcomes and complete active archives."""
import csv
import json
from pathlib import Path
from stage71 import DB,Memory
out=Path(__file__).parent/"pilot71"
with (out/"pairs.csv").open(encoding="utf-8-sig") as f:
    pairs=list(csv.DictReader(f))
with Memory(DB,None,True) as db:
    archives={k:db.archive(k) for k in sorted({r["scope"] for r in pairs})}
payload=json.dumps([pairs,archives],ensure_ascii=False).replace("<","\\u003c")
page="""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Проверка доказательств · 7.1</title>
<style>
body{font:16px/1.5 system-ui;color:#132834;background:#f2f4ef;max-width:1080px;margin:4vh auto;padding:0 4%}
h1{font-size:clamp(24px,4vw,42px);letter-spacing:-.04em;margin:0}h2{font-size:18px}
nav,section{display:flex;gap:12px;flex-wrap:wrap;margin:20px 0}
button,select{font:inherit;padding:8px;background:white;border:1px solid #9aa;border-radius:7px;cursor:pointer}
article,details{background:white;padding:14px 20px;border-radius:12px;flex:1;min-width:min(270px,80%)}
strong{color:#096458}small{font-weight:bold;color:#567}pre{white-space:pre-wrap;font:inherit}
.bad{color:#a02c14}#q{font-weight:bold;font-size:20px}
</style>
<small>ЭТАП 7.1　 /　 576 ПАР</small><h1>Что меняет проверка источника</h1>
<nav><select id="m" aria-label="Модель"><option value="">Все модели</option><option>4B</option><option>8B</option><option>35B</option></select>
<select id="f" aria-label="Результат"><option value="">Все результаты</option><option value="1">Исправлено</option><option value="-1">Потеряно</option><option value="0">Без изменения оценки</option></select>
<select id="t" aria-label="Задание"><option value="">Все задания</option></select>
<button id="prev">Назад</button><button id="next">Вперёд</button></nav>
<small id="idx"></small><main id="main">
<p id="q"></p><p id="gold"></p>
<section><article><h2>A5 · Ответ модели</h2><strong id="sa"></strong><pre id="a"></pre></article>
<article><h2>A5.1 · Проверенный ответ</h2><strong id="sb"></strong><pre id="b"></pre><small id="action"></small></article></section>
<details open><summary>Все актуальные записи</summary><pre id="records"></pre></details>
</main>
<script>
const [pairs,archives]=PAYLOAD;
const el=id=>document.getElementById(id);
for(const task of new Set(pairs.map(x=>x.task)))el('t').add(new Option(task,task));
let i=0,list=[];
function draw(){
 el('main').hidden=!list.length;
 if(!list.length){el('idx').textContent='Нет подходящих пар';return;}
 const r=list[i];
 el('idx').textContent=[(i+1)+' из '+list.length,r.model,r.task,'Повтор '+r.repeat].join('　/　');
 el('q').textContent=r.question;
 el('gold').textContent='Эталон — '+r.expected;
 el('a').textContent=r.original||'—';el('b').textContent=r.verified;
 for(const [id,n] of [['sa',r.base],['sb',r.checked]]){
   el(id).textContent=+n?'Зачёт':'Ошибка или уточнение';el(id).className=+n?'':'bad';
 }
 el('action').textContent=({missing:'Недостаточно данных',conflict:'Конфликт записей',confirmed:'Подтверждено',
 recovered:'Извлечено из полного архива',unsupported_query:'Вопрос вне формата'})[r.action]||r.action;
 el('records').textContent=Object.entries(archives[r.scope]).map(([k,v])=>'['+k+'] '+v).join('\\n');
}
function filter(){
 list=pairs.filter(x=>(!el('m').value||x.model===el('m').value)&&(!el('t').value||x.task===el('t').value)&&
 (el('f').value===''||x.checked-x.base===+el('f').value));i=0;draw();
}
for(const id of ['m','f','t'])el(id).onchange=filter;
el('next').onclick=()=>{if(list.length)i=(i+1)%list.length;draw()};
el('prev').onclick=()=>{if(list.length)i=(i+list.length-1)%list.length;draw()};
filter();
</script></html>"""
(out/"compare.html").write_text(page.replace("PAYLOAD",payload),"utf8")
