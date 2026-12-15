"""UI-objeto do ARA 622: esteira de fábrica com pacotes e carimbos."""
HTML = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>ARA 622 — Fila de Tarefas</title>
<style>
*{box-sizing:border-box}body{margin:0;font-family:Verdana,Geneva,sans-serif;background:#2b2f33;color:#f0e6d2}
header{padding:22px 30px 6px;display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:10px}
h1{margin:0;font-size:30px;letter-spacing:2px;text-transform:uppercase;color:#f5c542}
.sub{color:#b9c0c7;font-size:14px}.relogio{font-family:monospace;background:#191c1f;border:2px solid #f5c542;color:#f5c542;padding:6px 14px;border-radius:4px}
.faixa{height:14px;background:repeating-linear-gradient(45deg,#f5c542 0 18px,#191c1f 18px 36px);margin:14px 0}
.esteira{margin:10px 30px;background:#3a3f45;border:3px solid #191c1f;border-radius:10px;padding:26px 18px 12px;overflow:hidden}
.cinta{position:relative;height:190px;background:repeating-linear-gradient(90deg,#22262a 0 46px,#2e3339 46px 92px);border-top:6px solid #191c1f;border-bottom:6px solid #191c1f;border-radius:6px}
.cinta.rodando{animation:cinta 1.2s linear infinite}
@keyframes cinta{to{background-position-x:92px}}
.pacote{position:absolute;bottom:34px;width:118px;background:linear-gradient(180deg,#d9a960,#c08b3e);border:2px solid #7a5520;border-radius:4px;padding:8px 8px 6px;color:#3a2a10;box-shadow:0 6px 0 rgba(0,0,0,.35);transition:left 1.1s ease}
.pacote:before{content:"";position:absolute;left:50%;top:0;bottom:0;width:14px;margin-left:-7px;background:rgba(255,244,214,.55)}
.pacote b{display:block;font-size:12px;position:relative}.pacote small{font-family:monospace;font-size:11px;position:relative}
.carimbo{display:inline-block;margin-top:6px;padding:1px 6px;border:2px solid;border-radius:3px;font-family:monospace;font-size:10px;font-weight:bold;transform:rotate(-6deg);position:relative;background:rgba(255,255,255,.35)}
.ok{color:#1e6b3c}.morta{color:#a0261a}.espera{color:#8a5a00}
.roletes{display:flex;justify-content:space-between;padding:10px 6px 2px}
.rolete{width:34px;height:34px;border-radius:50%;background:radial-gradient(circle at 35% 35%,#cfd6dd,#5c666f 70%);border:3px solid #191c1f;position:relative}
.rolete:after{content:"";position:absolute;left:50%;top:2px;bottom:2px;width:4px;margin-left:-2px;background:#191c1f}
.rodando .rolete{animation:gira .8s linear infinite}@keyframes gira{to{transform:rotate(360deg)}}
.painel{display:flex;gap:24px;flex-wrap:wrap;margin:18px 30px 34px}
.prancheta{background:#f4ead8;color:#3a2c1c;border-radius:6px;padding:16px 20px;min-width:300px;flex:1;box-shadow:0 8px 0 rgba(0,0,0,.3)}
.prancheta h2{margin:0 0 10px;font-size:16px;text-transform:uppercase;letter-spacing:1px;border-bottom:2px dashed #a98d5f;padding-bottom:6px}
.prancheta li{font-family:monospace;font-size:13px;margin:4px 0}
button{background:#f5c542;border:3px solid #191c1f;border-radius:6px;padding:10px 18px;font-weight:bold;cursor:pointer;font-size:15px}
button:active{transform:translateY(2px)}label{font-size:13px;display:block;margin:8px 0 3px}
input,select{width:100%;padding:7px;border:2px solid #a98d5f;border-radius:4px;background:#fffdf4}
#saida{white-space:pre-wrap;font-family:monospace;font-size:12px;background:#191c1f;color:#b7e4a8;border-radius:6px;padding:12px;min-height:70px}
</style></head><body>
<header><div><h1>🏭 Fila de Tarefas</h1><div class="sub">ARA 622 · esteira local com retry, backoff e dead-letter — nada sai da máquina</div></div>
<div class="relogio" id="relogio">relógio simulado t=0s</div></header>
<div class="faixa"></div>
<section class="esteira"><div class="cinta" id="cinta"></div><div class="roletes" id="roletes"></div></section>
<div class="painel">
 <div class="prancheta"><h2>Prancheta da esteira (demo)</h2><ul id="lista"></ul>
 <button id="rodar">▶ Rodar a esteira</button></div>
 <div class="prancheta"><h2>Despachar um pacote (simulação local)</h2>
  <label>Nome <input id="nome" value="meu-pacote"></label>
  <label>Handler <select id="handler"><option>eco</option><option>soma</option><option>hash</option><option selected>falhar_ate</option><option>sempre_falha</option></select></label>
  <label>Prioridade (0–9) <input id="prio" type="number" min="0" max="9" value="7"></label>
  <label>Falhas antes de acertar (falhar_ate) <input id="vezes" type="number" min="0" max="5" value="2"></label>
  <p><button id="despachar">Carimbar e despachar</button></p><div id="saida">A simulação roda só aqui, offline.</div></div>
</div>
<script>
const cinta=document.getElementById('cinta'),lista=document.getElementById('lista');
document.getElementById('roletes').innerHTML='<div class="rolete"></div>'.repeat(14);
let dados=null;
function desenha(tarefas,animar){
 cinta.innerHTML='';lista.innerHTML='';
 tarefas.forEach((t,i)=>{
  const p=document.createElement('div');p.className='pacote';
  const cls=t.estado==='concluida'?'ok':t.estado==='morta'?'morta':'espera';
  p.innerHTML=`<b>${t.nome}</b><small>${t.id} · prio ${t.prioridade} · ${t.tentativas} tentativa(s)</small><br><span class="carimbo ${cls}">${t.estado.toUpperCase()}</span>`;
  p.style.left=(animar?2:2+i*15.5)+'%';cinta.appendChild(p);
  if(animar)setTimeout(()=>p.style.left=(2+i*15.5)+'%',80+i*160);
  const li=document.createElement('li');
  li.textContent=`${t.id} ${t.nome} — ${t.estado}, ${t.tentativas} tentativa(s)`+(t.concluida_em!=null?`, t=${t.concluida_em}s`:'');
  lista.appendChild(li);
 });
}
async function carrega(){const r=await fetch('/api/demo');dados=await r.json();
 document.getElementById('relogio').textContent='relógio simulado t='+dados.estatisticas.relogio_s+'s · '+dados.estatisticas.concluidas+' concluídas · '+dados.estatisticas.mortas+' morta(s)';
 desenha(dados.tarefas,false);}
document.getElementById('rodar').onclick=async()=>{cinta.classList.add('rodando');document.querySelector('.esteira').classList.add('rodando');
 await carrega();desenha(dados.tarefas,true);setTimeout(()=>{cinta.classList.remove('rodando');document.querySelector('.esteira').classList.remove('rodando')},2600);};
document.getElementById('despachar').onclick=async()=>{
 const corpo={nome:document.getElementById('nome').value,handler:document.getElementById('handler').value,
  prioridade:+document.getElementById('prio').value,payload:{texto:'pacote da UI',a:20,b:22,vezes:+document.getElementById('vezes').value}};
 const r=await fetch('/api/simular',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(corpo)});
 const j=await r.json();document.getElementById('saida').textContent=JSON.stringify(j,null,1);};
carrega();
</script></body></html>
"""
