/* OBSIDIAN VPN — 4 раздела. Цены и проверки приходят с сервера. */

(() => {
  'use strict';

  const tg = window.Telegram && window.Telegram.WebApp;
  const inTelegram = Boolean(tg && tg.initData);
  const TITLES = { 1: '1 месяц', 3: '3 месяца', 6: '6 месяцев', 12: '12 месяцев' };

  const state = {
    me: null,
    months: 3,
    devices: 2,
    quote: null,
    base: { 1: 100, 3: 250, 6: 450, 12: 790 },
    deviceMonth: 60,
    maxDevices: 10,
    tickets: [],
    sound: localStorage.getItem('rv_sound') === 'on',
  };

  const $ = (id) => document.getElementById(id);

  async function api(path, body) {
    const res = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Init-Data': inTelegram ? tg.initData : '' },
      body: JSON.stringify(body || {}),
    });
    if (!res.ok) throw new Error(`${path}: ${res.status}`);
    return res.json();
  }

  const demoMe = () => ({
    user: { id: 0, name: 'Альфред' },
    ref_link: 'https://t.me/obsidian_vpn_bot',
    subscription: {
      active: true,
      months: 6,
      until: '14 марта 2027',
      days: 96,
      devices: 2,
      devices_max: 4,
      slots_free: 2,
    },
    devices: [],
    events: [],
    infra: { provider: 'demo', online: null, checked_at: '—', max_devices: 10 },
    rewards: { invited: 0, bonus_days: 7 },
    partner: null,
  });

  const demoQuote = (months, devices) => {
    const base = state.base[months];
    const extraDevices = Math.max(0, devices - 2);
    const extra = extraDevices * 60 * months;
    const total = base + extra;
    return {
      months, devices, total,
      included_devices: 2,
      extra_devices: extraDevices,
      extra_price: extra,
      per_month: Math.round(total / months),
      saving: Math.max(0, 100 * months + extraDevices * 60 * months - total),
      stars: Math.round(total * 0.6),
      base_prices: state.base,
      device_month_rub: 60,
      max_devices: 10,
    };
  };

  async function load() {
    if (!inTelegram) {
      state.me = demoMe();
      await updateQuote();
      render();
      return;
    }
    try {
      state.me = await api('/api/me');
    } catch (e) {
      state.me = null;
      toast('Нет связи с ботом. Статус подписки не проверен.');
    }
    await updateQuote();
    render();
    loadTickets();
  }

  async function loadTickets() {
    if (!inTelegram) return;
    try {
      state.tickets = (await api('/api/tickets')).tickets || [];
    } catch (e) {
      state.tickets = [];
    }
    renderTickets();
  }

  /* ── звук ───────────────────────────────────────────────── */
  const audio = { ctx: null };

  function audioCtx() {
    if (audio.ctx) return audio.ctx;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    audio.ctx = new AC();
    return audio.ctx;
  }

  function tone(freq, to, dur, gain, type, at) {
    if (!state.sound) return;
    const ctx = audioCtx();
    if (!ctx) return;
    if (ctx.state === 'suspended') ctx.resume().catch(() => {});
    const t0 = ctx.currentTime + (at || 0.01);
    const osc = ctx.createOscillator();
    const env = ctx.createGain();
    osc.type = type || 'sine';
    osc.frequency.setValueAtTime(freq, t0);
    if (to) osc.frequency.exponentialRampToValueAtTime(to, t0 + dur);
    env.gain.setValueAtTime(0.0001, t0);
    env.gain.exponentialRampToValueAtTime(gain, t0 + 0.012);
    env.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    osc.connect(env);
    env.connect(ctx.destination);
    osc.start(t0);
    osc.stop(t0 + dur + 0.02);
  }

  /* «холодный металл»: стеклянный тик, титановый аккорд и низкий отказ */
  const sTick = () => {
    tone(2320, 3140, 0.045, 0.032, 'sine');
    tone(4640, null, 0.028, 0.009, 'sine', 0.04);
  };
  const sChime = () => {
    tone(523, 1046, 0.26, 0.04, 'sine', 0.01);
    tone(157, null, 0.4, 0.028, 'sine', 0.02);
    tone(784, 1568, 0.3, 0.03, 'sine', 0.1);
    tone(2093, 3136, 0.34, 0.016, 'sine', 0.2);
  };
  const sError = () => {
    tone(311, 233, 0.18, 0.055, 'sine');
    tone(233, 175, 0.26, 0.042, 'sine', 0.13);
  };

  /* крылья: короткий всплеск воздуха, а не удар */
  function noise(dur, gain, freq, q, at) {
    const ctx = audioCtx();
    if (!ctx) return;
    const t0 = ctx.currentTime + 0.02 + (at || 0);
    const len = Math.max(1, Math.floor(ctx.sampleRate * dur));
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < len; i += 1) data[i] = (Math.random() * 2 - 1) * (1 - i / len);
    const src = ctx.createBufferSource();
    src.buffer = buf;
    const bp = ctx.createBiquadFilter();
    bp.type = 'bandpass';
    bp.Q.value = q || 1;
    bp.frequency.value = freq || 1200;
    const env = ctx.createGain();
    env.gain.setValueAtTime(0.0001, t0);
    env.gain.exponentialRampToValueAtTime(gain, t0 + 0.05);
    env.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    src.connect(bp);
    bp.connect(env);
    env.connect(ctx.destination);
    src.start(t0);
    src.stop(t0 + dur);
  }

  /* титан в заставке: холодный порыв воздуха и низкий подъём.
     Это звук самой заставки, поэтому кнопка звука его не глушит: она отвечает
     за остальные звуки, а порыв звучит один раз при запуске. */
  function sWind() {
    const ctx = audioCtx();
    if (!ctx) return;
    if (ctx.state === 'suspended') ctx.resume().catch(() => {});
    noise(1.8, 0.05, 620, 0.9, 0.02);
    noise(2.2, 0.026, 2400, 1.1, 0.4);
    const t0 = ctx.currentTime + 0.02;
    const osc = ctx.createOscillator();
    const env = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(146, t0);
    osc.frequency.linearRampToValueAtTime(219, t0 + 2);
    env.gain.setValueAtTime(0.0001, t0);
    env.gain.exponentialRampToValueAtTime(0.018, t0 + 0.55);
    env.gain.exponentialRampToValueAtTime(0.0001, t0 + 2.3);
    osc.connect(env);
    env.connect(ctx.destination);
    osc.start(t0);
    osc.stop(t0 + 2.4);
  }

  function toggleSound() {
    state.sound = !state.sound;
    localStorage.setItem('rv_sound', state.sound ? 'on' : 'off');
    if ($('sound-use')) $('sound-use').setAttribute('href', state.sound ? '#i-sound-on' : '#i-sound-off');
    if ($('sound-btn')) $('sound-btn').setAttribute('aria-pressed', String(state.sound));
    if (state.sound) sChime();
  }

  /* оба кристалла крутятся в одной фазе, даже после смены экрана */
  function syncCrystals() {
    const brand = document.querySelector('.brand-crystal');
    const card = document.querySelector('.status-emblem .ico');
    if (!brand || !card || !brand.getAnimations || !card.getAnimations) return;
    const lead = brand.getAnimations();
    card.getAnimations().forEach((anim) => {
      const twin = lead.find((a) => a.animationName === anim.animationName);
      if (twin && twin.currentTime != null) anim.currentTime = twin.currentTime;
    });
  }

  /* ── интерфейс ──────────────────────────────────────────── */
  let toastTimer = 0;
  function toast(text) {
    const el = $('toast');
    el.textContent = text;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2500);
  }

  function openSheet(title, html, actions) {
    $('sheet-title').textContent = title;
    $('sheet-text').innerHTML = html;
    const box = $('sheet-actions');
    box.textContent = '';
    (actions || [{ label: 'Закрыть', onClick: closeSheet }]).forEach((a) => {
      const b = document.createElement('button');
      b.className = a.primary ? 'btn-primary' : 'btn-mini wide';
      b.textContent = a.label;
      b.addEventListener('click', a.onClick);
      box.appendChild(b);
    });
    $('sheet').hidden = false;
    sTick();
  }

  const closeSheet = () => { $('sheet').hidden = true; };

  function openForm(title, fields, submitLabel, onSubmit) {
    const html = `<div class="form">${fields.map((f) => {
      const control = f.type === 'select'
        ? `<select data-field="${f.name}">${f.options.map((o) => `<option>${o}</option>`).join('')}</select>`
        : `<input data-field="${f.name}" type="${f.type || 'text'}" placeholder="${f.placeholder || ''}"/>`;
      return `<label class="field"><span>${f.label}</span>${control}</label>`;
    }).join('')}</div>`;

    openSheet(title, html, [
      {
        label: submitLabel,
        primary: true,
        onClick: async () => {
          const v = {};
          document.querySelectorAll('#sheet-text [data-field]').forEach((el) => { v[el.dataset.field] = el.value; });
          await onSubmit(v);
        },
      },
      { label: 'Отмена', onClick: closeSheet },
    ]);
  }

  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (e) {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    }
  }

  /* ── главная ──────────────────────────────────────────── */
  function renderSubscription(me, unavailable = false) {
    const sub = me.subscription;
    const active = Boolean(sub && sub.active);
    const months = Number(sub && sub.months);
    const planTitle = TITLES[months] || `${months} месяцев`;
    $('hero-title').closest('.status').dataset.state = unavailable ? 'error' : active ? 'active' : 'inactive';
    $('sub-badge').textContent = unavailable ? 'Нет связи' : active ? 'Активна' : 'Нет подписки';
    $('hero-title').textContent = unavailable
      ? 'Статус недоступен'
      : active ? `PREMIUM · ${planTitle}` : 'Подписка не оформлена';
    $('hero-sub').textContent = unavailable
      ? 'Не удалось получить данные. Попробуйте обновить статус.'
      : active ? `Действует до ${sub.until || '—'}` : 'VPN-доступ появится после оформления подписки.';
    $('sub-access').textContent = unavailable ? 'Не удалось проверить' : active ? 'Доступен по подписке' : 'Не активирован';
    $('sub-until').textContent = active ? `${sub.days} дн` : '—';
    $('sub-devices').textContent = active ? `${sub.devices} / ${sub.devices_max}` : '—';
    document.querySelectorAll('[data-active-only]').forEach((row) => { row.hidden = unavailable || !active; });
    document.querySelectorAll('[data-inactive-only]').forEach((row) => { row.hidden = unavailable || active; });
    $('preview-note').hidden = inTelegram;
    $('cta-key').hidden = unavailable || !active;
    $('cta-renew').hidden = unavailable;
    $('cta-renew-label').textContent = active ? 'Продлить подписку' : 'Посмотреть тарифы';
    $('cta-retry').hidden = !unavailable;
  }

  function greetingFor(date = new Date()) {
    const h = date.getHours();
    if (h >= 5 && h < 12) return 'Доброе утро';
    if (h >= 12 && h < 18) return 'Добрый день';
    if (h >= 18 && h < 23) return 'Добрый вечер';
    return 'Доброй ночи';
  }

  function render() {
    const me = state.me || demoMe();
    const telegramName = tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.first_name;
    const fullName = (me.user && me.user.name) || telegramName || 'Альфред';
    const firstName = String(fullName).trim().split(/\s+/)[0] || 'Альфред';
    $('welcome-name').textContent = firstName;
    if ($('home-hello')) $('home-hello').textContent = `${greetingFor()},`;
    me.events = me.events || [];
    me.devices = me.devices || [];
    me.rewards = me.rewards || { invited: 0, bonus_days: 7 };
    renderSubscription(me, inTelegram && !state.me);

    const events = $('events');
    events.textContent = '';
    if (!me.events.length) {
      events.innerHTML = '<div class="empty">Событий пока нет</div>';
    } else {
      me.events.forEach((e) => {
        const row = document.createElement('div');
        row.className = 'event';
        row.innerHTML = `<svg class="ico"><use href="#${e.kind === 'bonus' ? 'i-gift' : e.kind === 'device' ? 'i-phone' : 'i-plans'}"/></svg>
          <div><b>${e.text}</b><small>${e.at}</small></div>`;
        events.appendChild(row);
      });
    }

    renderPlans();
    renderFriends();
    renderDevices();
    renderTickets();
    renderFaq();
  }

  /* ── тарифы: карточки + устройства ──────────────────── */
  async function updateQuote() {
    try {
      state.quote = inTelegram
        ? await api('/api/price', { months: state.months, devices: state.devices })
        : demoQuote(state.months, state.devices);
    } catch (e) {
      state.quote = demoQuote(state.months, state.devices);
    }
    if (state.quote.base_prices) {
      state.base = {};
      Object.keys(state.quote.base_prices).forEach((k) => { state.base[Number(k)] = state.quote.base_prices[k]; });
    }
    if (state.quote.device_month_rub) state.deviceMonth = state.quote.device_month_rub;
    if (state.quote.max_devices) state.maxDevices = state.quote.max_devices;
    renderPlans();
  }

  function priceFor(months) {
    const extraDevices = Math.max(0, state.devices - 2);
    return state.base[months] + extraDevices * state.deviceMonth * months;
  }

  /* ── тарифы: круговой барабан ───────────────────────── */
  const wheel = { rot: -90, anim: null, dragging: false, lastY: 0, vel: 0, raf: 0, bound: false };

  const monthsList = () => Object.keys(state.base).map(Number).sort((a, b) => a - b);

  function wheelRadius() {
    const stage = $('wheel');
    const w = stage ? stage.clientWidth : 340;
    return Math.min(126, Math.max(100, w * 0.29));
  }

  function paintWheel() {
    const orbit = $('plans');
    if (!orbit) return;
    const r = wheelRadius();
    const nodes = orbit.children;
    for (let i = 0; i < nodes.length; i += 1) {
      const a = i * 90 + wheel.rot;
      const x = Math.sin((a * Math.PI) / 180) * r;
      const y = -Math.cos((a * Math.PI) / 180) * r;
      const d = Math.abs((((a + 180) % 360) + 360) % 360 - 180);
      const k = Math.min(d / 180, 1);
      nodes[i].style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) scale(${(1.05 - k * 0.28).toFixed(3)})`;
      nodes[i].style.opacity = (1 - k * 0.62).toFixed(3);
      nodes[i].style.filter = k > 0.2 ? `blur(${(k * 1.7).toFixed(2)}px)` : 'none';
      nodes[i].style.zIndex = String(20 - Math.round(k * 10));
    }
  }

  function markActive() {
    const orbit = $('plans');
    if (!orbit) return;
    const list = monthsList();
    const idx = Math.max(0, list.indexOf(state.months));
    for (let i = 0; i < orbit.children.length; i += 1) {
      orbit.children[i].classList.toggle('is-active', i === idx);
    }
  }

  function wheelTick(now) {
    if (wheel.anim) {
      const p = Math.min(1, (now - wheel.anim.start) / wheel.anim.dur);
      const e = 1 - Math.pow(1 - p, 3);
      wheel.rot = wheel.anim.from + (wheel.anim.to - wheel.anim.from) * e;
      paintWheel();
      if (p >= 1) { wheel.rot = wheel.anim.to; wheel.anim = null; }
    }
    if (wheel.anim || wheel.dragging) {
      wheel.raf = requestAnimationFrame(wheelTick);
    } else {
      wheel.raf = 0;
    }
  }

  function ensureWheelLoop() {
    if (!wheel.raf) wheel.raf = requestAnimationFrame(wheelTick);
  }

  function spinToIndex(idx, dur) {
    const list = monthsList();
    const n = list.length;
    const safe = ((idx % n) + n) % n;
    wheel.anim = { from: wheel.rot, to: -safe * 90, start: performance.now(), dur: dur || 460 };
    ensureWheelLoop();
  }

  function commitMonths(months) {
    if (!months || months === state.months) return;
    state.months = months;
    sTick();
    updateQuote().then(renderTotal);
  }

  function bindWheel() {
    if (wheel.bound) return;
    const stage = $('wheel');
    if (!stage) return;
    wheel.bound = true;

    stage.addEventListener('pointerdown', (e) => {
      wheel.dragging = true;
      wheel.lastY = e.clientY;
      wheel.vel = 0;
      wheel.anim = null;
      ensureWheelLoop();
      if (stage.setPointerCapture) { try { stage.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ } }
    });

    stage.addEventListener('pointermove', (e) => {
      if (!wheel.dragging) return;
      const dy = e.clientY - wheel.lastY;
      wheel.lastY = e.clientY;
      const delta = -dy * 0.6;
      wheel.rot += delta;
      wheel.vel = delta;
      paintWheel();
    });

    const release = () => {
      if (!wheel.dragging) return;
      wheel.dragging = false;
      const projected = wheel.rot + wheel.vel * 6;
      const snapped = Math.round(projected / 90) * 90;
      const list = monthsList();
      const n = list.length;
      const idx = ((-Math.round(snapped / 90)) % n + n) % n;
      spinToIndex(idx);
      commitMonths(list[idx]);
      markActive();
    };

    stage.addEventListener('pointerup', release);
    stage.addEventListener('pointercancel', release);
    stage.addEventListener('pointerleave', release);

    stage.addEventListener('wheel', (e) => {
      e.preventDefault();
      const list = monthsList();
      const n = list.length;
      const cur = Math.max(0, list.indexOf(state.months));
      const next = (cur + (e.deltaY > 0 ? 1 : -1) + n) % n;
      spinToIndex(next);
      commitMonths(list[next]);
      markActive();
    }, { passive: false });
  }

  function renderPlans() {
    const orbit = $('plans');
    if (!orbit) return;

    const list = monthsList();
    if (orbit.children.length !== list.length) {
      orbit.textContent = '';
      list.forEach((months, i) => {
        const node = document.createElement('button');
        node.type = 'button';
        node.className = 'wheel-node';
        node.dataset.months = String(months);
        node.innerHTML = `
          <span class="plan-card">
            <span class="plan-num">0${i + 1}</span>
            <b class="plan-title">${TITLES[months]}</b>
            <span class="plan-days">${months * 30} дней · ${state.devices} устр.</span>
            <span class="plan-price">${priceFor(months)} ₽</span>
          </span>`;
        node.addEventListener('click', () => {
          const idx = monthsList().indexOf(months);
          spinToIndex(idx);
          commitMonths(months);
          markActive();
        });
        orbit.appendChild(node);
      });
      bindWheel();
      if (!orbit.dataset.placed) {
        wheel.rot = -Math.max(0, list.indexOf(state.months)) * 90;
        orbit.dataset.placed = '1';
      }
    } else {
      list.forEach((months, i) => {
        const node = orbit.children[i];
        node.dataset.months = String(months);
        node.querySelector('.plan-days').textContent = `${months * 30} дней · ${state.devices} устр.`;
        node.querySelector('.plan-price').textContent = `${priceFor(months)} ₽`;
      });
    }

    markActive();
    paintWheel();
    renderTotal();
    renderPick();
  }

  function renderTotal() {
    const q = state.quote || demoQuote(state.months, state.devices);
    $('sum-total').textContent = `${q.total} ₽`;
    $('sum-per-month').textContent = `${q.per_month} ₽`;
    $('sum-extra').textContent = q.extra_price ? `+${q.extra_price} ₽` : 'включено';
    $('sum-saving').textContent = `${q.saving} ₽`;
    $('sum-saving-row').hidden = q.saving <= 0;
    $('pay-stars').textContent = q.stars;
  }

  function renderPick() {
    const row = $('pick-row');
    if (!row) return;
    row.textContent = '';
    const included = (state.quote && state.quote.included_devices) || 2;
    for (let i = included; i <= state.maxDevices; i += 1) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'pick' + (i === state.devices ? ' active' : '');
      b.textContent = i;
      b.addEventListener('click', () => {
        state.devices = i;
        sTick();
        updateQuote().then(renderTotal);
      });
      row.appendChild(b);
    }
    $('pick-label').textContent = `${state.devices} ${state.devices === 1 ? 'устройство' : 'устройств'}`;
  }

  async function onBuy() {
    if (!inTelegram) {
      openSheet('Демо-превью', 'Оплата доступна внутри Telegram. Цену считает сервер.', [
        { label: 'Понятно', onClick: closeSheet },
      ]);
      return;
    }
    try {
      const data = await api('/api/invoice', { months: state.months, devices: state.devices });
      if (!tg.openInvoice) {
        tg.openTelegramLink(data.link);
        return;
      }
      tg.openInvoice(data.link, (status) => {
        if (status === 'paid') {
          sChime();
          toast('Оплачено — подписка активирована');
          load();
        } else if (status === 'failed') {
          sError();
          toast('Оплата не прошла');
        }
      });
    } catch (e) {
      sError();
      toast('Не удалось создать счёт');
    }
  }

  /* ── друзья ──────────────────────────────────────────── */
  function renderFriends() {
    const me = state.me || demoMe();
    const rewards = me.rewards || { invited: 0, bonus_days: 7 };
    const invited = rewards.invited;
    const bonus = rewards.bonus_days;

    $('ref-link').textContent = me.ref_link || '—';
    $('ref-stats').innerHTML = `
      <div class="stat"><b>${invited}</b><small>Приглашено</small></div>
      <div class="stat"><b>${invited}</b><small>Подтверждено</small></div>
      <div class="stat"><b>${invited * bonus}</b><small>Бонусных дней</small></div>`;

    const saved = (me.events || []).filter((e) => e.kind === 'bonus');
    const hist = $('ref-history');
    hist.textContent = '';
    if (!saved.length) {
      hist.innerHTML = '<div class="empty">Начислений пока нет</div>';
    } else {
      saved.forEach((e) => {
        const row = document.createElement('div');
        row.className = 'event';
        row.innerHTML = `<svg class="ico"><use href="#i-gift"/></svg><div><b>${e.text}</b><small>${e.at}</small></div>`;
        hist.appendChild(row);
      });
    }

    $('partner-status').textContent = me.partner
      ? `Заявка: ${me.partner.platform} · ${me.partner.status === 'pending' ? 'на рассмотрении' : me.partner.status}`
      : 'Заявка не отправлена';
  }

  function onInvite() {
    const link = (state.me && state.me.ref_link) || '';
    openSheet(
      'Пригласить друга',
      `Друг покупает подписку по вашей ссылке — вы получаете <b>+${(state.me && state.me.rewards ? state.me.rewards.bonus_days : 7)} дней</b>.<br><br><code>${link}</code>`,
      [
        { label: 'Скопировать', onClick: async () => toast((await copy(link)) ? 'Ссылка скопирована' : 'Не удалось скопировать') },
        { label: 'Закрыть', onClick: closeSheet },
      ]
    );
  }

  function onPartner() {
    openForm(
      'OBSIDIAN PARTNERS',
      [
        { name: 'platform', label: 'Площадка', type: 'select', options: ['Twitch', 'Kick', 'YouTube', 'TikTok', 'Telegram', 'Instagram', 'Другое'] },
        { name: 'link', label: 'Ссылка на профиль или канал', placeholder: '@nick или https://…' },
        { name: 'audience', label: 'Размер аудитории', type: 'number', placeholder: 'Например 5000' },
        { name: 'contact', label: 'Контакт', placeholder: '@nick' },
        { name: 'comment', label: 'Комментарий', placeholder: 'Необязательно' },
      ],
      'Отправить заявку',
      async (v) => {
        if (!v.link || Number(v.audience) < 100) {
          sError();
          toast('Заполните ссылку и аудиторию');
          return;
        }
        if (!inTelegram) {
          closeSheet();
          sChime();
          toast('Демо: заявка не отправлена');
          return;
        }
        try {
          await api('/api/partner', {
            platform: v.platform,
            link: v.link,
            audience: Number(v.audience),
            comment: `${v.contact} · ${v.comment}`,
          });
          closeSheet();
          sChime();
          toast('Заявка отправлена — статус придёт в бот');
          load();
        } catch (e) {
          sError();
          toast('Проверьте ссылку и аудиторию');
        }
      }
    );
  }

  /* ── помощь ──────────────────────────────────────────── */
  async function onDiagnose() {
    const box = $('diag');
    box.hidden = false;
    box.innerHTML = '<div class="empty">Проверяю подписку, срок, устройства, панель и ссылку…</div>';
    sTick();

    if (!inTelegram) {
      box.innerHTML = '<div class="empty">Диагностика работает внутри Telegram.</div>';
      return;
    }

    let result;
    try {
      result = await api('/api/diagnostics');
    } catch (e) {
      sError();
      box.innerHTML = '<div class="empty">Не удалось получить результат. Попробуйте ещё раз.</div>';
      return;
    }

    box.innerHTML = result.checks.map((c) => `<div class="check ${c.status}">
      <svg class="ico"><use href="#${c.status === 'ok' ? 'i-check' : 'i-warn'}"/></svg>
      <div><b>${c.title}</b><span>${c.hint}</span>
      ${c.action ? `<button class="link" data-view="${c.action_view}">${c.action}</button>` : ''}</div>
    </div>`).join('');

    box.querySelectorAll('[data-view]').forEach((btn) => {
      btn.addEventListener('click', () => switchView(btn.dataset.view));
    });

    if (result.summary === 'ok') { sChime(); toast('Всё работает'); }
    else { sError(); toast(result.summary === 'fail' ? 'Найдена проблема' : 'Есть предупреждения'); }
  }

  function renderDevices() {
    const devices = (state.me && state.me.devices) || [];
    const box = $('devices');
    box.textContent = '';
    if (!devices.length) {
      box.innerHTML = '<div class="card empty">Устройств пока нет</div>';
      return;
    }
    devices.forEach((d) => {
      const row = document.createElement('div');
      row.className = 'device';
      row.innerHTML = `<svg class="ico"><use href="#i-phone"/></svg>
        <div class="device-main"><b>${d.name}</b><small>${d.platform} · с ${d.created}</small></div>`;
      const del = document.createElement('button');
      del.className = 'device-del';
      del.setAttribute('aria-label', 'Удалить устройство');
      del.innerHTML = '<svg class="ico"><use href="#i-warn"/></svg>';
      del.addEventListener('click', () => confirmDelete(d));
      row.appendChild(del);
      box.appendChild(row);
    });
  }

  function confirmDelete(device) {
    openSheet('Удалить устройство?', `<b>${device.name}</b><br>Слот освободится, устройство перестанет работать.`, [
      {
        label: 'Удалить',
        primary: true,
        onClick: async () => {
          try {
            state.me = await api('/api/devices/delete', { access_id: device.id });
            render();
            sChime();
            toast('Устройство удалено, слот свободен');
          } catch (e) {
            sError();
            toast('Не удалось удалить устройство');
          }
          closeSheet();
        },
      },
      { label: 'Отмена', onClick: closeSheet },
    ]);
  }

  function onTicket() {
    openForm(
      'Обращение в поддержку',
      [
        { name: 'category', label: 'Тема', type: 'select', options: ['Не работает VPN', 'Оплата', 'Happ', 'INCY', 'Устройства', 'Другое'] },
        { name: 'text', label: 'Опишите проблему', placeholder: 'Что случилось и на каком устройстве' },
      ],
      'Отправить',
      async (v) => {
        if ((v.text || '').trim().length < 5) {
          sError();
          toast('Опишите проблему подробнее');
          return;
        }
        if (!inTelegram) {
          closeSheet();
          sChime();
          toast('Демо: обращение не отправлено');
          return;
        }
        try {
          const t = await api('/api/ticket', { category: v.category, text: v.text });
          closeSheet();
          sChime();
          toast(`Обращение ${t.number} отправлено`);
          loadTickets();
        } catch (e) {
          sError();
          toast('Не удалось отправить обращение');
        }
      }
    );
  }

  function renderTickets() {
    const box = $('tickets');
    box.textContent = '';
    if (!state.tickets.length) {
      box.innerHTML = '<div class="empty">Обращений пока нет</div>';
      return;
    }
    state.tickets.forEach((t) => {
      const row = document.createElement('div');
      row.className = 'ticket';
      row.innerHTML = `<b>${t.number} · ${t.category}</b><small>${t.created} · ${t.status}</small>`;
      box.appendChild(row);
    });
  }

  function onHelpTopic(topic) {
    const topics = {
      happ: ['Happ', 'Установите Happ (App Store, Google Play, happ.su). Откройте ссылку подписки — Happ добавит её сам.'],
      incy: ['INCY', 'Установите INCY, скопируйте ссылку подписки из «Мой ключ» и добавьте её в приложение.'],
      iphone: ['iPhone', 'Откройте «Мой ключ» → скопируйте ссылку → вставьте в Happ или INCY → включите профиль.'],
      android: ['Android', 'Откройте «Мой ключ» → скопируйте ссылку → импортируйте в Happ или INCY → включите VPN.'],
      desktop: ['Windows и macOS', 'Установите Happ с happ.su, добавьте подписку по ссылке из «Мой ключ».'],
      connect: ['Не подключается', 'Нажмите «ПРОВЕРИТЬ VPN». Если проблема осталась — создайте обращение: поддержка ответит в боте.'],
    };
    const [title, text] = topics[topic] || ['Помощь', 'Выберите тему.'];
    openSheet(title, text, [{ label: 'Понятно', onClick: closeSheet }]);
  }

  function renderFaq() {
    const items = [
      ['Как продлить подписку', 'Раздел «Тарифы» → выберите срок и устройства → оплатите Stars.'],
      ['Как освободить слот', 'Раздел «Помощь» → «Устройства» → удалите ненужное устройство.'],
      ['Оплатил, а подписки нет', 'Создайте обращение: оператор сверит платёж и активирует подписку.'],
      ['Ключ не подключается', 'Проверьте, что ссылка добавлена в Happ или INCY, и включён профиль.'],
      ['Сколько устройств можно', `До ${state.maxDevices} устройств: каждое занимает слот подписки.`],
      ['Реферальная награда', `+${(state.me && state.me.rewards.bonus_days) || 7} дней за друга, один раз за друга.`],
    ];
    const box = $('faq');
    box.textContent = '';
    items.forEach(([q, a]) => {
      const d = document.createElement('details');
      d.className = 'acc-item';
      d.innerHTML = `<summary>${q}</summary><p>${a}</p>`;
      box.appendChild(d);
    });
  }

  /* ── навигация ──────────────────────────────────────── */
  function switchView(name) {
    const target = $(`view-${name}`);
    if (!target) return;
    document.querySelectorAll('.view').forEach((v) => v.classList.remove('is-active'));
    void target.offsetWidth;
    target.classList.add('is-active');
    document.querySelectorAll('.tab').forEach((t) => t.classList.toggle('is-active', t.dataset.tab === name));
    const tabbar = document.querySelector('.tabbar-frame');
    const tabIndex = [...document.querySelectorAll('.tab')].findIndex((t) => t.dataset.tab === name);
    if (tabbar && tabIndex >= 0) tabbar.style.setProperty('--tab-i', tabIndex);
    if (name === 'home') requestAnimationFrame(syncCrystals);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  /* ── тема: титан ⇄ светлый титан ────────────────────── */
  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('rv_theme', theme);
    const use = $('theme-use');
    if (use) use.setAttribute('href', theme === 'light' ? '#i-sun' : '#i-moon');
    const bg = theme === 'light' ? '#F1F3F5' : '#000000';
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', bg);
    if (tg) {
      try { tg.setHeaderColor(bg); tg.setBackgroundColor(bg); } catch (e) { /* старые клиенты */ }
    }
  }

  /* ── нежный клик: свет в точке касания ───────────────── */
  const TAPPABLE = '.btn-primary,.btn-secondary,.btn-mini,.status-action,.tile,.plan,.pick,.tab,.device,.list-row,.theme-btn,.sound-btn';

  function initTapGlow() {
    document.addEventListener(
      'pointerdown',
      (event) => {
        const el = event.target.closest(TAPPABLE);
        if (!el) return;
        const rect = el.getBoundingClientRect();
        const glow = document.createElement('span');
        glow.className = 'tap-glow';
        glow.style.left = `${event.clientX - rect.left}px`;
        glow.style.top = `${event.clientY - rect.top}px`;
        el.appendChild(glow);
        setTimeout(() => glow.remove(), 540);
      },
      { passive: true }
    );
  }

  function bind() {
    document.querySelectorAll('.tab').forEach((tab) => {
      tab.addEventListener('click', () => {
        sTick();
        switchView(tab.dataset.tab);
      });
    });
    document.querySelectorAll('[data-help]').forEach((el) => {
      el.addEventListener('click', () => {
        sTick();
        onHelpTopic(el.dataset.help);
      });
    });

    $('cta-key').addEventListener('click', () => {
      sTick();
      openSheet('Подключить устройство', 'Ключ и ссылка подписки появятся здесь после активации. Откройте раздел «Помощь», чтобы добавить его в Happ или INCY.', [
        { label: 'Понятно', onClick: closeSheet },
      ]);
    });
    $('cta-renew').addEventListener('click', () => switchView('plans'));
    $('cta-retry').addEventListener('click', () => { toast('Обновляю статус…'); load(); });
    $('cta-buy').addEventListener('click', onBuy);
    $('btn-invite').addEventListener('click', onInvite);
    $('btn-copy-ref').addEventListener('click', async () => {
      const link = (state.me && state.me.ref_link) || '';
      toast((await copy(link)) ? 'Ссылка скопирована' : 'Не удалось скопировать');
    });
    $('btn-partner').addEventListener('click', onPartner);
    $('btn-diagnose').addEventListener('click', onDiagnose);
    $('btn-ticket').addEventListener('click', onTicket);
    if ($('sound-btn')) $('sound-btn').addEventListener('click', toggleSound);
    $('sheet-close').addEventListener('click', closeSheet);
    $('sheet').addEventListener('click', (e) => { if (e.target === $('sheet')) closeSheet(); });
  }

  function boot() {
    if (tg) {
      tg.ready();
      tg.expand();
      try {
        tg.setHeaderColor('#000000');
        tg.setBackgroundColor('#000000');
        tg.disableVerticalSwipes && tg.disableVerticalSwipes();
      } catch (e) { /* старые клиенты */ }
    }

    if ($('sound-use')) $('sound-use').setAttribute('href', state.sound ? '#i-sound-on' : '#i-sound-off');

    const u = tg && tg.initDataUnsafe && tg.initDataUnsafe.user;
    if (u && u.first_name) $('welcome-name').textContent = u.first_name.trim();

    // ссылка из поста канала: ?startapp=tariffs сразу открывает тарифы
    const startParam = String((tg && tg.initDataUnsafe && tg.initDataUnsafe.start_param) || '').toLowerCase();
    if (startParam === 'tariffs' || startParam === 'buy' || startParam === 'plans') switchView('plans');

    // заставка OBSIDIAN: титановый орёл и платиновое имя — около пяти секунд
    // Порыв — звук самой заставки: он звучит один раз и не зависит от кнопки звука.
    // Если браузер не даёт звук без касания, порыв прозвучит на первом касании.
    const intro = $('intro');
    if (intro) {
      let played = false;
      const gust = () => {
        if (played || !document.getElementById('intro')) return;
        const ctx = audioCtx();
        if (!ctx) return;
        if (ctx.state !== 'running') {
          ctx.resume()
            .then(() => {
              if (played || !document.getElementById('intro')) return;
              played = true;
              sWind();
            })
            .catch(() => {});
          return;
        }
        played = true;
        sWind();
      };
      setTimeout(gust, 700);
      document.addEventListener('pointerdown', gust, { once: true });
      setTimeout(() => intro.remove(), 5400);
    }

    if ($('sound-btn')) $('sound-btn').setAttribute('aria-pressed', String(state.sound));
    applyTheme('dark');
    const header = document.querySelector('.app-header');
    const updateHeader = () => header.classList.toggle('is-scrolled', window.scrollY > 0);
    window.addEventListener('scroll', updateHeader, { passive: true });
    updateHeader();
    initTapGlow();

    try {
      bind();
      load();
    } catch (error) {
      /* видно на экране, а не только в консоли: так проще понять, почему пусто */
      document.body.insertAdjacentHTML(
        'beforeend',
        `<div style="position:fixed;left:12px;right:12px;bottom:90px;z-index:99;
          padding:12px 14px;border-radius:12px;background:#1a1010;border:1px solid #ff7d7d55;
          color:#ffb3b3;font:12px/1.5 -apple-system;white-space:pre-wrap">
          Ошибка запуска: ${String((error && error.message) || error)}
        </div>`
      );
    }
  }

  window.addEventListener('error', (event) => {
    if (document.getElementById('boot-error')) return;
    const box = document.createElement('div');
    box.id = 'boot-error';
    box.style.cssText =
      'position:fixed;left:12px;right:12px;bottom:90px;z-index:99;padding:12px 14px;' +
      'border-radius:12px;background:#1a1010;border:1px solid #ff7d7d55;color:#ffb3b3;' +
      'font:12px/1.5 -apple-system;white-space:pre-wrap';
    box.textContent = `Ошибка: ${event.message} (${event.filename}:${event.lineno})`;
    document.body.appendChild(box);
  });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
