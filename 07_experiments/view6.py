"""Offline comparison of the 540 matched blocks. All prompts and outputs are synthetic."""
import json
from analyze6 import ROOT, DEST, KEYS, TASKS, MODELS, collect as load

summary=json.loads((DEST/"metrics.json").read_text("utf8"))
records={}
for model in MODELS:
    src=summary[model]["source"]
    rows,meta=load(ROOT/"08_results"/src["folder"],replay=False)
    assert src["trace_sha256"]==meta["trace_sha256"]
    for r in rows:
        records[r["id"]]=dict(repairs=r["repairs"],route=r["route"],reason=r["reason"],seconds=r["seconds"],calls=r["calls"],output=r["output"],
            trace=[dict(detected=e.get("detected"),phase=e["phase"],raw=e["raw"],result=e.get("result")) for e in r["trace"]])
payload=json.dumps(dict(tasks=TASKS,keys=KEYS,records=records),ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
html="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Этап 6 · Адаптивное планирование и проверка</title>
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
<small>ЛОКАЛЬНЫЙ ИИ-СЕКРЕТАРЬ · ЭТАП 6</small>
<h1>Когда план и проверка помогают агенту</h1>
<p>60 задач × 3 повтора × 3 модели × 4 режима. A2 выполняет действия напрямую, A3 использует план, A3.1 выбирает между ними. A4 добавляет проверки и до двух исправлений.</p>
<section><h2>Успехи из 180 запусков</h2><article><table id="summary"></table></article>
<small>Выберите пару режимов. В колонках справа показано, сколько раз второй режим справился там, где первый не смог, и наоборот.</small>
<p><label>Первый <select id="left"></select></label> <label>Второй <select id="right"></select></label></p></section>
<section id="pick"><h2>Сравнить два запуска</h2>
<label>Модель <select id="model"><option>4B</option><option>8B</option><option>35B</option></select></label>
<label>Задание <select id="task"></select></label>
<label>Повтор <select id="rep"><option>1</option><option>2</option><option>3</option></select></label>
<p id="prompt"></p><details><summary>Входные файлы и эталон оценщика</summary><pre id="input"></pre></details></section>
<div class="grid"><section id="side0"></section><section id="side1"></section></div>
<section><h2>Число успехов из трёх повторов</h2>
<p>Нажмите на название задания, чтобы открыть его выше. Число шагов взято из эталона.</p>
<label>Показать <select id="filter"><option value="all">Все задания</option><option value="delta">Есть разница между режимами</option><option value="repair">Было исправление A4</option><option value="length">Серии по длине</option></select></label>
<article><table id="matrix"></table></article></section>
<script>
const data=DATA;
const models=['4B','8B','35B'], all=['A2','A3','A3.1','A4'], $=id=>document.getElementById(id);
const make=(parent,tag,text,css='')=>{const el=document.createElement(tag);el.textContent=text;el.className=css;parent.append(el);return el};
const get=(m,t,v,i)=>data.records[[m,t,v,i].join('_')];
const ok=r=>Number(r.reason==='PASS');
const count=(m,t,v)=>[1,2,3].reduce((n,i)=>n+ok(get(m,t,v,i)),0);
const label={REPAIR_LIMIT:'Исчерпаны исправления',UNKNOWN_EFFECT:'Неясный результат записи',PASS:'Успех',WRONG_STATE:'Ошибка записи',MISSING_STEP:'Пропущен шаг',WRONG_RESPONSE:'Неверный ответ',BAD_PLAN:'Недопустимый план',PLAN_MISMATCH:'Отклонение от плана',CONFLICT:'Повторная запись',DENIED:'Доступ запрещён',EARLY_FINISH:'Досрочное завершение',LIMIT:'Лимит',INVALID:'Неверный формат',ORDER:'Неверный порядок'};
const head=(tbl,names)=>{const tr=make(tbl,'tr','');for(const name of names)make(tr,'th',name)};
let variants=[];
for(const sel of ['left','right'])for(const v of all)make($(sel),'option',v).value=v;
$('left').value='A3.1';$('right').value='A4';
function refresh(){
 variants=[$('left').value,$('right').value];
 $('summary').replaceChildren();
 head($('summary'),['Модель',...all,'Выигрыши','Потери']);
 for(const m of models){
  let w=0,l=0;
  for(const t of data.tasks)for(let i=1;i<=3;i++){
   const [x,y]=variants.map(v=>ok(get(m,t.id,v,i)));w+=y>x;l+=y<x
  }
  const tr=make($('summary'),'tr','');
  for(const x of [m,...all.map(v=>data.tasks.reduce((acc,t)=>acc+count(m,t.id,v),0)),w,l])make(tr,'td',x)
 }
 matrix();show()
}
for(const t of data.tasks)make($('task'),'option',t.id).value=t.id;
function matrix(){
 const el=$('matrix');el.replaceChildren();head(el,['Задание','Шаги',...models.flatMap(m=>variants.map(v=>m+' · '+v))]);
 for(const t of data.tasks){
  if($('filter').value==='length'&&t.group!=='length')continue;
  if($('filter').value==='repair'&&!models.some(m=>[1,2,3].some(i=>get(m,t.id,'A4',i).repairs.length)))continue;
  if($('filter').value==='delta'&&!models.some(m=>[1,2,3].some(i=>ok(get(m,t.id,variants[0],i))!==ok(get(m,t.id,variants[1],i)))))continue;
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
 for(const [idx,v] of variants.entries()){
  const r=get($('model').value,id,v,$('rep').value),el=$('side'+idx);
  el.replaceChildren();make(el,'h3',v+' · '+(label[r.reason]||r.reason),ok(r)?'ok':'bad');
  make(el,'small',r.seconds.toFixed(2)+' с · Вызовы '+r.calls+' · Исправления '+r.repairs.length+' · '+({plan:'План',direct:'Прямой режим',clarification:'Уточнение'})[r.route]);
  make(el,'pre','Итоговые файлы '+JSON.stringify(r.output,null,2));
  for(const [i,e] of r.trace.entries()){
   make(el,'small',e.phase==='plan'?'План модели':'Решение модели');make(el,'pre',e.raw);
   if(e.result)make(el,'p',JSON.stringify(e.result.data));
   if(e.detected)make(el,'p','Проверка: '+e.detected,'bad');
   for(const fix of r.repairs)if(fix.after===i+1)make(el,'pre',fix.feedback)
  }
 }
}
$('task').value='countfiles';$('filter').onchange=matrix;
for(const id of ['model','task','rep'])$(id).onchange=show;
$('left').onchange=$('right').onchange=refresh;refresh();
</script></html>"""
(DEST/"compare.html").write_text(html.replace("const data=DATA;","const data="+payload+";"),encoding="utf8")
