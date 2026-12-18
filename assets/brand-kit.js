/* RAHATOVSKI — Brand Kit: витрина. Иконки вставляются инлайн, чтобы работал currentColor. */

(() => {
  'use strict';

  const root = document.documentElement;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  /* иконки Phosphor (duotone) из assets/icons */
  const cache = {};
  const getIcon = (name) => cache[name] || (cache[name] = fetch(`assets/icons/${name}.svg`).then((r) => {
    if (!r.ok) throw new Error(name);
    return r.text();
  }));

  $$('[data-icon]').forEach(async (el) => {
    try {
      const tpl = document.createElement('template');
      tpl.innerHTML = (await getIcon(el.dataset.icon)).trim();
      const svg = tpl.content.firstElementChild;
      svg.setAttribute('class', 'ic');
      svg.setAttribute('aria-hidden', 'true');
      el.replaceWith(svg);
    } catch (e) {
      el.remove();
    }
  });

  /* тема */
  function setTheme(t) {
    root.dataset.theme = t;
    $$('[data-theme-set]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.themeSet === t)));
    localStorage.setItem('rv_kit_theme', t);
  }
  setTheme(localStorage.getItem('rv_kit_theme') || 'dark');
  $$('[data-theme-set]').forEach((b) => b.addEventListener('click', () => setTheme(b.dataset.themeSet)));

  /* тосты */
  let toastTimer = 0;
  function toast(text, kind = 'ok') {
    const el = $('#toast');
    el.textContent = text;
    el.dataset.kind = kind;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2400);
  }
  $$('[data-toast]').forEach((b) => b.addEventListener('click', () => toast(b.dataset.toast, b.dataset.kind || 'ok')));

  /* кнопка: загрузка → успех → возврат */
  $$('[data-demo="load"]').forEach((btn) => btn.addEventListener('click', () => {
    if (btn.classList.contains('is-loading')) return;
    const label = $('.lbl', btn);
    const original = label.textContent;
    btn.classList.add('is-loading');
    label.textContent = 'Сохраняем…';
    setTimeout(() => {
      btn.classList.remove('is-loading');
      btn.classList.add('is-success');
      label.textContent = 'Готово';
      toast('Подписка активирована');
    }, 1300);
    setTimeout(() => {
      btn.classList.remove('is-success');
      label.textContent = original;
    }, 3000);
  }));

  /* модальное окно */
  const sheet = $('#sheet');
  let sheetTimer = 0;
  function openSheet() {
    clearTimeout(sheetTimer);
    sheet.hidden = false;
    requestAnimationFrame(() => requestAnimationFrame(() => sheet.classList.add('open')));
  }
  function closeSheet() {
    sheet.classList.remove('open');
    sheetTimer = setTimeout(() => { sheet.hidden = true; }, 420);
  }
  $('[data-open-sheet]').addEventListener('click', openSheet);
  $('[data-close-sheet]').addEventListener('click', closeSheet);
  sheet.addEventListener('click', (e) => { if (e.target === sheet) closeSheet(); });

  /* нижняя навигация: индикатор переезжает */
  const nav = $('.bk-nav');
  const ind = $('.ind', nav);
  const tabs = $$('button', nav);
  function go(i) {
    tabs.forEach((b, k) => {
      b.classList.toggle('on', k === i);
      b.setAttribute('aria-current', k === i ? 'page' : 'false');
    });
    ind.style.transform = `translateX(${i * 100}%)`;
  }
  tabs.forEach((b, k) => b.addEventListener('click', () => go(k)));
  go(0);

  /* переключатели */
  $$('.switch').forEach((s) => s.addEventListener('click', () => {
    s.setAttribute('aria-checked', String(s.getAttribute('aria-checked') !== 'true'));
  }));

  /* чипы устройств */
  $$('.dev-chip').forEach((c) => c.addEventListener('click', () => c.classList.toggle('on')));
})();
