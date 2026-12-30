"""Offline exploration of measured preparation time, residency, and disk rates."""
from analyze88 import OUT,table,exp
from collections import defaultdict
import json
def data():
    d={k:table(OUT/(k+".csv")) for k in ("cost","phases","windows","recovery")}
    samples=defaultdict(list)
    for r in table(OUT/"samples.csv"):
        samples[r["folder"]].append([round(float(r[k]),3) for k in ("t","read","disk","cpu","available")])
    d["samples"]=samples
    rows=table(OUT/"events.csv")
    d["events"]={}
    for p,m,_ in exp.cases():
        subset=sorted((r for r in rows if r["profile"]==p and r["mode"]==m),key=lambda r:int(r["seq"]))
        d["events"].setdefault(p,{})[m]=[[x[k] for k in ("task","arrival","ttl","target","latency","reason","hit","text","output")] for x in subset]
    d["questions"]={x["task"]:exp.x.TASK[x["task"]]["prompt"] for x in rows}
    return d

page="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>A6.8 · Непериодические потоки и подготовка моделей</title>
<style>
body{background:#eff2f5;color:#193447;font:16px/1.46 system-ui;max-width:1100px;margin:4vh auto;padding:0 3%}h1,h2{line-height:1.2}h2{font-size:21px;margin-top:0}
section{background:white;border-radius:14px;padding:22px;overflow:auto;margin:18px 0}small{color:#4a6374}table{width:100%;border-collapse:collapse;text-align:left}td,th{padding:.55em;border-bottom:1px solid #dce4ec}
button,select,input{font:inherit;background:white;color:inherit;border-radius:6px;border:1px solid #a1b4c3;padding:6px;margin:3px}input{width:5em}
svg{min-width:690px;width:100%}button{cursor:pointer}.bad{color:#ae411a}.ok{color:#007361}
</style>
<small>ЭТАП 8.8　 /　ИЗМЕРЕНИЯ НА НОУТБУКЕ</small><h1>Когда система загружает и удерживает модель</h1>
<label>Поток <select id="series"><option value="first">1 · 1 370 запросов</option><option value="second">2 · 1 325 запросов</option></select></label>
<section><table><thead><tr><th>Режим</th><th>Верно в срок</th><th>Сложные</th><th>Отказы</th><th>Смены</th><th>Подготовка</th><th>Восстановление</th></tr></thead><tbody id="runs"></tbody></table>
<p>Режимы в порядке запуска. Время подготовки включает первый запуск. Восстановление — медиана времени закрытия накопленных запросов после всплесков.</p>
<div id="timeline"></div><small><b style="color:#3973a4">■ 8B</b>　<b style="color:#087864">■ 35B MoE</b>　<b style="color:#c87922">■ Подготовка</b>　▥ Фон обозначает всплески. Выберите любой интервал модели для разбора запуска.</small></section>
<section><h2>Диагностика чтения весов</h2><select id="launch" aria-label="Подготовка модели"></select><button id="slow">Самая долгая подготовка</button>
<p id="summary"></p><div id="speed"></div><small><b style="color:#1b699e">■ Чтение процессом</b>　<b style="color:#ba4e39">■ Физическое чтение накопителя</b>　Вертикальная линия — запуск процесса сервера. Слева счётчики процесса проверки весов, справа — сервера. Измерения системы включают фоновые операции.</small>
<p id="ram"></p></section>
<section><h2>Сравнить ответы</h2><label>№ <input type="number" min="1" id="idx" value="1"></label><button id="prev">←</button><button id="next">→</button><button id="diff">Следующее расхождение</button><button id="keep">Удержание 35B</button>
<p id="q"></p><small id="when"></small>
<table><thead><tr><th>Режим</th><th>Маршрут</th><th>До результата</th><th>Ответ</th></tr></thead><tbody id="answers"></tbody></table><small>Для пропущенных и отклонённых запросов указано время регистрации.</small></section>
<script>
const d=PAYLOAD,el=id=>document.getElementById(id),profile=()=>el('series').value,select=k=>d[k].filter(r=>r.profile===profile()),groups=()=>d.events[profile()],fmt=n=>(+n).toFixed(2)+' с';
function row(id,vals){let tr=document.createElement('tr');el(id).appendChild(tr);let cell;for(let v of vals){cell=document.createElement('td');cell.textContent=v;tr.appendChild(cell)}return cell}
const svg=(h,label)=>'<svg viewBox="0 0 1000 '+h+'" role="img" aria-label="'+label+'">';
function load(){
 const r=select('phases')[+el('launch').value],a=d.samples[r.folder];
 el('summary').textContent=(+r.flag?'Аномалия · ':'')+'всего '+fmt(r.total)+' · остановка '+fmt(r.unload)+' · проверка весов '+fmt(r.hash_s)+' · создание процесса '+fmt(r.spawn)+' · ожидание готовности '+fmt(r.health)+' · прочее '+fmt(r.other);
 const max=Math.ceil(Math.max(1,...a.flatMap(x=>[x[1],x[2]]))/500)*500,end=Math.max(a.at(-1)[0],r.total-r.unload),X=t=>78+875*t/end,Y=y=>200-y*165/max;
 let s=svg(236,'МиБ в секунду');
 for(let i=0;i<=4;i++){let v=Math.round(i*max/4);s+='<path d="M78 '+Y(v)+'h875" stroke="#dde5eb"/><text x="10" y="'+(Y(v)+5)+'">'+v+'</text><text x="'+(X(i*end/4)-10)+'" y="225">'+fmt(i*end/4)+'</text>'}
 s+='<text x="8" y="16">МиБ/с</text><path d="M'+X(+r.hash_s)+' 25v175" stroke="#566575" stroke-dasharray="5 4"/>';
 for(let k of [1,2])s+='<polyline fill="none" stroke="'+(k===1?'#1b699e':'#ba4e39')+'" stroke-width="'+(k===1?4:2)+'" points="'+a.map(z=>X(z[0])+','+Y(z[k])).join(' ')+'"/>';
 el('speed').innerHTML=s+'</svg>';el('ram').textContent='Минимум доступной ОЗУ во время подготовки '+Math.round(Math.min(...a.map(z=>z[4])))+' МиБ · журнал '+r.folder
}
function launch(i){el('launch').value=i;load()}
function show(i){
 const a=Object.values(groups())[0],n=a.length;i=Math.max(0,Math.min(n-1,Math.floor(i)));
 el('idx').max=n;el('idx').value=i+1;el('q').textContent=d.questions[a[i][0]];el('when').textContent='Поступление '+fmt(a[i][1])+' · срок '+fmt(a[i][2]);el('answers').replaceChildren();
 for(let [m,g] of Object.entries(groups())){let r=g[i];row('answers',[m,r[3],fmt(r[4]),r[5]==='OVERLOAD'?'Отказ при поступлении':r[5]==='EXPIRED'?'Пропуск до старта':(+r[6]?'✓ ':r[5]==='PASS'?'Поздно · ':'Ошибка · ')+(r[8]==='{}'?r[7]:r[8])]).className=+r[6]?'ok':'bad'}
}
function step(k,diff=false){let gs=Object.values(groups()),n=gs[0].length;for(let j=1;j<=n;j++){let i=(+el('idx').value-1+k*j+n)%n;if(!diff||new Set(gs.map(g=>g[i][6])).size>1){show(i);return}}}
function draw(){
 el('runs').replaceChildren();el('launch').replaceChildren();let ls=select('phases'),rs=select('cost'),end=Math.ceil(Math.max(...rs.map(r=>+r.duration))/60)*60,X=t=>70+900*t/end;
 let s=svg(228,'Время работы серверов');
 for(let w of select('windows'))s+='<rect x="'+X(w.begin)+'" y="5" width="'+(X(w.end)-X(w.begin))+'" height="190" fill="#f8e9ce"/>';
 rs.forEach((r,j)=>{let a=select('recovery').filter(x=>x.mode===r.mode).map(x=>+x.recovery).sort((a,b)=>a-b),n=a.length;
 row('runs',[r.mode,r.hit+'/'+r.n,r.hard_hit+'/'+r.hard,r.reject,r.switches,fmt(r.setup),fmt((a[Math.floor((n-1)/2)]+a[Math.floor(n/2)])/2)]);
 let y=j*48+10;s+='<text x="5" y="'+(y+20)+'">'+r.mode+'</text>';
 let items=ls.filter(x=>x.mode===r.mode);items.forEach((v,k)=>{
 let i=ls.indexOf(v),until=k+1<items.length?items[k+1].at:r.duration,title=r.mode+' · '+v.model+' · '+fmt(v.at)+' · подготовка '+fmt(v.total);
 el('launch').add(new Option(title,i));
 s+='<g onclick="launch('+i+')" style="cursor:pointer"><title>'+title+'</title><rect x="'+X(v.at)+'" y="'+y+'" width="'+(X(until)-X(v.at))+'" height="29" fill="'+(v.model==='8B'?'#3973a4':'#087864')+'"/><rect x="'+X(v.at)+'" y="'+y+'" width="'+(X(v.ready)-X(v.at))+'" height="29" fill="#d98d37"/></g>'})});
 for(let t=0;t<=end;t+=180)s+='<text x="'+(X(t)-8)+'" y="215">'+t/60+' м</text>';
 el('timeline').innerHTML=s+'</svg>';slow();show(0)
}
function slow(){let a=select('phases');launch(a.reduce((i,r,k)=>+r.total>+a[i].total?k:i,0))}
el('series').onchange=draw;el('launch').onchange=load;el('slow').onclick=slow;el('idx').onchange=()=>show(+el('idx').value-1);
el('next').onclick=()=>step(1);el('prev').onclick=()=>step(-1);el('diff').onclick=()=>step(1,true);el('keep').onclick=()=>show(+select('retained')[0].seq);draw()
</script></html>"""
if __name__=="__main__":
    content=data()
    content["retained"]=table(OUT/"retained.csv")
    (OUT/"compare.html").write_text(page.replace("PAYLOAD",json.dumps(content,ensure_ascii=False).replace("<","\\u003c")),"utf8")
