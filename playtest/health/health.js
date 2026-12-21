(() => {
  'use strict';
  const filters = document.querySelector('.filters');
  const rows = Array.from(document.querySelectorAll('.check'));
  const buttons = filters.querySelectorAll('[data-filter]');
  const fields = filters.querySelectorAll('select,input');
  let status = '';

  function apply() {
    let visible = 0;
    for (const button of buttons) {
      button.setAttribute('aria-pressed', String(button.dataset.filter === status));
    }
    for (const row of rows) {
      let keep = !status || status === row.dataset.status;
      for (const field of fields) {
        const value = field.type === 'checkbox' && !field.checked ? '' : field.value;
        if (value && row.dataset[field.name] !== value) keep = false;
      }
      row.hidden = !keep;
      if (keep) visible++;
    }
    document.getElementById('empty').hidden = visible !== 0;
    filters.querySelector('output').textContent = '显示 ' + visible + ' / ' + rows.length + ' 项';
  }

  function reset() {
    status = '';
    for (const field of fields) {
      if (field.type === 'checkbox') field.checked = false;
      else field.value = '';
    }
    apply();
  }

  function reveal() {
    const goal = document.getElementById(location.hash.slice(1));
    if (!goal || !goal.classList.contains('check')) return;
    if (goal.hidden) reset();
    goal.open = true;
    goal.querySelector('summary').focus({preventScroll:true});
    goal.scrollIntoView({block:'start'});
  }

  for (const button of buttons) {
    button.addEventListener('click', () => {
      status = button.dataset.filter;
      apply();
    });
  }
  for (const field of fields) field.addEventListener('change', apply);
  document.getElementById('reset').addEventListener('click', reset);
  window.addEventListener('hashchange', reveal);
  for (const link of document.querySelectorAll('.picks a')) {
    link.addEventListener('click', () => {
      if (link.hash === location.hash) reveal();
    });
  }
  let prior;
  window.addEventListener('beforeprint', () => {
    if (prior) return;
    prior = rows.map(row => row.open);
    for (const row of rows) row.open = true;
  });
  window.addEventListener('afterprint', () => {
    rows.forEach((row, i) => { if (prior) row.open = prior[i]; });
    prior = undefined;
  });
  for (const button of document.querySelectorAll('#offers [data-sort]')) {
    button.addEventListener('click', () => {
      const column = Number(button.dataset.sort);
      const header = button.closest('th');
      const tbody = button.closest('table').tBodies[0];
      const ascending = header.getAttribute('aria-sort') === 'descending';
      for (const th of header.parentNode.cells) th.removeAttribute('aria-sort');
      header.setAttribute('aria-sort', ascending ? 'ascending' : 'descending');
      const sorted = Array.from(tbody.rows).sort((a,b) => {
        const x = a.cells[column].textContent, y = b.cells[column].textContent;
        const diff = column ? parseFloat(x.replace(/,/g,'')) - parseFloat(y.replace(/,/g,''))
                            : x.localeCompare(y, 'zh-Hans');
        return ascending ? diff : -diff;
      });
      tbody.append(...sorted);
    });
  }
  filters.hidden = false;
  apply();
  reveal();
})();
