"""Build a self-contained comparison of traces and launch I/O."""
import json
from analyze89 import OUT,table

def build():
    data={key:table(OUT/(key+".csv")) for key in ("storage","samples","cost","totals","residency","probes","health")}
    for key in ("health","samples"):
        if key=="health":
            data[key]=[[float(x["ts"]),int(x["temp"]),int(x["second"])] for x in data[key]]
        else:
            data[key]=[[x["folder"],float(x["t"]),round(float(x["disk"]),1),round(float(x["read"]),1),x["phase"]] for x in data[key]]
    page="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>A6.9 · Проверка чтения NVMe</title>
<style>
body{margin:auto;padding:3vw;max-width:1040px;background:#f3f6f8;color:#132d3b;font:16px/1.5 system-ui}
section{background:white;border-radius:16px;padding:1.3rem;margin:1rem 0;overflow:auto}
h1,h2{letter-spacing:-.03em;line-height:1.15}small{color:#42596b}select,button{font:inherit;padding:.4em;color:#124769;background:#e4f0f8;border:none;border-radius:6px;max-width:100%}
table{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums}th,td{padding:.55rem;border-bottom:1px solid #dde6eb}th:first-child,td:first-child{text-align:left}tr:last-child{background:#e8f6f1}
svg{width:100%;min-width:560px;display:block}text{font:13px system-ui;fill:#42596b}.key{color:#076baf}.second{color:#ae5024}
</style>
<small>ЭТАП 8.9 · 31 ДЕКАБРЯ 2026</small><h1>Время загрузки и качество ответов</h1>
<p>8 прогонов по 30 минут · одна и та же трасса · 10 960 поступлений</p>
<section><label>Серия <select id="series"><option value="all">Обе серии</option><option value="first">Прямой порядок</option><option value="second">Обратный порядок</option></select></label>
<div id="results"></div><small>Доля верных ответов в срок рассчитана по всем поступлениям. Подготовка включает первый запуск. P95 относится к ожиданию начатых сложных заданий.</small></section>
<section><h2>Диагностика 64 запусков</h2>
<label>Выбрать запуск <select id="pick"></select></label>
<p id="stats"></p><b class="key">Физическое чтение</b> · <b class="second">Чтение процесса</b> · МиБ/с
<div id="io"></div><b class="key">Датчик SSD 1</b> · <b class="second">Датчик SSD 2</b> · °C
<div id="temp"></div><small>Время в секундах от начала подготовки файла. На графике чтения точки в фазах проверки и загрузки разделены. У первых двух запусков нет показаний SMART.</small></section>
<section><h2>Пробы A6.9 перед переходом на 35B</h2><div id="probes"></div><small>Проба охватывает 16 МиБ и включает открытие файла. Решение об отсрочке не доказывает, что вся загрузка была бы медленной.</small></section>
<script>
const d=DATA;
const el=id=>document.getElementById(id),fmt=(v,n=2)=>(+v).toFixed(n).replace('.',',');
function table(head,rows){return '<table><tr>'+head.map(x=>'<th>'+x+'</th>').join('')+'</tr>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</table>'}
function compare(){let k=el('series').value;
let rows=k==='all'?d.totals.map(x=>({...x,...d.residency.find(r=>r.mode===x.mode)})):d.cost.filter(x=>x.profile===k).sort((a,b)=>a.mode.localeCompare(b.mode));
el('results').innerHTML=table(['Режим','Верно в срок','Доля','Сложные','Срочные','P95, с','Смены','Подготовка, с'],rows.map(x=>[x.mode,+x.hit,fmt(100*x.hit/x.n)+'%',x.hard_hit,x.urgent_hit,fmt(x.wait95),+x.switches,fmt(x.setup)]))}
function chart(id,rows,end,y0,y1){
 if(!rows.length){el(id).textContent='Нет отсчётов';return}
 let X=t=>58+795*t/end,Y=y=>188-165*(y-y0)/(y1-y0);
 let s='<svg viewBox="0 0 900 226">';
 for(let i=0;i<=4;i++){let v=y0+i*(y1-y0)/4;s+='<path d="M58 '+Y(v)+'H853" stroke="#d9e3e9"/><text x="3" y="'+(Y(v)+4)+'">'+Math.round(v)+'</text><text x="'+X(end*i/4)+'" y="212">'+fmt(end*i/4,1)+'</text>'}
 for(let j=1;j<=2;j++){
 let c=j===1?'#0876b5':'#c36b33',prev=null;
 for(let r of rows){let x=X(r[0]),y=Y(r[j]);if(prev&&prev[3]===r[3])s+='<line x1="'+X(prev[0])+'" y1="'+Y(prev[j])+'" x2="'+x+'" y2="'+y+'" stroke="'+c+'" stroke-width="2"/>';
 s+='<circle cx="'+x+'" cy="'+y+'" r="2.5" fill="'+c+'"><title>'+fmt(r[0])+' с · '+fmt(r[j],1)+'</title></circle>';prev=r}}
 el(id).innerHTML=s+'</svg>'}
function show(){
 let x=d.storage[+el('pick').value],end=x.end-x.start;
 let pairs=d.samples.filter(r=>r[0]===x.folder).map(r=>r.slice(1));
 el('stats').textContent='Всего '+fmt(x.total)+' с · проверка '+fmt(x.hash_s,4)+' с · ожидание сервера '+fmt(x.health_s)+' с · '+({pin:'файл заблокирован от записи',reuse:'повторное использование проверки',full:'полная проверка'})[x.verification];
 chart('io',pairs,end,0,Math.ceil(Math.max(1,...pairs.map(r=>Math.max(r[1],r[2])))/200)*200);
 chart('temp',d.health.filter(r=>r[0]>=x.start&&r[0]<=x.end).map(r=>[r[0]-x.start,r[1],r[2]]),end,40,56)}
d.storage.sort((a,b)=>b.total-a.total);
el('pick').innerHTML=d.storage.map((x,i)=>'<option value="'+i+'">'+x.mode+' · '+x.folder+' · '+fmt(x.total)+' с</option>').join('');
el('series').onchange=compare;el('pick').onchange=show;compare();show();
el('probes').innerHTML=table(['Серия','Время, с','МиБ/с','Решение'],d.probes.map(x=>[x.profile==='first'?1:2,fmt(x.at),fmt(x.mib_s),x.target==='8B'?'Остаться на 8B':'Перейти на 35B']));
</script></html>"""
    (OUT/"compare.html").write_text(page.replace("const d=DATA;", "const d="+json.dumps(data,separators=(",",":"))+";"),"utf8")

if __name__=="__main__":build()
