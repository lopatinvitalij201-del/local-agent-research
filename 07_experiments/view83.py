"""Self-contained queue timeline. Uses audited results and measured request windows."""
from analyze83 import OUT,exp
import json,csv
def table(p):
    with p.open(encoding="utf-8-sig") as f:return list(csv.DictReader(f))
data={}
for folder in [OUT,OUT/"waves",OUT/"capacity"]:
    manifest=json.loads((folder/"manifest.json").read_text("utf8"))
    runs=table(folder/"summary.csv")
    events=table(folder/"events.csv")
    servers=table(folder/"servers.csv")
    for r in runs:
        p,m=r["profile"],r["mode"]
        raw=json.loads((exp.ROOT/"08_results"/manifest["folder"]/f"{p}_{m}.json").read_text("utf8"))
        def subset(xs):return [x for x in xs if x["profile"]==p and x["mode"]==m]
        e=sorted(subset(events),key=lambda x:int(x["seq"]))
        for x in e:x["question"]=exp.TASK[x["task"]]["prompt"]
        data.setdefault(p,{})[m]=dict(summary=r,events=e,servers=subset(servers),
            http=[interval for x in raw["rows"] for interval in x.get("http",[])])
data["waves"]={"Без прогноза":data.pop("off")["A6.3"],"С прогнозом":data.pop("on")["A6.3"]}
for rep in range(2):
    data[f"sweep{rep}"]={f"{rate} запр./с":data.pop(f"{rep}_{rate}")["A6.3"] for rate in [.75,1.5,3.,6.]}
