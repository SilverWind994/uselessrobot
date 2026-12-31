(() => {
  'use strict';

  const $ = (s) => document.querySelector(s);
  const packWrap = $('#packWrap');
  const pack = $('#pack');
  const cardsEl = $('#cards');
  const hintEl = $('#hint');
  const actionsEl = $('#actions');
  const btnAll = $('#btn-all');
  const btnAgain = $('#btn-again');
  const summaryEl = $('#summary');
  const counterEl = $('#counter');
  const soundBtn = $('#btn-sound');
  const flashEl = $('#flash');
  const starsEl = $('#stars');
  const canvas = $('#fx');
  const ctx = canvas.getContext('2d');
  const tplCard = $('#tpl-card');
  const tplPack = $('#tpl-pack');

  // ==================== 卡池数据 ====================
  const ORDER = ['common', 'fine', 'rare', 'epic', 'legendary', 'mythic', 'eternal', 'genesis'];
  // 八档稀有度：N / R / SR / SSR / UR / SP / EX / MAX
  const RARITY = {
    common: { label: 'N', stars: 1, weight: 60, color: '#b0bccb', glow: '#94a3b8' },
    fine: { label: 'R', stars: 2, weight: 24, color: '#6ee7a8', glow: '#34d399' },
    rare: { label: 'SR', stars: 3, weight: 14, color: '#5cc8ff', glow: '#38bdf8' },
    epic: { label: 'SSR', stars: 4, weight: 1, color: '#b197fc', glow: '#8b5cf6' },
    legendary: { label: 'UR', stars: 5, weight: 0.65, color: '#ffb347', glow: '#fb923c' },
    mythic: { label: 'SP', stars: 6, weight: 0.27, color: '#ff6b7a', glow: '#f43f5e' },
    eternal: { label: 'EX', stars: 7, weight: 0.079, color: '#ffe066', glow: '#facc15' },
    genesis: { label: 'MAX', stars: 8, weight: 0.001, color: '#f0abfc', glow: '#e879f9' },
  };

  const ICONS = {
    paw: '<svg viewBox="0 0 100 100"><circle cx="22" cy="36" r="10"/><circle cx="40" cy="20" r="10"/><circle cx="62" cy="20" r="10"/><circle cx="80" cy="36" r="10"/><path d="M50 42c-16 0-30 12-30 26 0 9 8 14 16 14 6 0 9-3 14-3s8 3 14 3c8 0 16-5 16-14 0-14-14-26-30-26z"/></svg>',
    star: '<svg viewBox="0 0 100 100"><path d="M50 7l12 28 30 3-23 20 7 30-26-16-26 16 7-30L8 38l30-3z"/></svg>',
    moon: '<svg viewBox="0 0 100 100"><path d="M63 9a43 43 0 1 0 27 73A37 37 0 1 1 63 9z"/><circle cx="72" cy="28" r="4"/><circle cx="84" cy="48" r="3"/></svg>',
    crown: '<svg viewBox="0 0 100 100"><path d="M14 74L8 26l25 19L50 14l17 31 25-19-6 48z"/><rect x="16" y="80" width="68" height="8" rx="4"/></svg>',
    bolt: '<svg viewBox="0 0 100 100"><path d="M58 6L18 56h26l-6 38 44-54H56z"/></svg>',
    flame: '<svg viewBox="0 0 100 100"><path d="M52 6c4 20 26 28 26 54 0 20-14 34-30 34S18 80 18 60c0-14 8-22 15-30 2 9 6 13 10 15-2-14 4-28 9-39z"/><path d="M50 54c6 9 12 13 12 23 0 9-6 15-13 15s-13-6-13-15c0-8 6-13 14-23z" fill="#fff" opacity=".55"/></svg>',
  };

  const STAT_NAMES = ['力', '敏', '体', '智', '技', '运'];
  // 六维取值范围（按稀有度），仅用于演示
  const STAT_RANGE = {
    common: [40, 58],
    fine: [48, 66],
    rare: [56, 73],
    epic: [63, 80],
    legendary: [70, 86],
    mythic: [77, 91],
    eternal: [83, 95],
    genesis: [88, 99],
  };

  const POOL = {
    common: [
      { name: '星尘喵', source: '星尘物语', icon: 'paw' },
      { name: '流星喵', source: '夜空物语', icon: 'star' },
      { name: '月光喵', source: '月影童话', icon: 'moon' },
      { name: '微风喵', source: '风之物语', icon: 'paw' },
    ],
    fine: [
      { name: '露珠喵', source: '微风物语', icon: 'paw' },
      { name: '萤火喵', source: '夏夜物语', icon: 'star' },
      { name: '云朵喵', source: '天空物语', icon: 'moon' },
      { name: '星芽喵', source: '萌芽物语', icon: 'flame' },
    ],
    rare: [
      { name: '极光喵', source: '极光传说', icon: 'bolt' },
      { name: '银河喵', source: '银河纪元', icon: 'star' },
      { name: '彗星喵', source: '彗星物语', icon: 'moon' },
      { name: '潮汐喵', source: '潮汐之歌', icon: 'paw' },
    ],
    epic: [
      { name: '日冕喵', source: '日冕战记', icon: 'flame' },
      { name: '星环喵', source: '星环幻想', icon: 'star' },
      { name: '暗夜喵', source: '暗夜编年史', icon: 'moon' },
      { name: '王冠喵', source: '王冠物语', icon: 'crown' },
    ],
    legendary: [
      { name: '创世星喵', source: '创世神话', icon: 'crown' },
      { name: '永恒喵', source: '永恒时空', icon: 'flame' },
      { name: '宇宙喵', source: '宇宙尽头', icon: 'star' },
    ],
    mythic: [
      { name: '灭世喵', source: '终焉战记', icon: 'flame' },
      { name: '虚空喵', source: '虚空编年史', icon: 'moon' },
      { name: '焚天喵', source: '焚天战记', icon: 'flame' },
      { name: '龙皇喵', source: '龙皇传说', icon: 'crown' },
    ],
    eternal: [
      { name: '时空喵', source: '时空轮回', icon: 'star' },
      { name: '宿命喵', source: '宿命之轮', icon: 'moon' },
      { name: '光年喵', source: '光年之外', icon: 'bolt' },
    ],
    genesis: [
      { name: '起源喵', source: '万物起源', icon: 'crown' },
      { name: '混沌喵', source: '混沌之初', icon: 'flame' },
      { name: '终焉喵', source: '终焉之章', icon: 'star' },
    ],
  };

  // ==================== 粒子特效（Canvas） ====================
  let dpr = 1;
  let vw = 0;
  let vh = 0;
  let parts = [];
  let raf = 0;

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    vw = window.innerWidth;
    vh = window.innerHeight;
    canvas.width = vw * dpr;
    canvas.height = vh * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function spawn(n, opts) {
    const {
      x, y, colors, speed = [2, 8], gravity = 0.14, size = [2, 5],
      life = [0.5, 1.1], shape = 'circle', angle = null,
      spread = Math.PI * 2, drag = 0.99, jitter = 0,
    } = opts;
    for (let i = 0; i < n; i++) {
      const a = angle === null ? Math.random() * Math.PI * 2 : angle + (Math.random() - 0.5) * spread;
      const sp = speed[0] + Math.random() * (speed[1] - speed[0]);
      const l = life[0] + Math.random() * (life[1] - life[0]);
      parts.push({
        x: x + (Math.random() - 0.5) * jitter,
        y: y + (Math.random() - 0.5) * jitter,
        vx: Math.cos(a) * sp,
        vy: Math.sin(a) * sp,
        g: gravity,
        drag,
        size: size[0] + Math.random() * (size[1] - size[0]),
        life: l,
        max: l,
        color: colors[(Math.random() * colors.length) | 0],
        shape,
        rot: Math.random() * Math.PI * 2,
        vr: (Math.random() - 0.5) * 0.3,
      });
    }
    if (!raf) raf = requestAnimationFrame(tick);
  }

  function tick() {
    raf = 0;
    ctx.clearRect(0, 0, vw, vh);
    for (let i = parts.length - 1; i >= 0; i--) {
      const p = parts[i];
      p.life -= 1 / 60;
      if (p.life <= 0) {
        parts.splice(i, 1);
        continue;
      }
      p.vx *= p.drag;
      p.vy = p.vy * p.drag + p.g;
      p.x += p.vx;
      p.y += p.vy;
      p.rot += p.vr;
      ctx.globalAlpha = Math.min(1, (p.life / p.max) * 1.6);
      ctx.fillStyle = p.color;
      if (p.shape === 'rect') {
        ctx.save();
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rot);
        ctx.fillRect(-p.size, -p.size * 1.8, p.size * 2, p.size * 3.6);
        ctx.restore();
      } else {
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.globalAlpha = 1;
    if (parts.length) raf = requestAnimationFrame(tick);
    else ctx.clearRect(0, 0, vw, vh);
  }

  // ==================== 音效（WebAudio 合成，零素材） ====================
  const Sfx = (() => {
    let ac = null;
    let on = true;
    const get = () => {
      if (!ac) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return null;
        ac = new AC();
      }
      if (ac.state === 'suspended') ac.resume();
      return ac;
    };
    function tone(freq, dur, { type = 'sine', vol = 0.14, delay = 0, slide = 0 } = {}) {
      const c = get();
      if (!c || !on) return;
      const t = c.currentTime + delay;
      const o = c.createOscillator();
      const g = c.createGain();
      o.type = type;
      o.frequency.setValueAtTime(freq, t);
      if (slide) o.frequency.exponentialRampToValueAtTime(Math.max(30, slide), t + dur);
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(vol, t + 0.015);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      o.connect(g).connect(c.destination);
      o.start(t);
      o.stop(t + dur + 0.02);
    }
    function noise(dur, { vol = 0.12, delay = 0, freq = 1200, q = 0.8, sweep = 0 } = {}) {
      const c = get();
      if (!c || !on) return;
      const t = c.currentTime + delay;
      const len = Math.floor(c.sampleRate * dur);
      const buf = c.createBuffer(1, len, c.sampleRate);
      const d = buf.getChannelData(0);
      for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
      const src = c.createBufferSource();
      src.buffer = buf;
      const f = c.createBiquadFilter();
      f.type = 'bandpass';
      f.frequency.setValueAtTime(freq, t);
      f.Q.value = q;
      if (sweep) f.frequency.exponentialRampToValueAtTime(sweep, t + dur);
      const g = c.createGain();
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(vol, t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      src.connect(f).connect(g).connect(c.destination);
      src.start(t);
      src.stop(t + dur);
    }
    return {
      toggle() {
        on = !on;
        if (on) get();
        return on;
      },
      rustle() {
        noise(0.45, { vol: 0.1, freq: 1800, q: 0.6 });
      },
      tear() {
        noise(0.35, { vol: 0.22, freq: 2600, q: 0.5, sweep: 500 });
        tone(180, 0.3, { type: 'sawtooth', vol: 0.06, slide: 70 });
      },
      deal(i = 0) {
        tone(420 + i * 45, 0.12, { type: 'triangle', vol: 0.05 });
      },
      flip(idx = 0) {
        if (idx <= 1) {
          tone(idx === 0 ? 460 : 520, 0.12, { type: 'triangle', vol: 0.1 });
        } else if (idx === 2) {
          tone(520, 0.14, { type: 'triangle', vol: 0.1 });
          tone(780, 0.2, { type: 'triangle', vol: 0.09, delay: 0.07 });
        } else if (idx <= 4) {
          [523, 659, 784, 1047].forEach((f, i) => tone(f, 0.26, { type: 'triangle', vol: 0.1, delay: i * 0.07 }));
          noise(0.4, { vol: 0.07, freq: 3200, q: 1, delay: 0.05 });
        } else {
          [523, 659, 784, 1047, 1319].forEach((f, i) => tone(f, 0.5, { type: 'triangle', vol: 0.11, delay: i * 0.075 }));
          [261.6, 329.6, 392].forEach((f) => tone(f, 1.1, { type: 'sawtooth', vol: 0.04, delay: 0.38 }));
          noise(1.0, { vol: 0.1, freq: 5200, q: 0.7, delay: 0.05, sweep: 1400 });
        }
      },
    };
  })();

  // ==================== 状态与工具 ====================
  let state = 'idle'; // idle | opening | reveal | done
  let opened = 0;
  let flippingAll = false;
  let slots = [];
  let timers = [];

  const later = (fn, ms) => {
    const id = setTimeout(fn, ms);
    timers.push(id);
    return id;
  };
  const clearTimers = () => {
    timers.forEach(clearTimeout);
    timers = [];
  };
  const setHint = (text) => { hintEl.textContent = text; };

  function buildStars() {
    const frag = document.createDocumentFragment();
    for (let i = 0; i < 80; i++) {
      const s = document.createElement('span');
      s.className = 'star';
      const size = 1 + Math.random() * 2;
      s.style.cssText =
        `left:${(Math.random() * 100).toFixed(2)}%;top:${(Math.random() * 100).toFixed(2)}%;` +
        `width:${size.toFixed(1)}px;height:${size.toFixed(1)}px;` +
        `animation-delay:${(Math.random() * 2.6).toFixed(2)}s;animation-duration:${(1.8 + Math.random() * 2.4).toFixed(2)}s`;
      frag.appendChild(s);
    }
    starsEl.appendChild(frag);
  }

  function mountPack() {
    const art = tplPack.content.firstElementChild;
    pack.querySelector('.p-top').appendChild(art.cloneNode(true));
    pack.querySelector('.p-bottom').appendChild(art.cloneNode(true));
  }

  function flash(strong, ms) {
    flashEl.className = 'flash' + (strong ? ' strong' : '');
    void flashEl.offsetWidth;
    flashEl.classList.add('on');
    later(() => { flashEl.className = 'flash'; }, ms);
  }

  function shake(strong, ms) {
    document.body.classList.remove('shake', 'shake-strong');
    void document.body.offsetWidth;
    document.body.classList.add(strong ? 'shake-strong' : 'shake');
    later(() => document.body.classList.remove('shake', 'shake-strong'), ms);
  }

  // ==================== 抽卡与发牌 ====================
  function pickRarity() {
    const total = ORDER.reduce((sum, k) => sum + RARITY[k].weight, 0);
    let r = Math.random() * total;
    for (const k of ORDER) {
      r -= RARITY[k].weight;
      if (r <= 0) return k;
    }
    return 'common';
  }

  function drawCards(n = 5) {
    const list = [];
    for (let i = 0; i < n; i++) {
      const r = pickRarity();
      const pool = POOL[r];
      const used = new Set(list.map((c) => c.name));
      const pick = pool.find((p) => !used.has(p.name)) || pool[(Math.random() * pool.length) | 0];
      const [lo, hi] = STAT_RANGE[r];
      const stats = Array.from({ length: 6 }, () => lo + Math.floor(Math.random() * (hi - lo + 1)));
      const total = Math.round((stats.reduce((a, b) => a + b, 0) / 6) * 10) / 10;
      list.push({ rarity: r, name: pick.name, source: pick.source, icon: pick.icon, stats, total });
    }
    // 从左到右由低到高，翻开更有节奏
    list.sort((a, b) => ORDER.indexOf(a.rarity) - ORDER.indexOf(b.rarity));
    return list;
  }

  function buildRadar(stats) {
    const cx = 64;
    const cy = 47;
    const R = 31;
    const ang = (i) => ((-90 + i * 60) * Math.PI) / 180;
    const pt = (r, i) => `${(cx + r * Math.cos(ang(i))).toFixed(1)},${(cy + r * Math.sin(ang(i))).toFixed(1)}`;
    const ring = (r) => Array.from({ length: 6 }, (_, i) => pt(r, i)).join(' ');
    const rings = [0.25, 0.5, 0.75, 1]
      .map((k) => `<polygon class="radar-grid${k === 1 ? ' outer' : ''}" points="${ring(R * k)}"/>`)
      .join('');
    const axes = Array.from({ length: 6 }, (_, i) =>
      `<line class="radar-axis" x1="${cx}" y1="${cy}" x2="${pt(R, i).split(',')[0]}" y2="${pt(R, i).split(',')[1]}"/>`
    ).join('');
    const shape = stats
      .map((v, i) => pt((R * Math.max(0, Math.min(100, v))) / 100, i))
      .join(' ');
    const dots = stats
      .map((v, i) => {
        const [x, y] = pt((R * Math.max(0, Math.min(100, v))) / 100, i).split(',');
        return `<circle class="radar-dot" cx="${x}" cy="${y}" r="1.5"/>`;
      })
      .join('');
    const labels = STAT_NAMES
      .map((name, i) => {
        const a = ang(i);
        const lx = cx + 43 * Math.cos(a);
        const ly = cy + 43 * Math.sin(a);
        const anchor = Math.abs(Math.cos(a)) < 0.1 ? 'middle' : Math.cos(a) > 0 ? 'start' : 'end';
        const dy = i === 3 ? '0.7em' : '0.35em';
        return `<text class="radar-label" x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="${anchor}" dy="${dy}">` +
          `${name}<tspan class="radar-val" dx="1.5">${stats[i]}</tspan></text>`;
      })
      .join('');
    return `<svg viewBox="0 0 128 98" aria-hidden="true">${rings}${axes}` +
      `<polygon class="radar-shape" points="${shape}"/>${dots}${labels}</svg>`;
  }

  function layoutCards() {
    const n = slots.length;
    if (!n) return;
    const wide = Math.min(window.innerWidth - 24, 1400);
    const heightCap = (window.innerHeight * 0.5) / 1.42;
    const cw = Math.max(96, Math.min(300, wide / 4.65, heightCap));
    const ch = cw * 1.42;
    cardsEl.style.setProperty('--cw', cw.toFixed(1) + 'px');
    cardsEl.style.setProperty('--ch', ch.toFixed(1) + 'px');
    // 扇形间距：尽量少遮挡卡面，窄屏时自动收紧（5 张时最外侧偏移 2 倍间距）
    const maxStep = (wide / 2 - 0.657 * cw) / 2;
    const step = Math.max(cw * 0.55, Math.min(cw * 0.82, maxStep));
    slots.forEach((s, i) => {
      const k = i - (n - 1) / 2;
      s.el.style.setProperty('--tx', (k * step).toFixed(1) + 'px');
      s.el.style.setProperty('--ty', (Math.abs(k) * 16).toFixed(1) + 'px');
      s.el.style.setProperty('--rot', (k * 7).toFixed(1) + 'deg');
    });
  }

  function updateActions() {
    const inReveal = state === 'reveal';
    const allFlipped = slots.length > 0 && slots.every((s) => s.flipped);
    actionsEl.classList.toggle('hidden', state === 'idle' || state === 'opening');
    btnAll.classList.toggle('hidden', !inReveal || allFlipped || flippingAll);
    btnAgain.classList.toggle('hidden', state === 'idle' || state === 'opening');
    const primary = state === 'done' || (inReveal && allFlipped);
    btnAgain.classList.toggle('btn-primary', primary);
    btnAgain.classList.toggle('btn-ghost', !primary);
  }

  function dealCards() {
    state = 'reveal';
    const drawn = drawCards(5);
    slots = drawn.map((card, i) => {
      const el = tplCard.content.firstElementChild.cloneNode(true);
      const r = RARITY[card.rarity];
      el.dataset.rarity = card.rarity;
      el.querySelector('.front-rarity').textContent = `${r.label} ${'★'.repeat(r.stars)}`;
      el.querySelector('.front-art').innerHTML = ICONS[card.icon];
      el.querySelector('.front-name').textContent = card.name;
      el.querySelector('.front-source').textContent = `《${card.source}》`;
      el.querySelector('.front-radar').innerHTML = buildRadar(card.stats);
      el.querySelector('.front-total b').textContent = card.total.toFixed(1);
      el.style.setProperty('--delay', (i * 85) + 'ms');
      cardsEl.appendChild(el);
      return { el, card, flipped: false };
    });
    layoutCards();
    requestAnimationFrame(() => requestAnimationFrame(() => {
      slots.forEach((s, i) => {
        s.el.classList.add('dealt');
        later(() => Sfx.deal(i), 120 + i * 85);
      });
    }));
    setHint('点击卡牌翻开 · 共 5 张');
    hintEl.classList.remove('hidden');
    hintEl.classList.add('above');
    updateActions();
  }

  // ==================== 开包流程 ====================
  function burstTear() {
    const rect = packWrap.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height * 0.3;
    spawn(70, {
      x: cx, y: cy, jitter: 60,
      colors: ['#ffffff', '#ffd166', '#c4b5fd', '#7dd3fc', '#ff9ec4'],
      speed: [3, 12], gravity: 0.1, size: [1.5, 4.5], life: [0.5, 1.2],
    });
    spawn(36, {
      x: cx, y: cy, jitter: 20,
      colors: ['#ffd166', '#ffffff', '#ff9ec4', '#a78bfa'],
      speed: [5, 14], gravity: 0.22, size: [3, 5.5], life: [0.7, 1.4],
      shape: 'rect', angle: -Math.PI / 2, spread: 1.6,
    });
  }

  function burstFlip(x, y, rarity) {
    const r = RARITY[rarity];
    const idx = ORDER.indexOf(rarity);
    const count = [14, 20, 28, 42, 58, 76, 92, 110][idx] || 30;
    spawn(count, {
      x, y, jitter: 36,
      colors: [r.color, r.glow, '#ffffff'],
      speed: idx <= 1 ? [1, 4] : [2, 9],
      gravity: 0.1, size: [1.5, 4], life: [0.45, 1.0],
    });
    if (idx >= 3) {
      spawn([0, 0, 0, 22, 34, 46, 58, 70][idx] || 30, {
        x, y, jitter: 20,
        colors: [r.color, '#ffffff', r.glow],
        speed: [4, 13], gravity: 0.25, size: [2.5, 5], life: [0.8, 1.5],
        shape: 'rect',
      });
    }
  }

  function legendaryRain(count = 60) {
    for (let i = 0; i < count; i++) {
      later(() => spawn(1, {
        x: Math.random() * vw, y: -10,
        colors: ['#ffe066', '#ff6b9d', '#7dd3fc', '#ffffff', '#a78bfa'],
        speed: [1.5, 5], gravity: 0.08, size: [2.5, 5.5], life: [1.4, 2.4],
        shape: 'rect', angle: Math.PI / 2, spread: 0.9,
      }), i * 18);
    }
  }

  function openPack() {
    if (state !== 'idle') return;
    state = 'opening';
    opened += 1;
    counterEl.textContent = opened;
    Sfx.rustle();
    hintEl.classList.add('hidden');
    updateActions();
    pack.classList.add('opening');

    later(() => {
      Sfx.tear();
      pack.classList.add('torn');
      burstTear();
      flash(false, 520);
      shake(false, 500);
    }, 540);

    later(() => {
      packWrap.classList.add('gone');
      dealCards();
    }, 920);

    later(updateActions, 1300);
  }

  function flipCard(s) {
    if (!s || s.flipped || state !== 'reveal') return;
    s.flipped = true;
    s.el.classList.add('flipped');
    const rarity = s.card.rarity;
    const idx = ORDER.indexOf(rarity);
    Sfx.flip(idx);

    const rect = s.el.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    later(() => burstFlip(cx, cy, rarity), 230);

    if (idx >= 5) {
      flash(idx >= 6, 950);
      shake(true, idx >= 6 ? 750 : 650);
      later(() => legendaryRain(idx === 7 ? 90 : idx === 6 ? 68 : 46), 120);
    } else if (idx >= 4) {
      shake(false, 480);
    }

    if (slots.every((x) => x.flipped)) {
      later(finish, idx >= 5 ? 1500 : 950);
    }
    updateActions();
  }

  function finish() {
    if (state !== 'reveal') return;
    state = 'done';
    hintEl.classList.add('hidden');
    renderSummary();
    updateActions();
  }

  function renderSummary() {
    const counts = {};
    slots.forEach((s) => {
      counts[s.card.rarity] = (counts[s.card.rarity] || 0) + 1;
    });
    summaryEl.innerHTML = '';
    for (let i = ORDER.length - 1; i >= 0; i--) {
      const k = ORDER[i];
      if (!counts[k]) continue;
      const chip = document.createElement('div');
      chip.className = 'sum-chip';
      chip.style.color = RARITY[k].color;
      chip.style.borderColor = RARITY[k].color;
      chip.textContent = `${RARITY[k].label} × ${counts[k]}`;
      summaryEl.appendChild(chip);
    }
    summaryEl.classList.add('show');
  }

  function flipAll() {
    if (state !== 'reveal' || flippingAll) return;
    flippingAll = true;
    updateActions();
    const pending = slots.filter((s) => !s.flipped);
    pending.forEach((s, i) => later(() => flipCard(s), i * 190));
    later(() => {
      flippingAll = false;
      updateActions();
    }, pending.length * 190 + 60);
  }

  function reset() {
    clearTimers();
    state = 'idle';
    flippingAll = false;
    slots = [];
    cardsEl.innerHTML = '';
    parts = [];
    ctx.clearRect(0, 0, vw, vh);
    summaryEl.innerHTML = '';
    summaryEl.classList.remove('show');
    flashEl.className = 'flash';
    document.body.classList.remove('shake', 'shake-strong');
    pack.classList.remove('opening', 'torn');
    packWrap.classList.remove('gone');
    void pack.offsetWidth;
    setHint('点击卡包撕开');
    hintEl.classList.remove('hidden', 'above');
    updateActions();
  }

  // ==================== 初始化 ====================
  function init() {
    buildStars();
    mountPack();
    resize();
    reset();

    packWrap.addEventListener('click', openPack);
    cardsEl.addEventListener('click', (e) => {
      const el = e.target.closest('.card-slot');
      if (!el) return;
      flipCard(slots.find((s) => s.el === el));
    });
    btnAll.addEventListener('click', (e) => {
      e.stopPropagation();
      flipAll();
    });
    btnAgain.addEventListener('click', (e) => {
      e.stopPropagation();
      reset();
    });
    soundBtn.addEventListener('click', () => {
      const on = Sfx.toggle();
      soundBtn.classList.toggle('off', !on);
      soundBtn.title = on ? '音效开关' : '音效已关闭';
    });
    window.addEventListener('resize', () => {
      resize();
      layoutCards();
    });
  }

  init();
})();
