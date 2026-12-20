"use strict";
const {players,runs,groups,labels,issues}=window.INDEX;
const fields=['ability','taste','player','epoch','scene','issue'];
const test=id=>$(id).value.trim();
let active=[],page=0,scenePage=0,selected=[];
const pageSize=10;
const people=r=>players[r.p];
const cellKey=r=>people(r).ability+'|'+people(r).taste;
function average(rows,k){
 const a=grouped(rows,cellKey);
 return mean(Array.from(a.values(),xs=>mean(Array.from(grouped(xs,r=>r.p).values(),ps=>mean(ps.map(r=>r.valid?r[k]:null))))));
}
function populate(){
 for(const k of ['ability','taste'])$(k).innerHTML=option('','全部')+groups[k].map(code=>option(code,labels[k][code])).join('');
 $('epoch').innerHTML=option('','全部')+Array.from({length:window.INDEX.epochs},(_,i)=>option(i+1,'第 '+(i+1)+' 局')).join('');
 $('names').innerHTML=players.map(p=>option(p.id,labels.ability[p.ability]+' · '+labels.taste[p.taste])).join('');
 $('scene').innerHTML=option('','全部')+Object.entries(window.INDEX.scenes).map(([v,name])=>option(v,name+' · '+v)).join('');
 $('issue').innerHTML=option('','全部')+issues.map(q=>option(q.code,q.label)).join('')+option('fault','异常或截断');
 const s=new URLSearchParams(location.search);
 for(const k of fields){
  if(s.has(k))$(k).value=s.get(k);
  $(k).addEventListener(k==='player'?'input':'change',apply);
 }
 $('reset').onclick=()=>{fields.forEach(k=>$(k).value='');apply()};
 $('measure').onchange=renderHeat;
 for(const item of document.querySelectorAll('[data-issue]'))item.onclick=()=>{
  fields.forEach(k=>$(k).value='');$('issue').value=item.dataset.issue;apply();$('filters').scrollIntoView();
 };
}
function apply(){
 const a=test('ability'),t=test('taste'),p=test('player').toLowerCase(),e=Number(test('epoch')),s=test('scene'),q=test('issue');
 const issue=issues.find(i=>i.code===q);
 active=runs.filter(r=>{
  const person=people(r);
  return (!a||person.ability===a)&&(!t||person.taste===t)&&(!p||person.id.toLowerCase().includes(p))&&(!e||r.epoch===e)&&
     (!s||r.scenes.includes(s))&&(!q||(q==='fault'?!r.valid:issue?.runs[person.id]?.includes(r.epoch)));
 });
 const params=new URLSearchParams();
 fields.forEach(k=>{if(test(k))params.set(k,test(k))});
 try{history.replaceState(null,'',location.pathname+(params.size?'?'+params.toString():'')+location.hash)}catch{}
 const good=active.filter(r=>r.valid);
 const n=new Set(active.map(r=>r.p)).size;
 const wins=good.filter(r=>r.success===1).length;
 const finished=good.filter(r=>r.success!==null).length;
 $('match').innerHTML='<strong>'+count(n)+' 个身份 · '+count(active.length)+' 局</strong><span>正常胜负 '+count(wins)+' / '+count(finished)+' 胜</span><span>等权达成 '+pct(average(good,"success"))+'</span><span>有效选择 '+num(average(good,'choices'),2)+'</span><span>异常或截断 '+(active.length-good.length)+'</span>';
 const split=grouped(good,r=>r.epoch);
 const points=Array.from(split,([epoch,rows])=>({epoch,people:new Set(rows.map(r=>r.p)).size,
   progress:average(rows,'progress'),novelty:average(rows,'novelty'),familiar:average(rows,'familiar')})).sort((a,b)=>a.epoch-b.epoch);
 chart($('curve'),points,series,r=>{$('epoch').value=String(r.epoch);apply()});
 $('curve-legend').innerHTML=legend();
 $('trend-text').textContent=points.length>=2?'首末可见局的平均进度为 '+pct(points[0].progress)+' 和 '+pct(points.at(-1).progress)+'。群体和目标可能随局序改变。':'至少选择两个局序才有可比较的轨迹。';
 renderHeat();
 page=0;scenePage=0;
 selected=Array.from(grouped(active,r=>r.p),([idx,rs])=>({person:players[idx],rs}));
 roster();
 stages();
}
function renderHeat(){
 const k=test('measure'),lookup=grouped(active,cellKey);
 const vals=Array.from(lookup.values(),rs=>average(rs,k));
 const high=Math.max(0.01,...vals.filter(Number.isFinite));
 let html='<div></div>'+groups.taste.map(t=>'<div class="col">'+esc(labels.taste[t])+'</div>').join('');
 for(const a of groups.ability){
  html+='<div class="r">'+esc(labels.ability[a])+'</div>';
  for(const t of groups.taste){
   const xs=lookup.get(a+'|'+t)||[],v=average(xs,k),n=new Set(xs.filter(r=>r.valid&&r[k]!=null).map(r=>r.p)).size;
   const rel=(v||0)/(['success','familiar','progress','unexpected'].includes(k)?1:high);
   const fg=rel>.55?'#ffffff':'#103b37';
   const bg='rgb('+Math.round(235-220*rel)+','+Math.round(246-145*rel)+','+Math.round(239-147*rel)+')';
   const has=Number.isFinite(v);
   const text=has?(['success','familiar','progress','unexpected'].includes(k)?pct(v,0):num(v,2)):'—';
   const chosen=a===test('ability')&&t===test('taste');
   html+='<button class="'+(chosen?'selected ':'')+(has?'':'empty')+'" data-a="'+esc(a)+'" data-t="'+esc(t)+'" style="'+(has?'background:'+bg+';color:'+fg:'')+'" title="'+esc(labels.ability[a]+' '+labels.taste[t]+' · '+text+' · '+n+' 人，'+xs.length+' 局')+'">'+text+'<small>'+n+' 人</small></button>';
  }
 }
 $('heat').style.setProperty('--cols',groups.taste.length);
 $('heat').innerHTML=html;
 for(const btn of $('heat').querySelectorAll('button'))btn.onclick=()=>{
  const off=btn.dataset.a===test('ability')&&btn.dataset.t===test('taste');
  $('ability').value=off?'':btn.dataset.a;$('taste').value=off?'':btn.dataset.t;apply();
 };
}
function paging(id,total,idx,change,n=pageSize){
 const target=$(id);
 const max=Math.ceil(total/n);
 if(max<=1){target.textContent=total+' 项';return}
 target.innerHTML='<button id="'+id+'-prev" '+(idx<=0?'disabled':'')+'>上一页</button><span class="small">'+(idx+1)+' / '+max+'</span><button id="'+id+'-next" '+(idx+1>=max?'disabled':'')+'>下一页</button>';
 $(id+'-prev').onclick=()=>change(idx-1);$(id+'-next').onclick=()=>change(idx+1);
}
function roster(){
 const rows=[];
 for(const {person:p,rs} of selected.slice(page*pageSize,(page+1)*pageSize)){
  const good=rs.filter(r=>r.valid),focus=rs[0],s=test('scene');
  const key=test('issue');
  const best=issues.find(i=>i.code===key)?.evidence;
  let d=focus.first_action||1;
  if(best&&best.run.split('__')[1]===p.id&&best.epoch===focus.epoch)d=best.n;
  let link=queryLink(p.id,focus.epoch,d);
  if(s)link='players/'+encodeURIComponent(p.id)+'.html#e='+focus.epoch+'&scene='+encodeURIComponent(s);
  const loc='<a href="'+(s||test('epoch')||key?link:'players/'+encodeURIComponent(p.id)+'.html')+'">'+esc(p.id)+' ↗</a>';
  const total=good.filter(r=>r.success!=null).length;
  rows.push([loc,esc(labels.ability[p.ability]+' · '+labels.taste[p.taste]),rs.length,good.filter(r=>r.success===1).length+' / '+total,
   pct(mean(good.map(r=>r.progress))),num(mean(good.map(r=>r.choices)),2),pct(mean(good.map(r=>r.familiar))),
   '<a href="'+link+'">第 '+focus.epoch+' 局</a>']);
 }
 $('roster').innerHTML=rows.length?scrollTable(['身份 · 点开档案','模拟档','局数','胜 / 终局','平均进度','有效选择','已见组合','定位'],rows):empty('没有匹配的记录，可放宽筛选。');
 paging('roster-nav',selected.length,page,i=>{page=i;roster()});
}
function stages(){
 const s=test('scene');
 const seen=active.filter(r=>r.valid).flatMap(r=>r.visits.filter(st=>!s||st[0]===s).map(st=>({row:r,code:st[0],n:st[1],turns:st[2],success:st[3],stage:st[4]})));
 const groups=Array.from(grouped(seen,r=>r.code),([code,rows])=>({code,rows})).sort((a,b)=>b.rows.length-a.rows.length||a.code.localeCompare(b.code));
 const items=groups.slice(scenePage*6,(scenePage+1)*6).map(({code,rows})=>{
  const z=rows[0],n=new Set(rows.map(r=>r.row.p)).size;
  const total=rows.filter(r=>r.success!==null);
  const success=total.filter(r=>r.success).length;
  return ['<a href="'+queryLink(people(z.row).id,z.row.epoch,z.n)+'">'+esc(window.INDEX.scenes[code])+' · '+esc(code)+' ↗</a>',
   n,count(rows.length),success+' / '+total.length,bar(total.length?success/total.length:null),num(mean(rows.map(v=>v.turns)),1)];
 });
 $('scene-table').innerHTML=items.length?scrollTable(['场景 · 实例','人数','访问','胜 / 结算','条件达成率','平均回合或窗口'],items):empty('该筛选下没有可判定的操作场景。菜单可以在下方档案内查看。');
 paging('scene-nav',groups.length,scenePage,i=>{scenePage=i;stages()},6);
}
populate();apply();

if(window.domainBoard){
 for(const node of document.querySelectorAll('[data-trace]')){
  const raw=window.INDEX.boards?.[node.id];
  if(!raw)continue;
  const group=node.closest('details');
  const show=()=>{
   if(!group.open||node.firstElementChild)return;
   node.innerHTML=window.domainBoard(raw[0],raw[1])||'';
  };
  group.addEventListener('toggle',show);
  show();
 }
}
