"use strict";
const $=id=>document.getElementById(id);
const esc=x=>String(x??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
const num=(x,d=1)=>Number.isFinite(x)?x.toLocaleString("zh-CN",{minimumFractionDigits:d,maximumFractionDigits:d}):"N/A";
const pct=(x,d=1)=>Number.isFinite(x)?num(100*x,d)+"%":"N/A";
const count=x=>num(x,0);
const signed=x=>Number.isFinite(x)?(x>0?"+":"")+num(x,1):"N/A";
const pp=x=>Number.isFinite(x)?signed(100*x)+" 个百分点":"N/A";
const mean=values=>{const v=values.filter(Number.isFinite);return v.length?v.reduce((a,b)=>a+b,0)/v.length:null};
const tag=(s,cls='')=>'<span class="tag '+cls+'">'+esc(s)+'</span>';
const label={win:"达成",loss:"失败",stop:"主动停止",demo_end:"演示结束",content_end:"内容边界",window_end:"窗口完成",softlock:"疑似软锁",budget_steps:"步数上限",budget_time:"时间上限",policy_error:"策略异常",input_error:"输入失败",adapter_error:"适配异常",game_crash:"进程退出"};
const phase={play:"操作",menu:"菜单",gate:"穿门",...window.domainPhases};
const status=s=>tag(label[s]||s,s==='win'?'':s==='loss'?'warn':'neutral');
const scrollTable=(headers,rows,style="")=>'<div class="scroll"><table class="'+style+'"><thead><tr>'+headers.map(s=>'<th>'+esc(s)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(cell=>'<td>'+cell+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const option=(k,t)=>'<option value="'+esc(k)+'">'+esc(t)+'</option>';
const clip=text=>'<div class="copy"><code>'+esc(text)+'</code><button type="button" data-copy>复制</button></div>';
const hashState=()=>new URLSearchParams(location.hash.slice(1));
const bar=x=>!Number.isFinite(x)?'N/A':'<span class="bars"><span class="bar"><i style="width:'+Math.max(0,Math.min(100,x*100))+'%"></i></span>'+pct(x)+'</span>';
const empty=x=>'<p class="empty-text">'+esc(x)+'</p>';
const value=x=>Number.isFinite(x)?x:"N/A";
const queryLink=(pid,e=1,d=1,evt)=>'players/'+encodeURIComponent(pid)+'.html#e='+e+'&d='+d+(evt?'&ev='+evt:'');
function stepsLink(anchor,text){
 if(!anchor)return 'N/A';
 return '<a href="'+queryLink(anchor.run.split('__')[1],anchor.epoch,anchor.n)+'">'+esc(text||anchor.run)+'</a>';
}
function go(target,state){location.hash=state.toString();if(target)$(target)?.scrollIntoView({block:"start"})}
async function copyText(s){
 try{await navigator.clipboard.writeText(s);return true}catch{}
 const t=document.createElement('textarea');t.value=s;t.style.position="fixed";t.style.opacity="0";document.body.appendChild(t);
 t.select();const ok=document.execCommand('copy');t.remove();return ok;
}
document.addEventListener('click',async ev=>{
 const target=ev.target.closest('[data-copy]');
 if(!target)return;
 const src=target.parentElement.querySelector('code')?.textContent||location.href;
 const ok=await copyText(src);
 target.textContent=ok?'已复制':'请手选';setTimeout(()=>target.textContent='复制',1500);
});
function grouped(rows,key){
 const map=new Map();
 for(const r of rows){const k=key(r);if(!map.has(k))map.set(k,[]);map.get(k).push(r)}
 return map;
}
function chart(el,rows,series,callback){
 if(!rows.length){el.innerHTML=empty('没有符合筛选条件的记录');return}
 const w=540,h=265,L=45,R=18,T=17,B=34;
 const ymax=Math.max(1,...series.flatMap(s=>rows.map(r=>Number.isFinite(r[s.key])?r[s.key]:0)));
 const max=Math.ceil(ymax*10)/10;
 const x=i=>L+(w-L-R)*(rows.length===1?.5:i/(rows.length-1));
 const y=v=>T+(1-v/max)*(h-T-B);
 let svg='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="按局序的实际观测曲线">';
 for(let j=0;j<=4;j++){
  let val=max*j/4,top=y(val);
  svg+='<line x1="'+L+'" x2="'+(w-R)+'" y1="'+top+'" y2="'+top+'" stroke="#dfe7e4" stroke-dasharray="4 3"/><text text-anchor="end" x="'+(L-9)+'" y="'+(top+4)+'">'+num(val,2)+'</text>';
 }
 rows.forEach((r,i)=>{if(i===0||i===rows.length-1||((i%Math.ceil(rows.length/7))===0&&i<rows.length-2))svg+='<text text-anchor="middle" x="'+x(i)+'" y="'+(h-10)+'">'+r.epoch+'</text>'});
 for(const s of series){
  let path='',started=false;
  rows.forEach((r,i)=>{if(!Number.isFinite(r[s.key])){started=false;return}path+=(started?'L':'M')+x(i)+' '+y(r[s.key])+' ';started=true});
  svg+='<path d="'+path+'" fill="none" stroke="'+s.color+'" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>';
  rows.forEach((r,i)=>{
   if(!Number.isFinite(r[s.key]))return;
   const headline='第 '+r.epoch+' 局 · '+s.label+' '+num(r[s.key],3)+(Number.isFinite(r.people)?' · '+r.people+' 人':'');
   svg+='<circle cx="'+x(i)+'" cy="'+y(r[s.key])+'" r="4.1" tabindex="0" data-entry="'+i+'" aria-label="'+esc(headline)+'" fill="'+s.color+'" stroke="white" stroke-width="1.5"><title>'+esc(headline)+'</title></circle>';
  });
 }
 el.innerHTML=svg+'</svg><div class="hint" hidden></div>';
 const hint=el.querySelector('.hint');
 for(const c of el.querySelectorAll('circle')){
  c.onmouseenter=c.onfocus=()=>{const box=c.getBoundingClientRect(),base=el.getBoundingClientRect();hint.textContent=c.getAttribute('aria-label');hint.hidden=false;hint.style.left=Math.max(72,Math.min(base.width-72,box.left-base.left))+'px';hint.style.top=(box.top-base.top-5)+'px'};
  c.onmouseleave=c.onblur=()=>hint.hidden=true;
  c.onclick=()=>callback?.(rows[Number(c.dataset.entry)]);
  c.onkeydown=ev=>{if(ev.key==='Enter')c.click()};
 }
}
const series=[{key:'progress',label:'完成进度',color:'#086958'},{key:'novelty',label:'新交互 / 步',color:'#3859c4'},{key:'familiar',label:'已见组合占比',color:'#c25824'}];
function legend(){
 return '<div class="legend">'+series.map(s=>'<i style="background:'+s.color+'"></i>'+s.label).join(' · ')+'</div>';
}