page="""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Этап 8.3 · Параллельная работа</title>
<style>
body{background:#f0f3f1;color:#183845;max-width:1120px;margin:auto;padding:4vh 4%;font:16px/1.5 system-ui}
small{color:#546975;font-weight:600}h1{font-size:clamp(28px,4vw,45px);line-height:1.1;letter-spacing:-.04em}
h2{font-size:19px}article{background:white;padding:16px 24px;border-radius:16px;margin:18px 0}
select,button{border:1px solid #a4b4b9;background:white;color:inherit;padding:7px;font:inherit;border-radius:7px;cursor:pointer}
nav{display:flex;align-items:center;gap:10px;flex-wrap:wrap}section{overflow:auto}table{width:100%;min-width:690px;border-collapse:collapse;text-align:left}
td,th{padding:8px 10px;border-bottom:1px solid #e4eae9}th{font-size:14px}td:last-child{max-width:260px;overflow-wrap:anywhere}
.bar{position:relative;height:56px;background:#f5f6f7;margin:8px 0 15px;border-radius:4px}
.bar i,.bar span{position:absolute;height:22px;top:5px}.bar span{background:#334558;top:0;width:2px;height:54px;z-index:3;pointer-events:none}
.bar button{position:absolute;top:33px;height:17px;background:#0c7e57;min-width:4px;padding:0;border:0;border-radius:2px;transform:translateX(-50%)}
.ok{color:#067655}.bad{color:#b04326}.label{display:flex;justify-content:space-between;gap:8px}#q{font-size:18px}
</style>
<small>ЭТАП 8.3　 /　 ФИЗИЧЕСКИЕ ИЗМЕРЕНИЯ</small>
<h1>Что успевает CPU, пока занята модель</h1>
<nav><select id="profile" aria-label="Сценарий"><option value="probe">Холодный старт · 12</option>
<option value="uniform" selected>2 запр./с и срочные · 88</option><option value="paced">0,9 запр./с и срочные · 88</option><option value="waves">Две волны · 70</option><option value="sweep0">Перегрузка · 1</option><option value="sweep1">Перегрузка · 2</option></select>
<label>Запрос <select id="n"></select></label><button id="prev">←</button><button id="next">→</button><button id="diff">Следующее расхождение</button></nav>
<article><section><table><thead><tr><th>Режим</th><th>Верно в срок</th><th>Срок 1 с</th><th>На CPU</th><th>Пока идёт запуск</th><th>Во время HTTP</th></tr></thead><tbody id="scores"></tbody></table></section>
<h2>Общая шкала времени</h2><small><span style="color:#b87218">■ Подготовка сервера</span>　<span style="color:#455ea2">■ Запросы к модели</span>　<span class="ok">▮ Ответ CPU</span>　│ Поступление выбранного запроса</small>
<div id="timeline"></div><small id="scale"></small>
<p>Метки CPU увеличены для видимости. Нажмите на метку, чтобы увидеть ответ. У исходной A6.2 нет раздельной разметки HTTP. Для неё показаны интервалы обслуживания задач языковой моделью.</p></article>
<article><p id="q"></p><p id="desc"></p><section><table><thead><tr><th>Режим</th><th>Путь</th><th>Ожидание</th><th>До ответа</th><th>Пересечение</th><th>Результат</th></tr></thead>
<tbody id="answers"></tbody></table></section>
<p>CPU в названии режима — контроль A6.2 с независимым L0. Путь field означает однозначное чтение поля из виртуального файла. Время начинается с поступления запроса. При пропуске срока показано время регистрации отказа.</p></article>
<script>
const data=PAYLOAD,el=id=>document.getElementById(id);
function add(p,tag,t=''){let n=document.createElement(tag);n.textContent=t;p.appendChild(n);return n}
const group=()=>data[el('profile').value],fmt=n=>(+n).toFixed(2),ms=n=>(1000*n).toFixed(1)+' мс';
function reset(){let sel=el('n');sel.replaceChildren();for(let r of Object.values(group())[0].events)sel.add(new Option(+r.seq+1,+r.seq+1));sel.value='1';draw()}
function draw(){
 const i=+el('n').value-1,all=group(),max=Math.max(...Object.values(all).map(v=>+v.summary.duration));
 for(let id of ['scores','timeline','answers'])el(id).replaceChildren();
 for(let [m,v] of Object.entries(all)){
 const a=v.summary,r=v.events[i],tr=add(el('scores'),'tr');
 for(const z of [m,a.hit+'/'+a.n,(+a.short?a.short_hit+'/'+a.short:'—'),a.cpu,a.startup,m==='A6.2'?'—':a.inference])add(tr,'td',z);
 const lab=add(el('timeline'),'div');lab.className='label';add(lab,'b',m);add(lab,'small',fmt(a.duration)+' с');
 const bar=add(el('timeline'),'div');bar.className='bar';
 function seg(l,h,c,txt){let x=add(bar,'i');x.style.left=(100*l/max)+'%';x.style.width=(100*(h-l)/max)+'%';x.style.background=c;x.title=txt}
 for(let x of v.servers)seg(x.request,x.ready,'#e6ab58','Старт '+x.model);
 for(let [l,h] of v.http)seg(l,h,'#536ab1','Запрос к серверу');
 for(let x of v.events){
 if(m==='A6.2'&&+x.target.slice(0,-1)>0&&x.reason!=='EXPIRED')seg(x.start,x.end,'#8698c9','Обслуживание');
 if(+x.cpu){let b=add(bar,'button');b.style.left=(100*x.end/max)+'%';b.title='№'+(+x.seq+1)+' · '+ms(x.latency);b.setAttribute('aria-label',b.title);b.onclick=()=>{el('n').value=+x.seq+1;draw()}}
 }
 add(bar,'span').style.left=(100*r.arrival/max)+'%';
 el('q').textContent=r.question;el('desc').textContent=el('profile').value.startsWith('sweep')?'Лимит 20 с · положение метки зависит от частоты':'Поступил через '+fmt(r.arrival)+' с · лимит '+r.ttl+' с · '+(+r.urgent?'срочный':'обычный');
 const row=add(el('answers'),'tr');
 for(const z of [m,r.reason==='EXPIRED'?'—':r.target,ms(r.wait),ms(r.latency),+r.process_start?'Запуск процесса':+r.startup?'Подготовка':+r.inference?'HTTP':'—'])add(row,'td',z);
 add(row,'td',(+r.hit?'✓ ':r.reason==='EXPIRED'?'Истёк срок':+r.ok?'Опоздание · ':'Ошибка · ')+(r.output==='{}'?r.text:r.output)).className=+r.hit?'ok':'bad'
 }
 el('scale').textContent='От 0 до '+fmt(max)+' с. Запуск включает проверку весов и ожидание готовности сервера.'
}
function step(k){let n=el('n').options.length;el('n').value=(+el('n').value-1+n+k)%n+1;draw()}
el('diff').onclick=()=>{let n=el('n').options.length;for(let k=1;k<n;k++){let i=(+el('n').value-1+k)%n;if(new Set(Object.values(group()).map(x=>x.events[i].hit)).size>1){step(k);return}}};
el('profile').onchange=reset;el('n').onchange=draw;el('prev').onclick=()=>step(-1);el('next').onclick=()=>step(1);reset()
</script></html>"""
(OUT/"compare.html").write_text(page.replace("PAYLOAD",json.dumps(data,ensure_ascii=False).replace("<","\\u003c")),"utf8")
