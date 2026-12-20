'use strict';
(() => {
 const id=x=>document.getElementById(x), data=window.PAIRS;
 function node(name,text,cls) {
   const el=document.createElement(name);
   if (text!=null) el.textContent=text;
   if(cls)el.className=cls;
   return el;
 }
 const section=(cls,...parts)=>{const el=node('div',null,cls);el.append(...parts);return el};
 const button=(text,fn)=>{const el=node('button',text);el.type='button';el.addEventListener('click',fn);return el};
 const set=(k,v)=>{id(k).textContent=v};
 const val=k=>id(k).value;
 const opt=(k,vs,allow=true)=>{
    const field=id(k);field.replaceChildren();
    if(allow)field.add(new Option('全部',''));
    for(const [k,v] of Object.entries(vs))field.add(new Option(v,k));
 };
 if(!data){set('focus','本机配对记录未载入。请同时保留此页面和相邻的 cases.js。');return}
 const items=data.cases;
 const info=data.labels;
 let position=0,list=[],pageSize=7;
 const short=r=>r.direction===1?'左胜右负':r.direction===-1?'左负右胜':r.direction===0?'胜负相同':'无胜负比较';
 const pc=v=>v==null?'N/A':(v*100).toFixed(1)+'%';
 const count=v=>v.toLocaleString('zh-CN');
 const terminal=v=>({win:'胜',loss:'负',stop:'停止',content_end:'内容终点',window_end:'观察结束',demo_end:'Demo 终点'})[v]||v;
 const names={new_keep:'保留记忆',new_clear:'清空记忆',old_keep:'保留记忆',old_clear:'清空记忆',
    fixed_keep:'保留记忆',fixed_clear:'清空记忆',first_keep:'保留记忆',first_clear:'清空记忆',
    hold_keep:'保留记忆',hold_clear:'清空记忆',hold_deep:'有前瞻',hold_shallow:'无前瞻',
    shallow:'无前瞻',deep:'有前瞻',attend_16:'最多看 16 项',attend_3:'最多看 3 项',
    noticing:'注意提示',overlooking:'忽略提示',risk_high:'更重视风险',risk_low:'较少考虑风险',
    greedy:'即时贪心',random:'均匀随机',search:'大预算搜索'};
 set('ident',data.experiment+'  /  '+data.name);
 set('kind',data.basis==='replicates'?'多轮复测 · 进度固定在第 '+data.epoch+' 局':'条件比较 · 参考第 '+data.epoch+' 局');
 if(data.has_report){id('mainlink').hidden=false;id('mainlink').href='../../../report/index.html'}
 opt('factor',Object.fromEntries(Object.entries(data.contrasts).map(([k,v])=>[k,v[2]])),false);
 opt('ability',info.ability);opt('taste',info.taste);
 opt('direction',{'positive':'左胜右负','negative':'左负右胜','equal':'胜负相同',
     'input':'发现输入分歧','same':'操作序列相同',...(data.rounds>1?{'mixed':'同一人两种方向'}:{})});
 opt('round',Object.fromEntries(Array.from({length:data.rounds},(_,i)=>[String(i+1),'第 '+(i+1)+' 轮'])));
 id('roundbox').hidden=data.rounds===1;
 const matches=r=>{
   switch(val('direction')) {
    case 'positive':return r.direction===1;
    case 'negative':return r.direction===-1;
    case 'equal':return r.direction===0;
    case 'input':return r.mode==='input';
    case 'same':return r.mode==='same';
    case 'mixed':return r.both;
    default:return true;
   }
 };
 function filter(focus){
    const pid=val('person').trim().toLowerCase();
    list=items.filter(r=>r.contrast===val('factor')&&(!val('ability')||val('ability')===r.ability)&&
      (!val('taste')||val('taste')===r.taste)&&(!val('round')||+val('round')===r.round)&&
      r.player_id.toLowerCase().includes(pid)&&matches(r));
    const win=list.filter(r=>r.direction===1).length,lose=list.filter(r=>r.direction===-1).length;
    const den=list.filter(r=>r.direction!==null).length;
    const opt=data.contrasts[val('factor')]||['',''];
    const card=(a,b,c)=>section('stat',node('span',a),node('b',b),node('span',c,'label'));
    id('summary').replaceChildren(
      card('当前配对',count(list.length),count(new Set(list.map(r=>r.player_id)).size)+' 个身份'),
      card('只有左侧赢',count(win),names[opt[0]]||opt[0]),
      card('只有右侧赢',count(lose),names[opt[1]]||opt[1]),
      card('同一画面上改变输入',count(list.filter(r=>r.mode==='input').length),'可比胜负 '+count(den)+' 对'));
    let index=focus?list.indexOf(focus):-1;
    if(index<0)index=list.findIndex(r=>r.mode==='input'&&r.direction);
    position=Math.max(0,index);
    draw();
 }
 function select(k,scroll=false){
    if(!list.length)return;
    position=Math.max(0,Math.min(list.length-1,k));draw();
    if(scroll&&innerWidth<=680)id('focus').scrollIntoView({block:'start'});
 }
 async function copy(ctrl,code){
   try{await navigator.clipboard.writeText(code.textContent);ctrl.textContent='已复制'}
   catch(e){const range=document.createRange();range.selectNodeContents(code);
     const sel=window.getSelection();sel.removeAllRanges();sel.addRange(range);
     ctrl.textContent='已选中，可手动复制'}
 }
 function arm(r,side) {
    const q=r[side],title=side==='left'?'左':'右';
    const out=section('arm '+side,node('h4',title+'侧 · '+(names[q.case]||q.case)));
    out.append(node('h3',q.title||'没有可对齐的分歧动作'));
    if(q.reason)out.append(node('p',q.reason));
    const fmt=v=>v==null?'N/A':Number.isInteger(v)?String(v):v.toFixed(2);
    const stat=(s,v)=>section('point',node('small',s),node('strong',v));
    const metrics=section('stats',stat('分支终局',terminal(q.outcome)),stat('结束进度',pc(q.progress)));
    if(r.n){
       metrics.append(stat('当手预览 / 实际',fmt(q.projected)+' / '+fmt(q.impact)),stat('当手净损失',fmt(q.loss)));
       if(data.timed)metrics.append(stat('模拟延迟',fmt(q.lag)+' ms'));
    }
    out.append(metrics);
    if(q.signal)out.append(node('p','首条引擎反馈 · '+q.signal));
    const path=data.prefix+'/'+q.log;
    const cmd='python3 lab.py replay --run '+path+(r.n?' --decision '+r.n:'')+
             (data.frozen?' --project @frozen':'')+' --repredict';
    const code=node('code',cmd);
    const btn=button('复制重放命令',e=>copy(e.currentTarget,code));
    out.append(section('cmd',node('small','在实验室根目录运行'),code,btn));
    return out;
 }
 function draw(){
   const size=list.length;
   const page=Math.floor(position/pageSize),start=page*pageSize;
   const pick=id('choices');pick.replaceChildren();
   list.slice(start,start+pageSize).forEach((r,i)=>{
       const b=button(r.player_id,()=>select(start+i,true));b.setAttribute('aria-pressed',String(position===start+i));
       const detail=node('small',(data.rounds>1?'轮 '+r.round+' · ':'')+(r.n?'D'+r.n:r.mode==='same'?'输入同序':'未对齐'));
       detail.append(node('span',short(r)));b.append(detail);pick.append(b);
   });
   set('pages',(size?page+1:0)+' / '+Math.ceil(size/pageSize));
   id('prev').disabled=page===0;id('next').disabled=(page+1)*pageSize>=size;id('step').disabled=size<2;
   const focus=id('focus'),r=list[position];
   if(!r){focus.replaceChildren(node('h2','这个范围内没有配对'),node('p','可以切换比较条件，或清除部分筛选。'));return}
   const heading=section('row',node('h2',r.player_id));
   if(data.has_report){
      const a=node('a','查看主实验档案 ↗');
      a.href='../../../report/players/'+encodeURIComponent(r.player_id)+'.html';heading.append(a);
   }
   const blurb=info.ability[r.ability]+' · '+info.taste[r.taste]+'　种子 '+r.seed+'　'+short(r);
   focus.replaceChildren(heading,node('p',blurb,'line'));
   if(data.rounds>1){
       const bar=section('row');bar.id='rounds';
       for(const u of items.filter(x=>x.player_id===r.player_id&&x.contrast===r.contrast).sort((a,b)=>a.round-b.round)){
          const b=button('轮 '+u.round+' · '+short(u),()=>{id('direction').value='';id('round').value='';filter(u)});
          if(u===r)b.className='now';bar.append(b);
       }
       focus.append(bar);
   }
   const note=r.mode==='same'?'两边记录的观察和操作序列相同。没有发现相同观察下的不同选择。':
       r.mode==='input'?'首次输入分歧　D'+r.n+' · '+[r.area,r.scene].filter(Boolean).join(' / ')+
          ' · 回合或窗口 '+r.turn+(r.matched_menu?'。当时的候选一致。':'。两侧候选不同，不能只归因于偏好。'):
       '轨迹长度不同或在选择前观察已不同。没有强行配对后面的动作。';
   focus.append(node('p',note,'note'),section('arms',arm(r,'left'),arm(r,'right')));
   const h=new URLSearchParams({contrast:r.contrast,player:r.player_id,round:r.round});
   try{history.replaceState(null,'','#'+h)}catch(e){}
 }
 const clear=()=>{['ability','taste','person','direction','round'].forEach(k=>id(k).value='')};
 ['factor','ability','taste','direction','round'].forEach(k=>id(k).addEventListener('change',()=>filter()));
 id('person').addEventListener('input',()=>filter());
 id('clear').onclick=()=>{clear();filter()};
 id('prev').onclick=()=>select((Math.floor(position/pageSize)-1)*pageSize);
 id('next').onclick=()=>select((Math.floor(position/pageSize)+1)*pageSize);
 id('step').onclick=()=>select((position+1)%list.length,true);
 const h=new URLSearchParams(location.hash.slice(1));
 let c=h.get('contrast');
 const requested=items.find(r=>r.contrast===c&&r.player_id===h.get('player')&&r.round===+(h.get('round')||1));
 id('factor').value=requested?c:(data.contrasts.transfer?'transfer':data.contrasts.memory?'memory':Object.keys(data.contrasts)[0]||'');
 filter(requested);
})();
