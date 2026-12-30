"""Offline drill-down over all matched results and forecasts."""
import json
from analyze86 import OUT,exp,table

def read(name):return table(OUT/(name+".csv"))
def payload():
    data={}
    events=read("events")
    for m in exp.MODES:
        rows=sorted((r for r in events if r["mode"]==m),key=lambda r:int(r["seq"]))
        if m in ("A6.5","A6.6"):
            for e in read("eta6"+m[-1]):rows[int(e["seq"])]["forecast"]=e
        data[m]=rows
    questions={x["task"]:exp.x.TASK[x["task"]]["prompt"] for x in data["A6.3"]}
    return dict(runs=read("totals"),events=data,questions=questions,calibration=read("calibration")[0])

page="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>A6.6 · Точность и время ответа</title><style>
body{max-width:1100px;margin:4vh auto;padding:0 3%;font:16px/1.5 system-ui;background:#eff4f5;color:#163647}
section{background:white;padding:20px;border-radius:12px;overflow:auto;margin:14px 0}h1,h2{line-height:1.16}h2{font-size:20px;margin-top:0}
table{border-collapse:collapse;width:100%;text-align:left}th,td{border-bottom:1px solid #dee8ed;padding:.6em}
button,input,select{background:white;border:1px solid #a9bdc8;color:inherit;padding:7px;border-radius:5px;font:inherit;margin:3px}
button{cursor:pointer}input{width:6em}small{color:#476277}.ok{color:#087760}.bad{color:#b64021}svg{display:block;min-width:670px;width:100%}
</style><small>ЭТАП 8.6　/　30 МИНУТ НА РЕЖИМ</small>
<h1>Что меняет самокалибровка</h1>
<section><table><thead><tr><th>Режим</th><th>Верно в срок</th><th>Сложные</th><th>Срочные</th><th>Отказы</th><th>Восстановление</th></tr></thead><tbody id="totals"></tbody></table>
<p>Восстановление — медианное время закрытия накопленных запросов после девяти всплесков. Ранний отказ сокращает это время и считается неуспехом.</p></section>
<section><h2>Сколько запросов к модели остаётся в работе</h2>
<div id="graph"></div><div id="legend"></div><small>По секундам, включая выполняемый запрос. Светлые полосы обозначают всплески, чёрная линия — выбранный запрос. Нажмите на график, чтобы перейти к ближайшему поступлению.</small></section>
<section><h2>Сопоставление по запросу</h2>
<label>№ <input id="idx" type="number" min="1" max="1401" value="1"></label>
<button id="prev">←</button><button id="next">→</button>
<select id="filter"><option value="all">Все запросы</option><option value="diff">Разные результаты</option><option value="reject">Отказ A6.6</option><option value="outside">За пределами диапазона</option><option value="moe">Ответ 35B в A6.6</option><option value="late">Срок пропущен в A6.6</option></select>
<p id="q"></p><small id="details"></small>
<table><thead><tr><th>Режим</th><th>Маршрут</th><th>Прогноз</th><th>Ожидание</th><th>До результата</th><th>Ответ</th></tr></thead><tbody id="answers"></tbody></table>
<p id="detail"></p><div id="interval"></div><small id="note"></small></section>
<script>
const data=PAYLOAD,el=k=>document.getElementById(k),groups=Object.values(data.events),n=groups[0].length;
const colors=['#3366b4','#733faa','#c04821','#007c68'],s=t=>(+t).toFixed(2)+' с';
function row(id,items){let tr=document.createElement('tr'),td;el(id).appendChild(tr);for(let x of items){td=document.createElement('td');td.textContent=x;tr.appendChild(td)}return td}
data.runs.forEach((r,j)=>{row('totals',[r.mode,r.hit+'/'+r.n,r.hard_hit+'/'+r.hard,r.urgent_hit+'/'+r.urgent,r.reject,s(r.median_recovery)]);
let a=document.createElement('span');a.style.color=colors[j];a.textContent='● '+r.mode+'　';el('legend').appendChild(a)});
const end=Math.ceil(Math.max(...groups.flat().map(r=>+r.end))/60)*60;
const lines=groups.map(g=>{let v=Array(end+2).fill(0),k=0;for(let r of g)if(!+r.cpu&&r.target!=='reject'){v[Math.ceil(+r.arrival)]++;v[Math.ceil(+r.end)]--}return v.slice(0,end+1).map(x=>k+=x)});
const x=t=>45+t*921/end,top=Math.ceil(Math.max(...lines.flat())/10)*10;
let svg='<svg viewBox="0 0 1000 260" aria-label="Запросы по секундам" role="img">';
for(let a=100;a<1800;a+=200)svg+='<rect x="'+x(a)+'" width="'+(x(20)-45)+'" height="225" fill="#fff0d2"/>';
for(let k=0;k<=top;k+=10){let y=220-200*k/top;svg+='<path d="M45 '+y+'h921" stroke="#d7e3eb"/><text x="10" y="'+(y+4)+'">'+k+'</text>'}
for(let k=0;k<=1800;k+=180)svg+='<text x="'+(x(k)-9)+'" y="248">'+(k/60)+' м</text>';
lines.forEach((v,j)=>{svg+='<polyline fill="none" stroke="'+colors[j]+'" stroke-width="2" points="'+v.map((c,t)=>x(t)+','+(220-200*c/top)).join(' ')+'"/>'});
el('graph').innerHTML=svg+'<path id="mark" stroke="#162e3e" stroke-width="2"/></svg>';
el('graph').onclick=e=>{let rect=el('graph').firstChild.getBoundingClientRect(),t=((e.clientX-rect.left)*1000/rect.width-45)*end/921;
let q=groups[0];show(q.reduce((i,r,k)=>Math.abs(r.arrival-t)<Math.abs(q[i].arrival-t)?k:i,0))};
function show(i){
 i=Math.max(0,Math.min(n-1,Math.floor(i)));el('idx').value=i+1;el('answers').replaceChildren();
 let a=groups[0][i],b=groups[3][i],f=b.forecast;
 el('q').textContent=data.questions[a.task];el('details').textContent='Поступление '+s(a.arrival)+' · срок '+s(a.ttl)+' · '+(+a.urgent?'срочный':'обычный')+' · исходный маршрут '+a.preferred;
 el('mark').setAttribute('d','M'+x(a.arrival)+' 0v225');
 for(let g of groups){let r=g[i],text=r.reason==='EXPIRED'?'Срок истёк до старта':r.target==='reject'?'Отказ при поступлении':(+r.hit?'✓ ': +r.ok?'Поздно · ':'Ошибка · ')+(r.output==='{}'?r.text:r.output);
 row('answers',[r.mode,r.target,r.forecast?s(r.forecast.predicted):'—',s(r.wait),s(r.latency),text]).className=+r.hit?'ok':'bad'}
 el('detail').textContent=f?'A6.6 · диапазон от '+s(f.lower)+' до '+s(f.upper)+' · вероятность срочного запроса за 10 с '+(100*f.p10).toFixed(1)+'% · наблюдений для поправки '+f.count:'CPU · прогноз очереди моделей не применяется';
 el('interval').innerHTML='';
 if(f){let px=t=>30+920*t/Math.max(+f.upper,+f.actual,1);
 el('interval').innerHTML='<svg viewBox="0 0 1000 52"><rect x="'+px(f.lower)+'" width="'+(px(f.upper)-px(f.lower))+'" y="12" height="28" rx="7" fill="#c5e9df"/><path d="M'+px(f.predicted)+' 4v44" stroke="#007c68" stroke-width="4"/>'+(+f.started?'<circle cx="'+px(f.actual)+'" cy="26" r="8" fill="#173548"/>':'')+'</svg>'}
 el('note').textContent='Полоса — интервал A6.6, зелёная линия — прогноз, точка — время ответа. При отказе или истечении срока до старта в таблице показано время регистрации. Целевое покрытие 80%, измеренное '+(data.calibration.coverage*100).toFixed(1)+'%.'
}
function step(d){let start=+el('idx').value-1;for(let k=1;k<=n;k++){let i=(start+k*d+n)%n,r=groups[3][i],f=r.forecast;
if(({all:true,diff:new Set(groups.map(g=>g[i].hit)).size>1,reject:r.target==='reject',outside:f&&+f.started&&!+f.covered,moe:r.target==='35B',late:f&&+f.missed})[el('filter').value]){show(i);return}}}
el('next').onclick=()=>step(1);el('prev').onclick=()=>step(-1);el('idx').onchange=()=>show(+el('idx').value-1);el('filter').onchange=()=>step(1);show(0)
</script></html>"""
if __name__=="__main__":
    (OUT/"compare.html").write_text(page.replace("PAYLOAD",json.dumps(payload(),ensure_ascii=False).replace("<","\\u003c")),"utf8")
