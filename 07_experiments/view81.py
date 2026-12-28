"""Offline inspection of dispatch order, completion latency, and paired answers."""
import csv
import json
from pathlib import Path

out=Path(__file__).parent/"pilot81"
def table(name):
    with (out/(name+".csv")).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))
data=json.dumps([table(n) for n in ("runs","queues","servers")],ensure_ascii=False).replace("<","\\u003c")
page="""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>8.1 · Пакетная обработка</title>
<style>
body{font:16px/1.55 system-ui;background:#f0f3f5;color:#192f42;max-width:1120px;margin:3vh auto;padding:0 4vw}
h1{letter-spacing:-.04em;font-size:clamp(24px,4vw,40px);margin:4px 0 20px}
article{background:white;padding:20px 24px;border-radius:14px;margin:16px 0}
nav,.row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
small{font-weight:bold;color:#526675}button,select{font:inherit;border:1px solid #afbbc1;background:white;padding:7px;border-radius:6px;cursor:pointer}
h2{font-size:19px;margin:0 0 10px}
.row{margin:13px 0}.row b{width:62px}
.bar{flex:1;height:28px;border-radius:3px;background:#edf1f5;position:relative}
.bar i{height:100%;position:absolute;top:0}.bar em{height:36px;position:absolute;top:-4px;border-left:2px solid #142738;z-index:3}
.row span{width:140px;text-align:right}section{overflow:auto}
table{width:100%;min-width:700px;text-align:left;border-collapse:collapse}td,th{padding:10px;border-bottom:1px solid #e0e6eb}
td:last-child{overflow-wrap:anywhere;max-width:275px}.bad{color:#9c3723}.ok{color:#086243}
#q{font-size:19px}#delta{font-weight:600}
</style>
<small>ЭТАП 8.1　 /　 72 ЗАДАНИЯ　 /　 648 ИСПОЛНЕНИЙ</small>
<h1>Когда приходит ответ</h1>
<nav><label>Повтор <select id="rep"><option>1</option><option>2</option><option>3</option></select></label>
<label>Запрос <select id="num"></select></label><button id="prev">←</button><button id="next">→</button>
<button id="worst">Самое большое отставание от A6</button></nav>
<article><h2>Работа моделей в реальном времени очереди</h2>
<small>▥ Подготовка и смена моделей　 <span style="color:#5368ad">■ 4B</span>　
<span style="color:#087469">■ 8B</span>　<span style="color:#b96029">■ 35B MoE</span>　│ Ответ на выбранный запрос</small>
<div id="bars"></div><small id="scale"></small>
<p id="delta"></p></article>
<article><small id="id"></small><p id="q"></p><p id="gold"></p>
<section><table><thead><tr><th>Режим</th><th>Путь</th><th>Порядок</th><th>Ожидание, с</th><th>Ответ к, с</th><th>Результат</th></tr></thead>
<tbody id="rows"></tbody></table></section>
<p id="info"></p></article>
<p>Все задания доступны с начала очереди. Ожидание отсчитывается до начала обслуживания, время ответа включает загрузку и исполнение. Короткие операции L0 могут быть не видны в масштабе диаграммы. Справа от полосы указаны полное время и число верных ответов.</p>
<script>
const [runs,queues,servers]=PAYLOAD,policies=['L0+8B','A6','A6.1'];
const el=id=>document.getElementById(id),fmt=n=>(+n).toFixed(2);
const color={'4B':'#5368ad','8B':'#087469','35B':'#b96029','L0':'#404b58'};
function add(p,k,t=''){const n=document.createElement(k);n.textContent=t;p.appendChild(n);return n}
for(let i=1;i<=72;i++)el('num').add(new Option(i,i));
function draw(){
 const rep=+el('rep').value,i=+el('num').value-1;
 const qs=queues.filter(q=>+q.repeat===rep),max=Math.max(...qs.map(q=>+q.duration));
 el('rows').replaceChildren();el('bars').replaceChildren();
 for(const p of policies){
  const q=qs.find(q=>q.policy===p),list=runs.filter(r=>+r.repeat===rep&&r.policy===p);
  const r=list.find(x=>+x.arrival===i);
  const row=add(el('bars'),'div');row.className='row';add(row,'b',p);
  const bar=add(row,'div');bar.className='bar';
  function seg(a,b,c){const node=add(bar,'i');Object.assign(node.style,{left:(100*a/max)+'%',width:(100*(b-a)/max)+'%',background:c})}
  seg(0,+q.duration,'repeating-linear-gradient(120deg,#ccd4db,#ccd4db 3px,#adbcc7 3px,#adbcc7 5px)');
  for(const x of list)seg(x.completion-x.infer_s,+x.completion,color[x.target]);
  add(bar,'em').style.left=(100*r.completion/max)+'%';
  add(row,'span',fmt(q.duration)+' с · '+q.wins+'/72');
  const tr=add(el('rows'),'tr');
  for(const v of [p,r.target,+r.position+1,fmt(r.wait),fmt(r.completion)])add(tr,'td',v);
  add(tr,'td',(+r.success?'✓ ':'✗ ')+(r.output==='{}'?r.answer:r.output)).className=+r.success?'ok':'bad';
  if(p==='A6.1'){
    el('q').textContent=r.prompt;el('id').textContent=r.task+' · '+(+r.new?'Новое задание':'Этап 8');
    el('gold').textContent='Эталон — '+r.expected;
    const d=+r.delta_vs_A6_s;
    el('delta').textContent='A6.1 дала этот ответ на '+fmt(Math.abs(d))+' с '+(d>0?'позже':'раньше')+', чем A6.';
    el('info').textContent='Загрузки A6.1 — '+servers.filter(x=>x.policy===p&&+x.rep===rep).map(x=>x.model+' ('+fmt(x.ready_from_request)+' с до готовности)').join(' → ');
  }
 }
 el('scale').textContent='Общая шкала от 0 до '+fmt(max)+' с';
}
function move(n){el('num').value=(+el('num').value+n+71)%72+1;draw()}
el('worst').onclick=()=>{const r=runs.filter(r=>r.policy==='A6.1'&&+r.repeat===+el('rep').value).sort((a,b)=>b.delta_vs_A6_s-a.delta_vs_A6_s)[0];el('num').value=+r.arrival+1;draw()};
el('rep').onchange=el('num').onchange=draw;el('prev').onclick=()=>move(-1);el('next').onclick=()=>move(1);draw()
</script></html>"""
(out/"compare.html").write_text(page.replace("PAYLOAD",data),"utf8")
