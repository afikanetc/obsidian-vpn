/* UI KIT: интерактивные состояния компонентов */

(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);

  let toastTimer = 0;
  function toast(text) {
    const el = $('toast');
    el.textContent = text;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2200);
  }

  /* токены */
  const TOKENS = [
    ['Obsidian', '#060809', '--bg'],
    ['Surface 1', '#0b1014', '--s1'],
    ['Surface 2', '#101a20', '--s2'],
    ['Champagne', '#dcc199', '--gold-2'],
    ['Gold deep', '#8a6a3c', '--gold-4'],
    ['Deep teal', '#0f5c63', '--teal-3'],
    ['Teal glow', '#7be0e6', '--teal-1'],
    ['Success', '#3fd8c0', '--ok'],
    ['Ivory', '#f2f0ea', '--text'],
    ['Muted', '#8b979b', '--muted'],
  ];

  /* иконки на витрине */
  const ICONS = [
    ['shield', 'Щит'], ['layers', 'Слои'], ['users', 'Люди'], ['life', 'Поддержка'],
    ['check', 'Готово'], ['x', 'Закрыть'], ['copy', 'Копия'], ['alert', 'Внимание'],
    ['loader', 'Загрузка'], ['crown', 'Корона'], ['phone', 'Устройство'], ['card', 'Оплата'],
    ['gift', 'Бонус'], ['globe', 'Сеть'], ['chev', 'Далее'], ['arrow', 'Переход'],
    ['plus', 'Добавить'], ['settings', 'Настройки'],
  ];

  function boot() {
    const tokens = $('tokens');
    TOKENS.forEach(([name, hex, varName]) => {
      const el = document.createElement('div');
      el.className = 'token';
      el.innerHTML = `<span class="token-swatch" style="background:${hex}"></span>
        <span><b>${name}</b><small>${hex} · ${varName}</small></span>`;
      tokens.appendChild(el);
    });

    const icons = $('icons');
    ICONS.forEach(([id, label]) => {
      const el = document.createElement('div');
      el.className = 'icon-cell';
      el.innerHTML = `<svg class="i"><use href="#i-${id}"/></svg><small>${label}</small>`;
      icons.appendChild(el);
    });

    /* состояния кнопок: загрузка → успех */
    document.querySelectorAll('[data-demo]').forEach((btn) => {
      const mode = btn.dataset.demo;
      const original = btn.innerHTML;
      btn.addEventListener('click', () => {
        if (mode === 'loading') {
          btn.classList.add('is-loading');
          setTimeout(() => {
            btn.classList.remove('is-loading');
            btn.classList.add('is-success');
            btn.innerHTML = '<svg class="i"><use href="#i-check"/></svg> Готово';
            toast('Состояние «успех» — 1.2 с, затем возврат');
            setTimeout(() => {
              btn.classList.remove('is-success');
              btn.innerHTML = original;
            }, 1600);
          }, 1200);
        } else {
          btn.classList.add('is-success');
          btn.innerHTML = '<svg class="i"><use href="#i-check"/></svg> Выполнено';
          setTimeout(() => {
            btn.classList.remove('is-success');
            btn.innerHTML = original;
          }, 1400);
        }
      });
    });

    /* переключатели */
    document.querySelectorAll('[data-switch]').forEach((sw) => {
      sw.addEventListener('click', () => sw.classList.toggle('on'));
    });

    /* сегменты */
    document.querySelectorAll('#seg button').forEach((b) => {
      b.addEventListener('click', () => {
        document.querySelectorAll('#seg button').forEach((x) => x.classList.remove('is-active'));
        b.classList.add('is-active');
      });
    });

    /* ползунок */
    const slider = $('slider');
    if (slider) {
      const update = () => {
        $('sliderVal').textContent = slider.value;
      };
      slider.addEventListener('input', update);
      update();
    }

    /* навигация: индикатор переезжает */
    const nav = $('nav');
    const ind = $('navInd');
    const buttons = [...nav.querySelectorAll('button')];
    const move = () => {
      const active = nav.querySelector('button.is-active');
      const index = buttons.indexOf(active);
      const width = nav.clientWidth / buttons.length;
      ind.style.width = '18px';
      ind.style.transform = `translateX(${index * width + width / 2 - 9}px)`;
    };
    buttons.forEach((b) => {
      b.addEventListener('click', () => {
        buttons.forEach((x) => x.classList.remove('is-active'));
        b.classList.add('is-active');
        move();
      });
    });
    requestAnimationFrame(move);
    window.addEventListener('resize', move);

    /* анимации */
    document.querySelectorAll('[data-anim]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const box = $('animBox');
        const anim = btn.dataset.anim;
        box.dataset.anim = anim;
        box.innerHTML = `<span>${{ fade: 'Плавное появление', slide: 'Выезд снизу', pulse: 'Мягкий пульс' }[anim]}</span>`;
      });
    });
    $('animBox').innerHTML = '<span>Плавное появление</span>';
    $('animBox').dataset.anim = 'fade';

    $('retry').addEventListener('click', () => toast('Здесь будет повторный запрос'));
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
