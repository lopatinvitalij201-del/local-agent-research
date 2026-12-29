"""Interactive report for local measurements only."""
import json
from sim82 import table,OUT
data=json.dumps({k:[table(p/f"{f}.csv") for f in ("live","events")] for k,p in
                 [("main",OUT),("stress",OUT/"stress"),("boundary",OUT/"boundary")]},ensure_ascii=False).replace("<","\\u003c")
page="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>A6.2 · Сроки ответов</title>
<style>
body{background:#f2f4ef;color:#163642;max-width:1100px;margin:auto;padding:4vh 4%;font:16px/1.45 system-ui}
article{background:white;border-radius:16px;margin:18px 0;padding:16px 22px}
h1{font-size:clamp(30px,5vw,48px);line-height:1.1;letter-spacing:-.04em;margin:8px 0 22px}
h2{font-size:20px;margin-top:0}select,button{background:white;color:inherit;border:1px solid #a6b8b6;padding:8px;border-radius:7px;font:inherit;cursor:pointer}
nav{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
section{overflow:auto}table{border-collapse:collapse;width:100%;text-align:left;min-width:690px}
td,th{border-bottom:1px solid #dde4da;padding:9px;vertical-align:top}small{font-weight:600;color:#566e76}
.r{color:#ab3116}.g{color:#007264}
.band{display:grid;grid-template-columns:70px 1fr;align-items:center;gap:8px;margin:10px 0}
.strip{display:flex;height:25px;gap:1px}.strip button{border:none;min-width:0;padding:0;flex:1;border-radius:2px}
.strip .chosen{outline:2px solid #162f47;outline-offset:2px;z-index:2}
#prompt{font-size:18px;font-weight:bold}#details td:last-child{max-width:320px;overflow-wrap:anywhere}
</style>
<small>ЭТАП 8.2　 /　 ФИЗИЧЕСКИЕ ПРОГОНЫ</small><h1>Какие ответы успели к сроку</h1>
<nav><select id="mode" aria-label="Серия"><option value="main">Основная серия</option><option value="stress">Отключение 35B MoE</option><option value="boundary">Проверка при 0,9 запр./с</option></select>
<select id="flow" aria-label="Поток"></select></nav>
<article><section><table><thead><tr><th>Режим</th><th>Верно в срок</th><th>Срочные</th><th>Истёк лимит</th><th>На 35B</th><th>Весь поток, с</th></tr></thead><tbody id="scores"></tbody></table></section>
<h2 style="margin-top:20px">В порядке поступления</h2><div id="strips"></div>
<small><span class="g">■ Верно в срок</span>　<span style="color:#bc7823">■ Верно позднее</span>　<span class="r">■ Ошибка</span>　■ Истёк лимит ожидания</small></article>
<article><nav><label>Запрос <select id="req"></select></label><button id="prev">←</button><button id="next">→</button><button id="diff">Следующее расхождение</button></nav>
<p id="prompt"></p><p id="desc"></p><section><table><thead><tr><th>Режим</th><th>Модель</th><th>В очереди¹</th><th>Ожидание, с</th><th>До ответа, с</th><th>Результат</th></tr></thead><tbody id="details"></tbody></table></section>
<p id="gold"></p><small>¹ Доступно в момент выбора, включая выбранный запрос. Для истёкших запросов показано время фиксации пропуска.</small></article>
<p>Время отсчитывается от поступления каждого запроса. Срочные получают 20 с, обычные 180 с. В режиме A6.2-8 правила приоритета те же, но 35B отключена. Вариант A6.2-gap переносит загрузку 35B при новых поступлениях за последние 3 секунды. Усреднённые результаты симуляции не включены.</p>
<script>
const data=PAYLOAD,meta=META;
const el=id=>document.getElementById(id),fmt=n=>(+n).toFixed(2),current=()=>data[el('mode').value];
function add(parent,tag,t=''){const node=document.createElement(tag);parent.appendChild(node);node.textContent=t;return node}
function reset(){
 const f=el('flow');f.replaceChildren();
 for(const seed of new Set(current()[0].map(x=>x.seed))){
 const r=current()[0].find(x=>x.seed===seed);
 f.add(new Option(r.n+' запр. · '+r.rate+' в с · '+(+r.burst?'группами':'равномерно')+' · '+(+r.share*100)+'% срочных · '+seed,seed));
 }
 f.value=f.options[el('mode').value==='main'?5:0].value;select()
}
function select(){
 const n=+current()[0].find(r=>r.seed===el('flow').value).n;
 el('req').replaceChildren();for(let j=1;j<=n;j++)el('req').add(new Option(j,j));
 el('req').value='1';draw()
}
function draw(){
 const s=el('flow').value,i=+el('req').value-1;
 for(const id of ['scores','strips','details'])el(id).replaceChildren();
 for(const flow of current()[0].filter(x=>x.seed===s)){
 const rs=current()[1].filter(x=>x.seed===s&&x.policy===flow.policy).sort((a,b)=>a.seq-b.seq),r=rs[i];
 const tr=add(el('scores'),'tr');
 for(const v of [flow.policy,flow.ontime+'/'+flow.n, +flow.urgent?flow.urgent_hits+'/'+flow.urgent:'—',flow.expired,flow.moe,fmt(flow.duration)])add(tr,'td',v);
 const band=add(el('strips'),'div');band.className='band';add(band,'b',flow.policy);
 const strip=add(band,'div');strip.className='strip';
 for(const x of rs){
 const btn=add(strip,'button');btn.style.background=+x.ontime?'#087967':+x.expired?'#657685':+x.correct?'#db993e':'#bd452c';
 btn.title='№'+(+x.seq+1)+' · '+x.task+' · '+fmt(x.latency)+' с';btn.setAttribute('aria-label',btn.title);
 if(+x.seq===i)btn.className='chosen';
 btn.onclick=()=>{el('req').value=+x.seq+1;draw()}
 }
 el('prompt').textContent=meta[r.task].prompt;
 el('desc').textContent=(+r.urgent?'Срочный':'Обычный')+' · поступил через '+fmt(r.arrival)+' с · лимит '+r.max_wait+' с';
 el('gold').textContent='Эталон — '+meta[r.task].expected;
 const d=add(el('details'),'tr');
 const status=+r.ontime?'✓ ': +r.expired?'Лимит ожидания':+r.correct?'Поздно · ':'Ошибка · ';
 for(const v of [r.policy,+r.expired?'—':r.target,r.depth,fmt(r.wait),fmt(r.latency)])add(d,'td',v);
 add(d,'td',status+(r.output==='{}'?r.answer:r.output)).className=+r.ontime?'g':'r';
 }
}
function step(k){const n=el('req').options.length;el('req').value=(+el('req').value-1+k+n)%n+1;draw()}
el('diff').onclick=()=>{const n=el('req').options.length;for(let k=1;k<=n;k++){
 const i=(+el('req').value-1+k)%n;
 if(new Set(current()[1].filter(x=>x.seed===el('flow').value&&+x.seq===i).map(x=>x.ontime)).size>1){step(k);return}
}};
el('mode').onchange=reset;el('flow').onchange=select;el('req').onchange=draw;el('prev').onclick=()=>step(-1);el('next').onclick=()=>step(1);reset()
</script></html>"""
meta={r["task"]:dict(prompt=r["prompt"],expected=r["expected"]) for r in table(OUT.parent/"pilot81/runs.csv")}
(OUT/"compare.html").write_text(page.replace("META",json.dumps(meta,ensure_ascii=False).replace("<","\\u003c")).replace("PAYLOAD",data),"utf8")
