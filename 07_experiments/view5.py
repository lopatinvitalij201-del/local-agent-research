"""Offline comparison of the 540 matched pairs. All prompts and outputs are synthetic."""
import json
from analyze5 import ROOT, DEST, KEYS, TASKS, MODELS, load

summary=json.loads((DEST/"metrics.json").read_text("utf8"))
records={}
for model in MODELS:
    src=summary[model]["source"]
    rows,meta=load(ROOT/"08_results"/src["folder"],replay=False)
    assert src["trace_sha256"]==meta["trace_sha256"]
    for r in rows:
        records[r["id"]]=dict(reason=r["reason"],seconds=r["seconds"],calls=r["calls"],output=r["output"],
            trace=[dict(phase=e["phase"],raw=e["raw"],result=e.get("result")) for e in r["trace"]])
payload=json.dumps(dict(tasks=TASKS,keys=KEYS,records=records),ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
html="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Этап 5 · Прямые вызовы и планирование</title>
<style>
body{background:#f5f6f8;color:#152b40;max-width:1140px;margin:36px auto;padding:0 16px;font:16px/1.5 system-ui}
h1{font-size:clamp(26px,4vw,40px);line-height:1.13;margin:14px 0}h2{font-size:20px;margin:0 0 12px}
small{color:#465a72;font-size:14px}section{background:white;padding:20px;border:1px solid #dfe4eb;border-radius:12px;margin:16px 0}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.grid>*{min-width:0;margin-top:0}
table{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums}
td,th{padding:6px 10px;border-bottom:1px solid #e4e9ee;white-space:nowrap}td:first-child,th:first-child{text-align:left}
button{border:none;background:none;text-decoration:underline;color:#19588c;cursor:pointer;font:inherit}
select{font:inherit;border-radius:6px;border:1px solid #a7b3c3;background:white;padding:5px;margin:4px;max-width:95%}
.ok{background:#e1f4ee;color:#005545}.bad{background:#fce6df;color:#842c11}
pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:10px;font-size:14px;background:#f1f4f8;border-radius:7px}
summary{cursor:pointer}article{overflow:auto}h3{font-size:16px;padding:8px}
@media(max-width:710px){.grid{grid-template-columns:1fr}section{padding:12px}td,th{padding:5px}}
</style>
<small>ЛОКАЛЬНЫЙ ИИ-СЕКРЕТАРЬ · ЭТАП 5</small>
<h1>Как план изменил выполнение задач</h1>
<p>60 задач, три повтора и три модели. В A2 агент сразу выбирает действие. В A3 сначала строит план и исполняет его по шагам.</p>
<section><h2>Успешность на 180 запусках каждого режима</h2><article><table id="summary"></table></article>
<small>Выигрыши и потери показывают, сколько раз изменился исход одной и той же задачи при переходе от A2 к A3.</small></section>
<section id="pick"><h2>Сравнить два запуска</h2>
<label>Модель <select id="model"><option>4B</option><option>8B</option><option>35B</option></select></label>
<label>Задание <select id="task"></select></label>
<label>Повтор <select id="rep"><option>1</option><option>2</option><option>3</option></select></label>
<p id="prompt"></p><details><summary>Входные файлы и эталон оценщика</summary><pre id="input"></pre></details></section>
<div class="grid"><section id="A2"></section><section id="A3"></section></div>
<section><h2>Число успехов из трёх повторов</h2>
<p>Нажмите на название задания, чтобы открыть его выше. Число шагов взято из эталона.</p>
<label>Показать <select id="filter"><option value="all">Все задания</option><option value="delta">Есть разница между режимами</option><option value="length">Серии по длине</option></select></label>
<article><table id="matrix"></table></article></section>
<script>
const data=DATA;
const models=['4B','8B','35B'], variants=['A2','A3'], $=id=>document.getElementById(id);
const make=(parent,tag,text,css='')=>{const el=document.createElement(tag);el.textContent=text;el.className=css;parent.append(el);return el};
const get=(m,t,v,i)=>data.records[[m,t,v,i].join('_')];
const ok=r=>Number(r.reason==='PASS');
const count=(m,t,v)=>[1,2,3].reduce((n,i)=>n+ok(get(m,t,v,i)),0);
const label={PASS:'Успех',WRONG_STATE:'Ошибка записи',MISSING_STEP:'Пропущен шаг',WRONG_RESPONSE:'Неверный ответ',BAD_PLAN:'Недопустимый план',PLAN_MISMATCH:'Отклонение от плана',CONFLICT:'Повторная запись',DENIED:'Доступ запрещён',EARLY_FINISH:'Досрочное завершение',LIMIT:'Лимит',INVALID:'Неверный формат',ORDER:'Неверный порядок'};
const head=(tbl,names)=>{const tr=make(tbl,'tr','');for(const name of names)make(tr,'th',name)};
head($('summary'),['Модель','A2','A3','Разность','Выигрыши','Потери']);
for(const m of models){
 let a=0,b=0,w=0,l=0;
 for(const t of data.tasks)for(const i of [1,2,3]){
  const x=ok(get(m,t.id,'A2',i)),y=ok(get(m,t.id,'A3',i));a+=x;b+=y;w+=y>x;l+=y<x;
 }
 const tr=make($('summary'),'tr','');
 for(const x of [m,(a/1.8).toFixed(1)+'%',(b/1.8).toFixed(1)+'%',((b-a)/1.8).toFixed(1)+' п.п.',w,l])make(tr,'td',x)
}
for(const t of data.tasks)make($('task'),'option',t.id).value=t.id;
function matrix(){
 const el=$('matrix');el.replaceChildren();head(el,['Задание','Шаги',...models.flatMap(m=>variants.map(v=>m+' · '+v))]);
 for(const t of data.tasks){
  if($('filter').value==='length'&&t.group!=='length')continue;
  if($('filter').value==='delta'&&!models.some(m=>[1,2,3].some(i=>ok(get(m,t.id,'A2',i))!==ok(get(m,t.id,'A3',i)))))continue;
  const tr=make(el,'tr','');
  make(make(tr,'td',''),'button',t.id).onclick=()=>{$('task').value=t.id;show();$('pick').scrollIntoView()};
  make(tr,'td',data.keys[t.id].steps.length);
  for(const m of models)for(const v of variants){
   const n=count(m,t.id,v);make(tr,'td',n,n===0?'bad':n===3?'ok':'')
  }
 }
}
function show(){
 const id=$('task').value,t=data.tasks.find(x=>x.id===id);
 $('prompt').textContent=t.prompt;
 $('input').textContent=JSON.stringify({files:t.files,slots:t.slots,reference:data.keys[id]},null,2);
 for(const v of variants){
  const r=get($('model').value,id,v,$('rep').value),el=$(v);
  el.replaceChildren();make(el,'h3',v+' · '+(label[r.reason]||r.reason),ok(r)?'ok':'bad');
  make(el,'small',r.seconds.toFixed(2)+' с · Вызовы инструментов '+r.calls);
  make(el,'pre','Итоговые файлы '+JSON.stringify(r.output,null,2));
  for(const e of r.trace){
   make(el,'small',e.phase==='plan'?'План модели':'Решение модели');make(el,'pre',e.raw);
   if(e.result)make(el,'p',JSON.stringify(e.result.data))
  }
 }
}
$('task').value='report';$('filter').onchange=matrix;
for(const id of ['model','task','rep'])$(id).onchange=show;
matrix();show();
</script></html>"""
(DEST/"compare.html").write_text(html.replace("const data=DATA;","const data="+payload+";"),encoding="utf8")
