"""Standalone comparison of order, model preparation and overload warnings."""
import json
from analyze87 import OUT,table,exp
def read(k):return table(OUT/(k+".csv"))
def payload():
    data={name:read(name) for name in ("runs","phases","prediction","overload","recovery","warnings")}
    rows=read("events")
    data["events"]={}
    for p,m,_ in exp.cases():
        data["events"].setdefault(p,{})[m]=sorted([r for r in rows if r["mode"]==m and r["profile"]==p],key=lambda r:int(r["seq"]))
    data["questions"]={r["task"]:exp.x.TASK[r["task"]]["prompt"] for r in rows}
    return data

page="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Этап 8.7 · Диагностика и прогноз нагрузки</title>
<style>
body{background:#eff3f5;color:#17374b;font:16px/1.45 system-ui;max-width:1100px;margin:3vh auto;padding:0 3%}
article{padding:22px;background:white;margin:18px 0;border-radius:14px;overflow:auto}table{width:100%;border-collapse:collapse;text-align:left}td,th{border-bottom:1px solid #e3e9ec;padding:.55em}
h1,h2{line-height:1.15}h2{font-size:20px;margin-top:0}button,input,select{background:white;color:inherit;font:inherit;border-radius:6px;border:1px solid #90a9bd;padding:.42em;margin:3px}button{cursor:pointer}input{width:5.5em}
svg{min-width:720px;width:100%;display:block}small{color:#4e6979}.bad{color:#b44118}.good{color:#00775d}.bar{display:flex;min-width:250px;height:19px}.bar i{display:block}
</style>
<small>ЭТАП 8.7　/　ВОСЕМЬ ФИЗИЧЕСКИХ ПРОГОНОВ</small>
<h1>Как меняется результат при смене порядка</h1>
<label>Серия <select id="profile"><option value="forward">Прямая · A6.3 → A6.7</option><option value="reverse">Обратная · A6.7 → A6.3</option></select></label>
<article><table><thead><tr><th>Режим</th><th>Верно в срок</th><th>Сложные</th><th>Срочные</th><th>Отказы</th><th>Переходы</th><th>Восстановление</th></tr></thead><tbody id="totals"></tbody></table>
<small>Порядок строк соответствует запуску. Время восстановления — медиана по девяти всплескам. Отказ учитывается как неуспех.</small></article>
<article><h2>Прогноз на следующие 10 секунд</h2>
<p id="metrics"></p><div id="chart"></div>
<small>Зелёная линия — вероятность перегрузки. Оранжевые точки — фактическая перегрузка в следующие 10 секунд. Серые полосы обозначают всплески. Оценки сделаны в моменты поступления модельных запросов.</small>
<p id="advance"></p></article>
<article><h2>Из чего складывается подготовка модели</h2>
<label>Режим <select id="mode"><option>A6.3</option><option>A6.5</option><option>A6.6</option><option selected>A6.7</option></select></label>
<button id="slow">Самый долгий запуск серии</button>
<p id="legend"></p><small>Все значения в секундах. Красным отмечены аномалии. Длина полосы соответствует общей длительности относительно максимума выбранного режима. Наведите указатель на участок, чтобы узнать длительность.</small>
<table><thead><tr><th>С начала</th><th>Модель</th><th>Всего</th><th>Этапы</th><th>Проверка весов</th><th>Готовность</th></tr></thead><tbody id="loads"></tbody></table></article>
<article><h2>Сравнить ответы</h2><label>Номер <input type="number" min="1" max="1421" id="idx" value="1"></label><button id="prev">←</button><button id="next">→</button><button id="diff">Следующее расхождение</button>
<p id="question"></p><small id="desc"></small>
<table><thead><tr><th>Режим</th><th>Маршрут</th><th>Ожидание, с</th><th>До результата, с</th><th>Ответ</th></tr></thead><tbody id="answers"></tbody></table>
<small>При пропуске или отказе указано время регистрации.</small></article>
<script>
const d=PAYLOAD,el=id=>document.getElementById(id),profile=()=>el('profile').value,select=k=>d[k].filter(r=>r.profile===profile()),fmt=x=>(+x).toFixed(2),pct=x=>(100*x).toFixed(1)+'%';
function add(parent,tag,text=''){const n=document.createElement(tag);n.textContent=text;parent.appendChild(n);return n}
function row(id,xs){let tr=add(el(id),'tr');return xs.map(v=>add(tr,'td',v))}
const keys=['unload','hash_s','spawn','health','other'],labels=['Остановка','Проверка весов','Создание процесса','До готовности','Прочее'],colors=['#9966ad','#2868a7','#d1ad32','#04816b','#a1aab0'];
labels.forEach((s,k)=>add(el('legend'),'span','■ '+s+'　').style.color=colors[k]);
function phases(){
 const xs=select('phases').filter(x=>x.mode===el('mode').value),max=Math.max(...xs.map(x=>+x.total));
 el('loads').replaceChildren();for(const r of xs){
 const td=row('loads',[fmt(r.at),r.model,fmt(r.total),'',fmt(r.hash_s),fmt(r.health)]);
 if(+r.flag)td[2].className='bad';
 let bar=add(td[3],'div');bar.className='bar';
 keys.forEach((key,k)=>{let part=add(bar,'i');part.style.background=colors[k];part.style.width=(100*r[key]/max)+'%';part.title=labels[k]+' · '+(+r[key]).toFixed(3)+' с'})
 }}
function show(i){
 const groups=Object.values(d.events[profile()]),n=groups[0].length;
 i=Math.max(0,Math.min(n-1,Math.floor(i)));el('idx').value=i+1;
 const a=groups[0][i];el('question').textContent=d.questions[a.task];el('desc').textContent='Поступление '+fmt(a.arrival)+' с · лимит '+a.ttl+' с · '+(+a.urgent?'срочный':'обычный')+' · исходный маршрут '+a.preferred;
 el('answers').replaceChildren();for(const g of groups){const r=g[i],text=r.reason==='EXPIRED'?'Срок истёк':r.target==='reject'?'Отказ':(+r.hit?'✓ ': +r.ok?'Поздно · ':'Ошибка · ')+(r.output==='{}'?r.text:r.output);
 row('answers',[r.mode,r.target,fmt(r.wait),fmt(r.latency),text])[4].className=+r.hit?'good':'bad'}
}
function step(k,diff=false){let gs=Object.values(d.events[profile()]),n=gs[0].length;for(let j=1;j<=n;j++){let i=(+el('idx').value-1+k*j+n)%n;if(!diff||new Set(gs.map(g=>g[i].hit)).size>1){show(i);return}}}
function draw(){
 el('totals').replaceChildren();for(let r of select('runs')){
 const a=select('recovery').filter(x=>x.mode===r.mode).map(x=>+x.recovery).sort((a,b)=>a-b);
 row('totals',[r.mode,r.hit+'/'+r.n,r.hard_hit+'/'+r.hard,r.urgent_hit+'/'+r.urgent,r.reject,r.switches,fmt(a[4])+' с'])}
 const [f,b]=select('prediction');el('metrics').textContent='A6.7 · полнота '+pct(f.recall)+' · точность '+pct(f.precision)+' · оценка Брайера '+(+f.brier).toFixed(3)+'. У простого повтора состояния '+(+b.brier).toFixed(3)+'. Меньше — лучше.';
 const xs=select('overload'),x=t=>48+t/2;
 let svg='<svg viewBox="0 0 1000 225" role="img" aria-label="Перегрузка и вероятность во времени">';
 for(let t=100;t<1800;t+=200)svg+='<rect x="'+x(t)+'" width="10" height="190" fill="#e0e7ea"/>';
 for(let k of [0,.5,1]){let y=180-k*140;svg+='<path d="M48 '+y+'h900" stroke="#c5d5dd"/><text x="3" y="'+(y+4)+'">'+100*k+'%</text>'}
 for(let t=0;t<=1800;t+=180)svg+='<text x="'+(x(t)-5)+'" y="215">'+t/60+' м</text>';
 for(const r of xs)if(+r.actual)svg+='<circle cx="'+x(r.at)+'" cy="17" r="2" fill="#ce6c29"/>';
 el('chart').innerHTML=svg+'<polyline fill="none" stroke="#00806a" stroke-width="2" points="'+xs.map(r=>x(r.at)+','+(180-140*r.forecast)).join(' ')+'"/></svg>';
 el('advance').textContent='За 10 секунд перед всплеском хотя бы одно предупреждение было в '+select('warnings').filter(r=>r.method==='forecast'&&+r.advance).length+' из 9 случаев. Прогноз относится к объёму работы, поэтому сигнал возможен и без всплеска.';
 phases();show(+el('idx').value-1)
}
el('profile').onchange=draw;el('mode').onchange=phases;el('slow').onclick=()=>{el('mode').value=select('phases').sort((a,b)=>b.total-a.total)[0].mode;phases()};
el('idx').onchange=()=>show(+el('idx').value-1);el('prev').onclick=()=>step(-1);el('next').onclick=()=>step(1);el('diff').onclick=()=>step(1,true);draw()
</script></html>"""
if __name__=="__main__":
    (OUT/"compare.html").write_text(page.replace("PAYLOAD",json.dumps(payload(),ensure_ascii=False).replace("<","\\u003c")),"utf8")
