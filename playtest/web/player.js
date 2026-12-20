"use strict";
const P=window.PLAYER;
let steps=[],epoch=0,current=0,fetchID=0;
const cmd=(r,n)=>'python3 -m playtest replay --run '+r.run+' --decision '+n+(P.external||'')+(P.frozen?' --project @frozen':'');
function loc(e,d=1,ev=0){
 const h='#e='+e+'&d='+d+(ev?'&ev='+ev:'');
 if(location.hash!==h)location.hash=h;else loadState();
}
function compactEvent(ev,index){
 const number=index+1;
 const eventId=P.episodes[epoch-1].run+'/D'+current+'/E'+number;
 const raw=JSON.stringify({id:eventId,parent:eventId.slice(0,eventId.lastIndexOf('/')),event:ev},null,2);
 return '<div class="event" id="event-'+number+'"><a href="#e='+epoch+'&d='+current+'&ev='+number+'">E'+number+'</a><div class="type">'+esc(ev.type||'event')+'</div><details><summary>'+esc(ev.text||'查看事件参数')+'</summary><pre>'+esc(raw)+'</pre></details></div>';
}
function options(s){
 let rows='';
 for(const [id,title,q,p,ex,why,plan,fee,path]of s.options){
  const focus=id===s.d.chosen;
  const explanation=why?Object.entries(why).map(([k,v])=>esc(({base:'基础分',preference:'偏好',focus:'关注',risk:'风险',memory:'经验',novel:'探索',repeat:'重复',future:'后手'})[k]||k)+' '+esc(v)).join('　'):'';
  const alt=plan?.next?' · 后手 '+esc(window.domainItem?.(plan.next)||plan.next):'';
  const fees=s.cost_audit?.amounts?.[id];
  rows+='<tr class="'+(focus?'selected':'')+'"><td><details><summary>'+(focus?'✓ ':'')+esc(title)+' · '+esc(id)+'</summary><div class="small" style="white-space:normal;min-width:210px">'+explanation+alt;
  if(path)rows+='<br>路径格序号 '+path.map(z=>esc(z)).join(' → ');
  if(Number.isFinite(fee))rows+='<br>入场代价 '+fee+(Number.isFinite(fees)?' · 事后核验扣费 '+fees:'');
  rows+='</div></details></td><td>'+num(q,2)+'</td><td>'+pct(p,1)+'</td><td>'+value(ex?.hit)+'</td><td>'+value(ex?.loss)+'</td></tr>';
 }
 return '<div class="scroll"><table class="small-table"><thead><tr><th>动作与估算依据</th><th>Q</th><th>抽样权重</th><th>预计推进</th><th>预计净损失</th></tr></thead><tbody>'+rows+'</tbody></table></div>';
}
function genericBoard(v){
 let out='<div class="callout"><h4>'+esc(v.title||v.scene)+'</h4>';
 if(v.options)out+='<ul>'+v.options.map(row=>'<li>'+esc(row[0])+(row[2]?' · 不可用':'')+'</li>').join('')+'</ul>';

 return out+'</div>';
}
function showDecision(index,evIndex=0){
 const s=steps[index-1],r=P.episodes[epoch-1];
 if(!s){$('step-view').innerHTML=empty('这局没有成功执行的输入，见异常记录。');return}
 current=index;
 document.querySelectorAll('.timeline a').forEach(b=>b.classList.toggle('active',Number(b.dataset.n)===index));
 const visible=$('step-'+index);
 if(visible){const area=$('step-list');area.scrollTop+=visible.getBoundingClientRect().top-area.getBoundingClientRect().top-50}
 const {n,v,a,d,y,f}=s;
 const expected=d.expected||{};
 const title=esc(v.title||v.scene);
 const info=[...new Set([v.area,v.scene,'第 '+v.stage+' 段','第 '+v.turn+' 回合或窗口',v.substep>1?'第 '+v.substep+' 手':''].filter(Boolean))].map(x=>esc(x)).join('　');
 let board=window.domainBoard?.(v,a)||genericBoard(v);
 let html='<section class="panel stack"><div class="row"><div><div class="eyebrow">第 '+epoch+' 局　/　决策 D'+n+'　·　'+title+'</div><h2>'+esc(a.title)+'</h2></div>';
 html+='<div class="inline"><button id="previous" '+(index===1?'disabled':'')+'>← 上一步</button><button id="following" '+(index===steps.length?'disabled':'')+'>下一步 →</button></div></div>';
 html+='<div class="small">'+info+'</div><div class="step-intro"><div class="stack"><h3>当时可见</h3>'+board+'<details><summary>展开完整观察</summary><pre>'+esc(JSON.stringify(v,null,2))+'</pre></details></div><div class="stack">';
 html+='<h3>为什么这样选</h3><p>'+esc(d.reason.replace('预期推进 ','基础评分 ').replace('风险扣 ','风险扣分 '))+'</p><div class="small">已知 '+s.total+' 项 · 比较 '+s.options.length+' 项 · '+(d.looked?'模型考虑了可见风险':'模型未采纳风险提示')+'</div>';
 if(d.plan?.next)html+='<div class="callout ok">预期后手 '+esc(window.domainItem?.(d.plan.next)||d.plan.next)+'，试了 '+d.plan.tested+' 条候选关系。'+(f.setup===null?'没有同场后续动作。':f.setup?'下一次实际采用了这一种操作。':'下一次使用了其他操作。')+'</div>';
 if(d.intended!==d.chosen)html+='<div class="callout warm">拟选 '+esc(d.intended)+'，执行偏差后输入了 '+esc(d.chosen)+'。</div>';
 html+='<h3>预期 → 结算</h3><div class="change"><div><small>推进量</small><strong>'+value(expected.hit)+' → '+value(y.impact)+'</strong></div><div><small>净损失 · 负值为恢复</small><strong>'+value(expected.loss)+' → '+value(y.loss)+'</strong></div></div>';
 const keys=Object.keys(y.before||{}).filter(k=>y.before[k]!==y.after[k]||k==='hp');
 if(keys.length)html+='<div>'+keys.map(k=>tag(({hp:'体力',cap:'上限',score:'得分',...window.domainResources})[k]||k)+' '+esc(y.before[k])+' → '+esc(y.after[k])).join('　')+'</div>';
 html+='<p class="small">目标进度 '+pct(y.progress)+'　·　有效选择 '+num(f.choices,2)+'　·　次佳代价 '+num(f.margin,2)+'</p>';
 if(y.fee)html+='<div class="callout warm">'+(y.fee_sources||[]).map(esc).join(' · ')+(f.self_cost==null?'。替代费用未复核。':f.self_cost?'。至少一种同类候选免付。':'。当前已核对的同类选项均有代价。')+'</div>';
 if(f.hazard===0)html+='<p class="small">本次实损未完全匹配行动前的同源提示。需要复核界面的预警来源。</p>';
 html+='</div></div></section><section class="panel stack"><div class="row"><h3>比较过的动作</h3><small>点动作查看各项估算</small></div>'+options(s)+'<div class="small">Q 用于模拟选择。抽样权重是执行误差前、已注意候选中的条件概率。未进入注意范围的候选保存在原始轨迹。</div>';
 if(s.cost_audit)html+='<details><summary>事后核对所有同类候选的代价</summary><pre>'+esc(JSON.stringify(s.cost_audit,null,2))+'</pre></details>';
 html+='<details><summary>经验变化与时间</summary><p>当前经验 '+esc(s.update.key)+' 从 '+num(s.update.before,3)+' 变为 '+num(s.update.after,3)+'。'+(s.update.fresh?.length?'首次记录 '+s.update.fresh.map(esc).join('、')+'。':'没有首次记录。')+'</p><p class="small">模拟延迟 '+d.lag_ms+' ms · 游戏物理帧 '+(y.game_ticks||0)+' · 机器耗时 '+num(s.ms,2)+' ms</p></details></section>';
 html+='<section class="panel stack"><div class="row"><h3>事件链 · '+s.events.length+' 条</h3><small>D'+n+' 是本次输入的父编号</small></div><p class="small">按实际发生顺序显示。同属一次输入的事件，彼此未必有直接因果关系。点击 E 编号可定位事件。</p><div>'+s.events.map(compactEvent).join('')+'</div><details><summary>结算字段与来源</summary><pre>'+esc(JSON.stringify({origin:s.origin,state:s.state,outcome:y},null,2))+'</pre></details><small class="mono">'+esc(s.origin)+'</small>'+clip(cmd(r,n))+'<div class="row"><a href="../../runs/'+encodeURIComponent(P.profile.id)+'/'+String(r.epoch).padStart(4,'0')+'.json.gz">查看原始轨迹 .json.gz</a><span class="small">未处理的候选与全部事件</span></div></section>';
 $('step-view').innerHTML=html;
 $('previous').onclick=()=>loc(epoch,index-1);$('following').onclick=()=>loc(epoch,index+1);
 if(evIndex&&$('event-'+evIndex)){
  const x=$('event-'+evIndex);x.classList.add('active');x.querySelector('details').open=true;x.scrollIntoView({block:'center'});
 }
}
function viewRun(r){
 $('episode-title').textContent='第 '+r.epoch+' 局';
 $('episode-box').value=String(r.epoch);
 $('run-tag').innerHTML=status(r.status);
 document.querySelectorAll('.episodes a').forEach(k=>k.classList.toggle('active',Number(k.dataset.e)===r.epoch));
 $('episode-note').innerHTML='<div class="stats-mini">'+[['目标长度',r.limit],['完成进度',pct(r.progress)],['决策次数',r.decisions],['主动动作',r.plays],['首次语义',r.fresh],['使用经验',r.memory_uses]].map(([k,v])=>'<div><small>'+k+'</small><strong>'+esc(v??'N/A')+'</strong></div>').join('')+'</div><p>最常用操作 '+esc(window.domainMethod?.(r.top_method)||r.top_method||'N/A')+'　·　到达 '+(r.max_stage??'N/A')+' 段　·　记忆版本 '+r.memory_in+' → '+r.memory_out+'</p><div class="small">游戏种子 '+r.game_seed+'　·　终点 '+esc(r.ending||'N/A')+(r.cause?'　·　失败标记 '+esc(r.cause):'')+'</div>'+(r.error?'<div class="callout warm">'+esc(r.error)+'</div>':'')+
 '<details><summary>开局与结算进度、失败假设和日志编号</summary><pre>'+esc(JSON.stringify({id:r.run,before:r.unlock_in,after:r.unlock_out,notes:r.memory_notes,signature:r.signature},null,2))+'</pre></details>';
}
function filterSteps(){
 const key=$('step-filter').value.toLowerCase().trim();
 let prior='',markup='';
 for(const s of steps){
  const v=s.v;
  const title=v.title||v.scene;
  if(key&&!('d'+s.n+' '+v.scene+' '+title+' '+s.a.title+' '+s.a.method+' '+s.events.map(e=>(e.type||'')+' '+(e.text||'')).join(' ')).toLowerCase().includes(key))continue;
  const loc=v.stage+' / '+title;
  if(prior!==loc)markup+='<h4>'+esc(loc)+'</h4>';
  prior=loc;
  markup+='<a href="#e='+epoch+'&d='+s.n+'" id="step-'+s.n+'" data-n="'+s.n+'" class="'+(s.n===current?'active':'')+'"><span class="sn">D'+s.n+'</span><span><strong>'+esc(s.a.title)+'</strong><small>'+esc(phase[v.phase]||v.phase)+' · '+v.turn+'　'+(s.y.impact?'推进 '+s.y.impact:'')+(s.y.loss?'　净损 '+s.y.loss:'')+'</small></span></a>';
 }
 $('step-list').innerHTML=markup||empty('没有匹配的动作');
}
async function loadState(){
 if(!P.episodes.length)return;
 const key=++fetchID,params=hashState();
 let no=Number(params.get('e')||1);
 if(!P.episodes.some(r=>r.epoch===no))no=P.episodes[0].epoch;
 const r=P.episodes.find(row=>row.epoch===no);
 let change=no!==epoch;
 if(change){
  const block=window.TRACES[P.episodes.indexOf(r)];
  const bytes=Uint8Array.from(atob(block),v=>v.charCodeAt(0));
  try{
   const decoded=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
   if(key!==fetchID)return;
   steps=JSON.parse(decoded);
  }catch(e){
   $('step-view').innerHTML='<p>此浏览器无法解开本地轨迹。可用较新的浏览器打开，或在实验室目录执行</p>'+clip('python3 -m playtest evidence --run '+r.run+(P.external||''));
   return;
  }
  epoch=no;$('step-filter').value='';viewRun(r);filterSteps();
 }
 const match=params.get('scene');
 let index=match?(steps.find(s=>s.v.scene===match)?.n||1):Number(params.get('d')||1);
 if(!steps[index-1])index=1;
 showDecision(index,Number(params.get('ev')||0));
 if(location.hash&&!params.has('ev')&&!matchMedia('print').matches){
  const t=$('evidence');
  if(t.getBoundingClientRect().top>innerHeight*.6||t.getBoundingClientRect().top< -60)t.scrollIntoView({block:'start',behavior:'instant'});
 }
}
$('episode-box').onchange=ev=>loc(Number(ev.target.value));
$('step-filter').oninput=filterSteps;
window.addEventListener('hashchange',loadState);
document.addEventListener('keydown',ev=>{
 if(ev.target.closest('input,select,textarea,button')||ev.altKey||ev.metaKey||ev.ctrlKey)return;
 if(ev.key==='j'&&current<steps.length)loc(epoch,current+1);
 if(ev.key==='k'&&current>1)loc(epoch,current-1);
});
$('player-legend').innerHTML=legend();chart($('player-chart'),P.episodes,series,r=>loc(r.epoch));
loadState();
