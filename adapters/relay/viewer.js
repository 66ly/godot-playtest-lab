"use strict";
window.domainBoard=(v,a)=>{
 if(!v.markers)return null;
 const lines=v.markers.map((item,i)=>{
  const picked=Number(a.id)===i;
  return '<div class="callout '+(picked?'ok':item===0?'warm':'')+'"><h4>'+['左','中','右'][i]+(picked?' ✓':'')+'</h4>'+['危险','信标','货箱','未知'][item]+(v.lane===i?'<br>起点':'')+'</div>';
 });
 return '<div class="columns">'+lines.join('')+'</div><p>目标 '+esc(v.score)+' / '+esc(v.goal)+' · 剩余体力 '+esc(v.hp)+' · 窗口 '+esc(v.duration)+' 帧</p>';
};
