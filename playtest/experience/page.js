/* All data was computed from archived logs in Python. This view only filters it. */
(() => {
  'use strict';
  const data = window.EXPERIENCE;
  if (!data) return;
  const {groups, players, dimensions, methods, order, labels, studies, rules} = data;
  const $ = name => document.getElementById('xp-' + name);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
  const num = n => n == null ? '—' : n.toLocaleString('en-US');
  const pct = x => x == null ? '—' : (Math.round((x + 1e-12) * 1000) / 10).toFixed(1) + '%';
  const pp = x => (x > 0 ? '+' : '') + (Math.sign(x)*Math.round(Math.abs(x)*1e4+1e-9)/100).toFixed(2);
  const score = x => x == null ? '—' : x.toFixed(1);
  const key = (obj, prop) => Object.prototype.hasOwnProperty.call(obj, prop) ? prop : '';
  const list = Object.keys(players).sort();
  const htmlLink = (file,title) => `<a href="${esc(file)}">${esc(title)} ↗</a>`;
  const isPair = k => k === 'mastery' || k === 'planning';
  const examples = {
    mastery: [['early','同局前段'],['late','同局后段']], payoff: [['payoff','达成实例'],['plain','未达成实例']],
    agency: [['agency','可选动作']], planning: [], discovery: [['new','有新发现的一局'],['known','没有新发现的一局']],
    challenge: [['loss','失败实例'],['win','成功实例']],
    friction: [['friction','同因再败'],['last_loss','首次挑战'],['return_visit','再次挑战']], return: [],
  };
  const cohort = g => g.ability && g.taste ? 'cell' : g.ability ? 'ability' : g.taste ? 'taste' : 'all';
  let selected, subject, expanded = '';
  function anchor(k, example) {
    const q = studies[k][0];
    const [pid, round] = example;
    if (!q || !q.has_page) return '';
    const params = new URLSearchParams({contrast:q.contrast,player:pid,round});
    const result = players[pid].pairs[k].find(x => x.round === round);
    const who = !result || !result.delta ? '同结果' : result.delta > 0 ? '实验组独赢' : '对照组独赢';
    return htmlLink(`../${q.basis}/${q.name}/pairs/index.html#${params}`, `第 ${round} 轮 · ${who}`);
  }
  function replay(k) {
    const out = [];
    if (isPair(k)) {
      const values = subject ? subject.pairs[k].slice(0, 8).map(v => [subject.id, v.round])
                             : Object.values(selected.scores[k].examples);
      for (const first of values) if (first) out.push(anchor(k, first));
      const s = studies[k][0];
      if (s) out.push(htmlLink(`../${s.basis}/${s.name}/paired.csv`,'配对记录 CSV'));
    }
    for (const [tag,title] of examples[k]) {
      const loc = subject ? subject.proof[tag] : selected.proof[tag];
      if (!loc) continue;
      const [id,ep,n] = subject ? [subject.id,...loc] : loc;
      out.push(htmlLink(`players/${encodeURIComponent(id)}.html#e=${ep}&d=${n}`,title));
    }
    return out.filter(Boolean).join('　');
  }
  function diagnosis(k) {
    if (!subject) return selected.scores[k].diagnosis;
    const p = subject;
    if (isPair(k)) {
      const row = p.contrasts[k];
      if (!row.n) return row.reason;
      const who = k === 'mastery' ? '保留经验' : '开启前瞻';
      return `${who}独赢 ${row.numerator} 对，对照方独赢 ${row.reverse} 对，同胜同败 ${row.tied} 对。${row.reason || ''}`;
    }
    if (p.reasons[k]) return p.reasons[k];
    const [a, b] = p.counts[k], n = num(a), all = num(b);
    if (k === 'agency') return `合并记录中，${n} / ${all} 次决策有多种有竞争力的结果。得分按局平均。`;
    if (k === 'discovery') return `${n} / ${all} 局重玩中出现了新方法、新规则或新组合。`;
    if (k === 'friction') return `首次有明确败因的失败以后，${all} 次失败中有 ${n} 次重复了场景与败因。`;
    if (k === 'challenge') return `${all} 局有胜负，${n} 局失败。${p.milestone == null ? '' : p.milestone ? '打赢过最终战。' : '观察期内没打赢最终战。'}`;
    if (rules.mode === 'streak') return `${all} 局中，${n} 局至少连续两次达成阶段目标。`;
    return `${n} / ${all} 个可评估场次出现多目标爆发。` + (rules.event ? `其中 ${num(p.multi[4])} 场还有接力。` : '');
  }
  function detail(k) {
    const v = selected.scores[k], r = subject && isPair(k) ? subject.contrasts[k] : v;
    const lines = [methods[k]];
    if (isPair(k) && r.n) {
      lines.push(`共 ${num(r.n)} 对，实验组独赢 ${num(r.numerator)} 对，反向独赢 ${num(r.reverse)} 对，同胜同败 ${num(r.tied)} 对。得分只比较 ${num(r.denominator)} 对不同的结局。`);
      lines.push(`计入相同结局后，两边分别赢 ${num(r.left)} 和 ${num(r.right)} 局。胜率差 ${pp(r.net)} 个百分点。`
        + (r.net_interval95 ? `95% 模拟区间为 ${r.net_interval95.map(pp).join(' 至 ')} 个百分点。` : ''));
      if (r.net_design) lines.push(`胜率差按本批对照的设置重抽 ${num(r.net_design.draws)} 次。`);
      if (k === 'planning') lines.push(`额外前瞻实际参与了 ${num(r.tested)} 对决策。`);
    } else if (!subject && v.denominator) {
      lines.push(`有 ${num(v.people)} 人提供了有效记录。合并计数为 ${num(v.numerator)} / ${num(v.denominator)}。长局和玩得多的玩家不会因此获得更高权重。`);
    }
    if (!subject && v.interval95) lines.push(`得分的 95% 模拟区间为 ${v.interval95.map(x=>pct(x).slice(0,-1)).join(' 至 ')}。`);
    if (subject) lines.push(`同组 ${selected.n} 人，${dimensions[k]}得分为 ${score(v.score)}。`);
    if (k === 'mastery') {
      const b = subject ? subject.individual_growth : selected.extra.growth;
      if (b.runs) lines.push(`同一局内的成长另算。${num(b.runs)} 局中有 ${num(b.higher)} 局后段每手收益提高。前后段均值为 ${b.early.toFixed(2)} 和 ${b.late.toFixed(2)}。只比较两处都到过的记录。`);
      else lines.push('没有同一局中可比的前后期记录，不推断局内成长。');
    }
    if (k === 'payoff') lines.push('这里只测实际事件出现的频率。玩家是否刻意安排、视觉和音效是否让人满意，需要另外观察。');
    if (k === 'agency') lines.push('参考值只衡量适配器能观察到的结果。差距大不意味着绝对唯一解。');
    if (k === 'discovery') lines.push('只换外观、名字或坐标不算新方法。主动沿用熟悉的办法也会使这个比例下降。');
    if (k === 'friction') {
      const [a,b] = subject ? subject.quick_retry : selected.extra.retry;
      if (b) lines.push(`失败后下一局目标可比的 ${num(b)} 次重试中，有 ${num(a)} 次再次失败且没走得更远。`);
    }
    if (k === 'return') {
      const retry = data.voluntary;
      if (retry) lines.push(`全体模拟玩家在 ${num(retry.n)} 次机会中选择继续 ${num(retry.yes)} 次。一个人可以产生多次选择，不能据此预测真人留存。`);
      else lines.push(data.mandatory ? '本实验规定了重复次数，没有自主退出的选择。' : '还未观察到主动重开或停止的选择。');
    }
    const refs = replay(k);
    return lines.map(x=>`<p>${esc(x)}</p>`).join('')+(refs?`<p class="xp-evidence">${refs}</p>`:'');
  }
  function render() {
    const rows = order.map(k => {
      const active = expanded === k;
      const v = subject ? subject.scores[k] : selected.scores[k].score;
      const color = k === 'friction' || k === 'challenge' ? 'pressure' : '';
      const value = v == null ? k === 'return' ? '待校准' : '—' : score(v);
      const bar = v == null ? '' : `<meter min="0" max="100" value="${v}" aria-hidden="true"></meter>`;
      return `<tr class="xp-line" data-xp="${k}"><th scope="row"><button type="button" aria-expanded="${active}" aria-controls="xrow-${k}">${dimensions[k]}</button></th><td class="${color}">${value}${bar}</td><td>${esc(diagnosis(k))}</td></tr>
        <tr class="xp-why" id="xrow-${k}" ${active?'':'hidden'}><td colspan="3"><div>${detail(k)}</div></td></tr>`;
    });
    $('live').innerHTML = `<table class="xp-table"><thead><tr><th>维度</th><th>模拟分 <small>/ 100</small></th><th>诊断</th></tr></thead><tbody>${rows.join('')}</tbody></table>`;
    const advice = $('advice');
    advice.hidden = !subject;
    if (subject) {
      const opener = subject.opener;
      const line = opener ? `最常用的起手是「${esc(opener[0])}」，共 ${opener[1]} / ${opener[2]} 次。` : '';
      advice.innerHTML = `<b>${esc(selected.label)}　</b>${line}${esc(subject.advice)}　${htmlLink('players/'+encodeURIComponent(subject.id)+'.html','查看回放')}`;
    }
    $('label').textContent = subject ? subject.id : `${selected.n} 人 · ${num(selected.episodes)} 局`;
    const w = subject ? subject.windows : selected.extra.windows;
    $('period').textContent = `${subject ? subject.id : selected.label}　·　第一局作为起点。后面各段只看重玩时实际用出的新互动。`;
    $('windows').innerHTML = w.map(r=>{
      const val = r.eligible ? r.new/r.eligible : null;
      const period = r.start === r.end ? '第 '+r.start+' 局' : `第 ${r.start}–${r.end} 局`;
      const facts = r.eligible ? `${num(r.new)} / ${num(r.eligible)} 局，平均首次用出 ${(r.distinct/r.eligible).toFixed(2)} 种互动` : r.start===1?'首次记录':'没有可评估的重玩';
      return `<div><b>${period}</b><meter min="0" max="1" value="${val||0}" aria-hidden="true"></meter><strong>${pct(val)}</strong><span>${facts}</span></div>`;
    }).join('');
    matrix();
  }
  function matrix() {
    const kind = $('kind').value;
    const top = order.slice(0,-1).map(k=>`<th scope="col">${dimensions[k]}</th>`).join('');
    const rows = groups.filter(g=>!g.index||cohort(g)===kind).map(g=>{
      const items = order.slice(0,-1).map(k=>`<td>${score(g.scores[k].score)}</td>`).join('');
      return `<tr class="${g.index===selected.index?'selected':''}"><th scope="row"><button type="button" data-cohort="${g.index}">${esc(g.label)}</button></th><td>${g.n}</td>${items}</tr>`;
    });
    $('matrix').innerHTML = `<table><thead><tr><th>组别</th><th>人数</th>${top}</tr></thead><tbody>${rows.join('')}</tbody></table>`;
  }
  function choose(g, person, init=false) {
    selected = g; subject = person; expanded = '';
    $('ability').value = g.ability || '';
    $('taste').value = g.taste || '';
    $('player').options.length = 1;
    for (const pid of list) {
      const p = players[pid];
      if ((!g.ability || p.ability===g.ability) && (!g.taste || p.taste===g.taste)) {
        $('player').add(new Option(pid,pid));
      }
    }
    $('player').value = person ? person.id : '';
    if (cohort(g) !== 'all') $('kind').value = cohort(g);
    render();
    if (!init) {
      const args = person ? {player:person.id} : g.index ? {group:g.index} : {};
      const u = new URL(location.href);u.search=new URLSearchParams(args);u.hash='';
      try {history.replaceState(null,'',u.href);} catch { /* Offline viewers may disallow changing file URLs. */ }
    }
  }
  function filter() {
    const a = $('ability').value,t = $('taste').value;
    choose(groups.find(g=>(g.ability||'')===a&&(g.taste||'')===t)||groups[0], null);
  }
  for (const id of ['ability','taste']) {
    for (const [value,label] of Object.entries(labels[id])) $(id).add(new Option(label,value));
    $(id).onchange = filter;
  }
  $('player').onchange = ()=>{
    const p=players[$('player').value];
    if(p) choose(groups[p.cell],p); else filter();
  };
  $('reset').onclick=()=>choose(groups[0],null);
  $('kind').onchange=matrix;
  $('matrix').onclick=e=>{
    const target=e.target.closest('button[data-cohort]');
    if(target){
      choose(groups[+target.dataset.cohort],null);
      $('scores').scrollIntoView({block:'start'});
    }
  };
  $('live').onclick=e=>{
    const row=e.target.closest('[data-xp]');
    if (!row || window.getSelection().toString()) return;
    expanded=expanded===row.dataset.xp ? '' : row.dataset.xp;
    for(const tr of $('live').querySelectorAll('[data-xp]')){
      const opened=tr.dataset.xp===expanded;
      tr.querySelector('button').setAttribute('aria-expanded',String(opened));
      document.getElementById('xrow-'+tr.dataset.xp).hidden=!opened;
    }
    if(row.getBoundingClientRect().top<68||row.getBoundingClientRect().bottom>innerHeight-100)row.scrollIntoView({block:'start'});
  };
  const sources = [];
  for(const k of ['mastery','planning']){
    studies[k].forEach((s,i)=>{
      const net = s.n ? pp((s.gain-s.loss)/s.n)+' 个百分点' : '无胜负';
      sources.push(`<p><b>${dimensions[k]} · ${i?'另列':'主表'}</b>　${esc(s.name)}　${num(s.n)} 对，独赢 ${num(s.gain)} 对，反向独赢 ${num(s.loss)} 对。净胜率差 ${net}。</p>`);
    });
  }
  $('studies').innerHTML=sources.join('');
  const q=new URLSearchParams(location.search);
  const id=key(players,q.get('player'));
  const p=id?players[id]:null;
  choose(groups[p?p.cell:+q.get('group')]||groups[0],p,true);
})();
