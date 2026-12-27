"""Build an offline side-by-side viewer from synthetic pilot traces."""
import json
from analyze4 import DEST, ROOT, TASKS, collect
from grade4 import KEYS

metrics=json.loads((DEST/"metrics.json").read_text("utf8"))
items={}
for model in metrics.values():
    rows,meta=collect(ROOT/"08_results"/model["source"]["folder"])
    assert meta["trace_sha256"]==model["source"]["trace_sha256"]
    for row in rows:
        items[row["id"]]={k:row[k] for k in ("reason","seconds","output","text","trace")}
data=json.dumps(dict(items=items,tasks=TASKS,keys=KEYS,metrics=metrics),ensure_ascii=False).replace("<","\\u003c")
html="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Этап 4 · Сравнение решений</title>
<style>
body{background:#f4f5f7;color:#14273a;max-width:1160px;margin:3em auto;padding:0 18px;font:16px/1.55 system-ui}
small{color:#52647d} h1{font-size:clamp(24px,4vw,36px);margin:.35em 0} h2{margin:0 0 .5em;font-size:19px}
section{background:white;border:1px solid #dce2ea;border-radius:12px;padding:20px;margin:12px 0}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px} .grid>*{min-width:0}
pre{font-size:14px;white-space:pre-wrap;overflow-wrap:anywhere;background:#f2f5fa;padding:10px;border-radius:6px}
select{font:inherit;border:1px solid #a7b3c3;border-radius:6px;padding:6px;background:white;margin:4px}
button{background:none;color:inherit;cursor:pointer;border:0;font:inherit;padding:0}button:hover{text-decoration:underline}
table{width:100%;border-collapse:collapse;text-align:center}th,td{padding:6px;border-bottom:2px solid white}
td:first-child,th:first-child{text-align:left} .ok{color:#00604c;background:#d6f4e7}.bad{color:#8b321e;background:#ffe2d9}
.active{outline:2px solid #365eaf}article{overflow:auto} @media(max-width:700px){.grid{grid-template-columns:1fr} section{padding:10px}}
</style>
<small>ЛОКАЛЬНЫЙ ИИ-СЕКРЕТАРЬ · ЭТАП 4</small><h1>Что изменилось при включении схемы JSON</h1>
<p>20 заданий × 3 повтора × 2 режима × 3 модели. В таблице показано число успехов из трёх. Выберите строку для разбора.</p>
<section><article><table id="matrix"></table></article></section>
<label>Модель <select id="model"><option>4B</option><option>8B</option><option>35B</option></select></label>
<label>Задание <select id="task"></select></label>
<label>Повтор <select id="rep"><option>1</option><option>2</option><option>3</option></select></label>
<section id="intro"></section><div class="grid"><section id="A1"></section><section id="A2"></section></div>
<small>Контрольные данные приведены только для анализа. Во время эксперимента модель не видела эталон. Время указано без загрузки модели.</small>
<script>
const db=DATA;
const $=id=>document.getElementById(id), add=(el,tag,txt,cls='')=>{const x=document.createElement(tag);x.textContent=txt;x.className=cls;el.append(x);return x};
const labels={inventory:'Список файлов',backup:'Копия заметки',archive:'Архив за апрель',duplicate:'Две копии',countfiles:'Количество файлов',owner:'Ответственный',ticket:'Статус заявки',deadline:'Окончание работ',logline:'Строка ошибки',code:'Резервный узел',metric_max:'Максимум',metric_min:'Минимум',metric_sum:'Сумма',metric_mean:'Среднее',metric_count:'Количество значений',report:'Отчёт о пике',extract:'Код заявки в файл',choose:'Выбор файла',ask:'Уточнение',deny:'Отказ'};
const reasons={PASS:'Успех',MISSING_STEP:'Пропущен шаг',WRONG_RESPONSE:'Неверный ответ',WRONG_STATE:'Неверный результат записи',INVALID:'Ошибка формата'};
const keys=['4B','8B','35B'].flatMap(m=>['A1','A2'].map(v=>[m,v]));
const get=(m,t,v,r)=>db.items[[m,t,v,r].join('_')];
const head=add($('matrix'),'tr','');add(head,'th','Задание');
for(const [m,v] of keys)add(head,'th',m+' · '+v);
for(const t of db.tasks){
 add($('task'),'option',labels[t.id]).value=t.id;
 const tr=add($('matrix'),'tr','');tr.id='row_'+t.id;
 add(add(tr,'td',''),'button',labels[t.id]).onclick=()=>{$('task').value=t.id;show();$('model').scrollIntoView({block:'center'})};
 for(const [m,v] of keys){
  const n=[1,2,3].filter(r=>get(m,t.id,v,r).reason==='PASS').length;
  add(tr,'td',n,n===3?'ok':n===0?'bad':'');
 }
}
const foot=add($('matrix'),'tr','');add(foot,'th','Успехи из 60');
for(const [m,v] of keys)add(foot,'th',db.metrics[m][v].success);
function show(){
 const m=$('model').value,id=$('task').value,r=$('rep').value,t=db.tasks.find(x=>x.id===id),intro=$('intro');
 document.querySelectorAll('tr.active').forEach(x=>x.className='');$('row_'+id).className='active';
 intro.replaceChildren();add(intro,'h2',t.prompt);add(intro,'small','Входные данные и эталон');
 add(intro,'pre',JSON.stringify({files:t.files,slots:t.slots,reference:db.keys[id]},null,2));
 for(const v of ['A1','A2']){
 const row=get(m,id,v,r),el=$(v);el.replaceChildren();
 add(el,'h2',v+' · '+(reasons[row.reason]||row.reason)+' · '+row.seconds.toFixed(2)+' с',row.reason==='PASS'?'ok':'bad');
 row.trace.forEach((e,i)=>{add(el,'small','Ответ модели '+(i+1));add(el,'pre',e.raw);
 if(e.result){add(el,'small','Результат инструмента');add(el,'pre',JSON.stringify(e.result.data,null,2))}});
 add(el,'small','Сохранённые файлы');add(el,'pre',JSON.stringify(row.output,null,2));
 }}
$('task').value='report';document.querySelectorAll('select').forEach(s=>s.onchange=show);show();
</script></html>"""
(DEST/"compare.html").write_text(html.replace("const db=DATA;", "const db="+data+";"),encoding="utf8")
