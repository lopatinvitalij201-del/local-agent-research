"""Build an offline visual comparison from audited CSVs only."""
from analyze85 import OUT,table,exp
import json
def read(name):return table(OUT/(name+".csv"))
data={}
events=read("events")
eta={(r["profile"],r["seq"]):r for r in read("eta")}
for p,m,_ in exp.cases():
    def select(xs):return [x for x in xs if x["profile"]==p and x["mode"]==m]
    rows=sorted(select(events),key=lambda r:int(r["seq"]))
    for x in rows:x["question"]=exp.x.TASK[x["task"]]["prompt"]
    if m=="A6.5":
        for x in rows:x["eta"]=eta.get((p,x["seq"]))
    data.setdefault(p,{})[m]=dict(events=rows,servers=select(read("servers")),run=select(read("runs"))[0])
page="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>A6.5 · Прогноз времени завершения</title>
<style>
body{font:16px/1.5 system-ui;color:#173648;background:#f1f4f7;max-width:1060px;margin:3vh auto;padding:0 3%}article{background:white;border-radius:14px;padding:20px;margin:18px 0;overflow:auto}
table{width:100%;border-collapse:collapse;text-align:left}td,th{padding:.5em;border-bottom:1px solid #dfe8ec}button,select,input{font:inherit;margin:3px;padding:6px;border-radius:6px;border:1px solid #acbecb;background:white;color:inherit}button{cursor:pointer}small{color:#466373}svg{min-width:580px;display:block;width:100%}.good{color:#05745e}.bad{color:#ac431d}h1{line-height:1.2}input{width:5em}
</style>
<small>ЭТАП 8.5　/　ФИЗИЧЕСКИЕ ИЗМЕРЕНИЯ</small>
<h1>Как прогноз влияет на очередь и сроки</h1>
<label>Поток <select id="profile"><option value="2">Первый · 460 запросов</option><option value="3">Второй · 480 запросов</option></select></label>
<article><table><thead><tr><th>Режим</th><th>Верно в срок</th><th>Сложные</th><th>Срочные</th><th>Отказы</th><th>P95 ожидания сложных</th></tr></thead><tbody id="stats"></tbody></table>
<p>Число незавершённых запросов к моделям по секундам, включая исполняемый. Вертикальные полосы обозначают всплески. Под графиком показаны интервалы работы серверов.</p>
<div id="chart"></div>
<small style="color:#3266ac">■ A6.3</small>　<small style="color:#018271">■ A6.4</small>　<small style="color:#c44532">■ A6.5</small>　<small style="color:#6848a8">■ 35B MoE</small>　<small style="color:#93abc3">■ 8B</small>　<small>Серая полоса — подготовка. Чёрная линия — поступление выбранного запроса.</small></article>
<article><label>Запрос № <input id="idx" type="number" min="1" value="1"></label>
<button id="prev">←</button><button id="next">→</button><button id="diff">Следующее расхождение</button><button id="reject">Отказ A6.5</button><button id="miss">Срок пропущен при положительном прогнозе</button>
<p id="question"></p><small id="desc"></small><p id="eta"></p>
<table><thead><tr><th>Режим</th><th>Маршрут</th><th>Ожидание</th><th>До результата</th><th>Ответ</th></tr></thead><tbody id="answers"></tbody></table>
<small>Время в секундах от поступления, включая ожидание загрузки. При пропуске срока указано время регистрации. Отказ учитывается как неуспех.</small></article>
<script>
const data=PAYLOAD,el=k=>document.getElementById(k),group=()=>['A6.3','A6.4','A6.5'].map(m=>data[el('profile').value][m]),size=()=>group()[0].events.length;
function row(id,items){const tr=document.createElement('tr');el(id).appendChild(tr);let td;for(let v of items){td=document.createElement('td');td.textContent=v;tr.appendChild(td)}return td}
function draw(){
const [a,b,c]=group(),n=size(),i=Math.min(n,Math.max(1,Math.round(+el('idx').value)||1))-1;
el('idx').max=n;el('idx').value=i+1;el('answers').replaceChildren();el('stats').replaceChildren();
let end=Math.ceil(Math.max(...group().map(g=>+g.run.duration))/60)*60;
const x=t=>70+900*t/end;
let svg='<svg viewBox="0 0 1000 365" role="img" aria-label="Очередь и модели во времени">';
function rect(t,u,y,h,c){svg+='<rect x="'+x(t)+'" width="'+(x(u)-x(t))+'" y="'+y+'" height="'+h+'" fill="'+c+'"/>'}
const label=(xx,y,v)=>svg+='<text x="'+xx+'" y="'+y+'" fill="#415668" font-size="15">'+v+'</text>';
for(let t of [100,300,500])rect(t,t+20,10,307,'#ffedcf');
const series=group().map(g=>{
const delta=Array(end+2).fill(0);for(let r of g.events)if(!+r.cpu && r.target!=='reject'){delta[Math.ceil(+r.arrival)]++;delta[Math.ceil(+r.end)]--}
let count=0;return delta.slice(0,end+1).map(d=>count+=d)});
let top=Math.ceil(Math.max(...series.flat())/10)*10;
for(let k=0;k<=top;k+=10){let y=200-180*k/top;label(30,y+5,k);rect(0,end,y,1,'#dce4ec')}
for(let k=0;k<=end;k+=60)label(x(k)-8,349,k+' с');
for(let [j,g] of group().entries()){
const h=g.run,v=g.events[i],y=225+34*j;
row('stats',[h.mode,h.hit+'/'+h.n,h.hard_hit+'/'+h.hard,h.urgent_hit+'/'+h.urgent,h.reject,h.wait95+' с']);
svg+='<polyline fill="none" stroke="'+['#3266ac','#018271','#c44532'][j]+'" stroke-width="2.5" points="'+series[j].map((c,t)=>x(t)+','+(200-c*180/top)).join(' ')+'"/>';
label(12,y+15,h.mode);for(let s of g.servers){rect(s.request,s.ready,y,18,'#ddd');const next=g.servers[g.servers.indexOf(s)+1];rect(s.ready,next?next.request:h.duration,y,18,s.model==='35B'?'#6848a8':'#93abc3')}
let answer=v.reason==='OVERLOAD'?'Отказ при перегрузке':v.reason==='EXPIRED'?'Срок истёк до старта':(+v.hit?'✓ ': +v.ok?'Поздно · ':'Ошибка · ')+(v.output==='{}'?v.text:v.output);
row('answers',[h.mode,v.target,(+v.wait).toFixed(3),(+v.latency).toFixed(3),answer]).className=+v.hit?'good':'bad';
}
let r=a.events[i];rect(+r.arrival,+r.arrival+1.2,10,307,'#1e2d39');el('chart').innerHTML=svg+'</svg>';
el('question').textContent=r.question;el('desc').textContent='Поступление '+(+r.arrival).toFixed(2)+' с · срок '+r.ttl+' с · '+(+r.urgent?'срочный':'обычный')+' · исходный маршрут '+r.preferred;
let h=c.events[i].eta;
el('eta').textContent=h?'A6.5 · прогноз при поступлении '+(+h.predicted).toFixed(2)+' с · занято мест '+h.depth+' · '+(h.started==='1'?'фактически '+(+h.actual).toFixed(2)+' с · разность '+(+h.error).toFixed(2)+' с':h.action==='accept'?'истёк срок до старта':'отказ, фактическое время неизвестно'):'CPU · прогноз очереди моделей не применяется'
}
function step(k,match=()=>true){const [a,b,c]=group(),n=size();for(let d=1;d<=n;d++){let i=(+el('idx').value-1+d*k+n)%n;if(match(a.events[i],b.events[i],c.events[i])){el('idx').value=i+1;draw();return}}}
el('profile').onchange=()=>{el('idx').value=1;draw()};el('idx').onchange=draw;el('prev').onclick=()=>step(-1);el('next').onclick=()=>step(1);el('diff').onclick=()=>step(1,(a,b,c)=>a.hit!==b.hit||a.hit!==c.hit);el('reject').onclick=()=>step(1,(a,b,c)=>c.target==='reject');el('miss').onclick=()=>step(1,(a,b,c)=>c.eta&&+c.eta.missed);draw()
</script></html>"""
(OUT/"compare.html").write_text(page.replace("PAYLOAD",json.dumps(data,ensure_ascii=False).replace("<","\\u003c")),"utf8")
