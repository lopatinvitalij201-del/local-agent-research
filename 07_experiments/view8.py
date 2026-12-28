"""Self-contained queue explorer."""
import csv
import json
from pathlib import Path

out=Path(__file__).parent/"pilot8"
def table(name):
    with (out/(name+".csv")).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))
data=json.dumps([table(n) for n in ("runs","queues","servers")],ensure_ascii=False).replace("<","\\u003c")
page="""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>A6 · Пять режимов одной очереди</title>
<style>
body{font:16px/1.5 system-ui;color:#19313c;background:#f3f5f4;max-width:1100px;margin:4vh auto;padding:0 4%}
h1{letter-spacing:-.045em;font-size:clamp(26px,4vw,44px);margin:5px 0 20px}
article{background:white;padding:18px 24px;margin:16px 0;border-radius:14px}
nav,.row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}select,button{font:inherit;padding:8px;border:1px solid #a0b4b4;border-radius:8px;background:white;cursor:pointer}
small{font-weight:bold;color:#516572}h2{font-size:18px}
.row{margin:9px 0}.row b{width:70px}.row span{width:144px;text-align:right}
.bar{flex:1;background:#edf2f0;height:16px}.bar div{display:flex;height:100%}.bar i{background:#187670}.bar em{background:#e29a55}
p{margin:10px 0}section{overflow:auto}table{border-collapse:collapse;min-width:610px;width:100%;text-align:left}
th,td{border-bottom:1px solid #e1e6e6;padding:10px;vertical-align:top}td:nth-child(3){overflow-wrap:anywhere;max-width:420px}
.yes{color:#086144}.no{color:#ab301c}.tag{font-weight:bold}#q{font-size:19px}
</style>
<small>ЭТАП 08　 /　 15 ОЧЕРЕДЕЙ　 /　 540 ИСПОЛНЕНИЙ</small>
<h1>Сколько стоит выбор модели</h1>
<nav><label>Повтор <select id="rep"><option>1</option><option>2</option><option>3</option></select></label>
<label>Позиция <select id="pos"></select></label><button id="prev">←</button><button id="next">→</button></nav>
<article><h2>Время всей очереди · 36 заданий</h2>
<small><span style="color:#187670">■ Исполнение</span>　<span style="color:#a25a0a">■ Подготовка, загрузки и прочие расходы</span></small>
<div id="bars"></div><p id="servers"></p></article>
<article><small id="id"></small><p id="q"></p><p id="expected"></p><section><table>
<thead><tr><th>Режим</th><th>Модель</th><th>Ответ или запись</th><th>Итог</th><th>Время, с</th></tr></thead>
<tbody id="body"></tbody></table></section><p id="rule"></p></article>
<small>Время задания включает предшествующее переключение. Время очереди дополнительно учитывает финальную выгрузку. L0 выполняет запрос к архиву без генерации.</small>
<script>
const [runs,queues,servers]=PAYLOAD;
const el=id=>document.getElementById(id),order=['4B','8B','35B','L0+8B','A6'];
function add(parent,tag,v=''){const n=document.createElement(tag);n.textContent=v;parent.appendChild(n);return n;}
for(let n=1;n<=36;n++)el('pos').add(new Option(n,n));
function draw(){
 const rep=el('rep').value,i=+el('pos').value-1;
 const qs=queues.filter(q=>q.repeat===rep);
 const max=Math.max(...qs.map(q=>+q.duration));
 const bars=el('bars'),body=el('body');bars.replaceChildren();body.replaceChildren();
 for(const p of order){
  const q=qs.find(q=>q.policy===p),r=runs.find(x=>x.repeat===rep&&x.policy===p&&+x.position===i);
  const row=add(bars,'div');row.className='row';add(row,'b',p);
  const bar=add(row,'div');bar.className='bar';const item=add(bar,'div');
  add(item,'i').style.width=100*q.work/max+'%';add(item,'em').style.width=100*(q.duration-q.work)/max+'%';
  add(row,'span',(+q.duration).toFixed(1)+' с · '+q.wins+'/36');
  const tr=add(body,'tr');add(tr,'td',p);add(tr,'td',r.target);
  add(tr,'td',r.output==='{}'?r.answer:r.output);
  add(tr,'td',+r.success?'Зачёт':r.reason).className=+r.success?'yes':'no';
  add(tr,'td',(+r.wall).toFixed(4));
  if(p==='A6'){
    el('q').textContent=r.prompt;el('id').textContent=r.task;
    el('expected').textContent='Эталон — '+r.expected;
    const rule={'exact-record':'точная запись','one-read':'простое чтение','write':'запись','general':'обычный запрос','multiple-entities':'несколько объектов'};
    el('rule').textContent='A6 выбрал '+r.target+' · '+rule[r.rule]+' · до решения загружена '+(r.resident||'ни одна модель')+(+r.load?' · потребовалась загрузка':'');
  }
 }
 el('servers').textContent='Загрузки A6 по порядку — '+servers.filter(x=>x.rep===rep&&x.policy==='A6').map(s=>s.model+' ('+(+s.ready_from_request).toFixed(1)+' с)').join(' → ');
}
function move(n){el('pos').value=(+el('pos').value-1+n+36)%36+1;draw()}
el('rep').onchange=el('pos').onchange=draw;el('prev').onclick=()=>move(-1);el('next').onclick=()=>move(1);draw()
</script></html>"""
(out/"compare.html").write_text(page.replace("PAYLOAD",data),"utf8")
