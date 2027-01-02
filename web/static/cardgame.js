/* 卡牌抽卡小游戏：抽卡 / 开包 / 商店 / 仓库（数据全部存在本机 localStorage） */
(() => {
  'use strict';

  const POOL_BASE = '/static/pack/';
  const LS_PREFIX = 'lineCatCardGame_v1:';

  // 六档稀有度：普通 / 稀有 / 史诗 / 辉煌 / 传说 / 璀璨
  const RARITY = {
    普通: { key: 'common', label: '普通', stars: 1, weight: 70, yarn: 1 },
    稀有: { key: 'fine', label: '稀有', stars: 2, weight: 28.889, yarn: 2 },
    史诗: { key: 'rare', label: '史诗', stars: 3, weight: 1, yarn: 4 },
    辉煌: { key: 'epic', label: '辉煌', stars: 4, weight: 0.1, yarn: 8 },
    传说: { key: 'legendary', label: '传说', stars: 5, weight: 0.01, yarn: 16 },
    璀璨: { key: 'mythic', label: '璀璨', stars: 6, weight: 0.001, yarn: 32 },
  };
  const RARITY_ORDER = ['普通', '稀有', '史诗', '辉煌', '传说', '璀璨'];
  const RARITY_KEYS = ['common', 'fine', 'rare', 'epic', 'legendary', 'mythic'];
  const RAR_COLOR = {
    common: '#b0bccb', fine: '#5cc8ff', rare: '#b197fc',
    epic: '#ffb347', legendary: '#ffe066', mythic: '#f0abfc',
  };

  const PACKS = {
    normal: { id: 'normal', name: '普通卡包', icon: '📦', count: 1, price: 120, free: 5 * 60 * 1000, min: '', desc: '开出 1 张卡牌' },
    big: { id: 'big', name: '大卡包', icon: '🎁', count: 3, price: 300, free: 15 * 60 * 1000, min: '', desc: '一次开出 3 张卡牌' },
    rare: { id: 'rare', name: '稀有卡包', icon: '💠', count: 1, price: 300, free: 15 * 60 * 1000, min: '稀有', desc: '开出 1 张稀有及以上的卡牌' },
  };
  const PACK_ORDER = ['normal', 'big', 'rare'];
  // 同一类免费卡包最多能攒几个（没领就一直停在这个数量上）
  const FREE_CAP = 3;

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = (n) => Number(n || 0).toLocaleString('zh-CN');
  // 没有出自任何作品的卡（比如主播本人）就别显示空书名号
  const srcText = (s) => (s ? `《${esc(s)}》` : '暂无作品');

  // ==================== 本地存档 + 服务器存档 ====================
  // 登录玩家：存档存服务器（按 QQ），本地保留一份镜像；游客：只存本地 localStorage
  let ownerKey = 'guest';
  let S = null;
  let localRev = 0;
  const serverSync = {
    enabled: false, key: '', ready: false, loading: false,
    dirty: false, timer: null, inflight: false, again: false,
    needsReload: false,
  };

  function lsKey(k) { return LS_PREFIX + (k || ownerKey); }
  function metaKey(k) { return lsKey(k) + ':meta'; }
  function isLoggedOwner(k) { return /^qq\d+$/.test(k || ownerKey); }

  function hasLocalSave(k) {
    try { return localStorage.getItem(lsKey(k)) != null; } catch (e) { return false; }
  }

  function readMeta(k) {
    try { return JSON.parse(localStorage.getItem(metaKey(k)) || 'null') || {}; } catch (e) { return {}; }
  }

  function writeMeta(obj, k) {
    try { localStorage.setItem(metaKey(k), JSON.stringify(obj)); } catch (e) { /* ignore */ }
  }

  function defState() {
    const now = Date.now();
    return {
      v: 1,
      yarn: 0,
      packs: { normal: 0, big: 0, rare: 0 },
      // 计时起点：普通卡包先送 1 个可领的，方便刚进游戏就能开一包
      free: { normal: now - PACKS.normal.free, big: now, rare: now },
      owned: {},
      history: [],
      feedback: [],
    };
  }

  function normalizeState(raw) {
    const base = defState();
    if (!raw || typeof raw !== 'object') return base;
    const st = Object.assign(base, raw);
    st.packs = Object.assign({ normal: 0, big: 0, rare: 0 }, raw.packs || {});
    st.free = Object.assign({ normal: Date.now(), big: Date.now(), rare: Date.now() }, raw.free || {});
    st.owned = raw.owned && typeof raw.owned === 'object' ? raw.owned : {};
    st.history = Array.isArray(raw.history) ? raw.history.slice(0, 20) : [];
    st.feedback = Array.isArray(raw.feedback) ? raw.feedback.slice(0, 60) : [];
    st.yarn = Number(st.yarn) || 0;
    return st;
  }

  function load(k) {
    let raw = null;
    try { raw = JSON.parse(localStorage.getItem(lsKey(k)) || 'null'); } catch (e) { raw = null; }
    return normalizeState(raw);
  }

  function writeLocal(st, k) {
    try { localStorage.setItem(lsKey(k), JSON.stringify(st)); } catch (e) { /* 空间满了就算了 */ }
  }

  function save() {
    localRev++;
    writeLocal(S);
    if (serverSync.enabled && serverSync.key === ownerKey) {
      serverSync.dirty = true;
      const meta = readMeta(ownerKey);
      meta.dirty = 1;
      writeMeta(meta, ownerKey);
      if (serverSync.ready) schedulePush();
    }
  }

  // 合并本地存档和服务器存档：收藏取并集，历史/反馈去重合并
  // addResources=true（本地从未同步过，属于老存档迁移）时毛线球和卡包相加，否则取较大值防重复
  function mergeStates(localRaw, serverRaw, addResources) {
    const a = normalizeState(localRaw);
    const b = normalizeState(serverRaw);
    const out = defState();
    out.yarn = addResources ? (a.yarn + b.yarn) : Math.max(a.yarn, b.yarn);
    PACK_ORDER.forEach((t) => {
      out.packs[t] = addResources ? (a.packs[t] + b.packs[t]) : Math.max(a.packs[t], b.packs[t]);
      const anchors = [Number(a.free[t]) || 0, Number(b.free[t]) || 0].filter((v) => v > 0);
      out.free[t] = anchors.length ? Math.min(...anchors) : Date.now();
    });
    out.owned = Object.assign({}, b.owned, a.owned);
    const seenH = new Set();
    out.history = [];
    [...a.history, ...b.history].forEach((h) => {
      const key = JSON.stringify(h);
      if (!seenH.has(key)) { seenH.add(key); out.history.push(h); }
    });
    out.history.sort((x, y) => (Number(y.t) || 0) - (Number(x.t) || 0));
    out.history = out.history.slice(0, 20);
    const seenF = new Set();
    out.feedback = [];
    [...b.feedback, ...a.feedback].forEach((f) => {
      const key = JSON.stringify(f);
      if (!seenF.has(key)) { seenF.add(key); out.feedback.push(f); }
    });
    out.feedback = out.feedback.slice(-60);
    return out;
  }

  async function fetchServerState() {
    const resp = await fetch('/api/cardgame/state', { cache: 'no-store' });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || !data.ok) throw new Error(data.msg || ('HTTP ' + resp.status));
    return data;
  }

  async function postServerState(st) {
    const resp = await fetch('/api/cardgame/state', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ state: st }),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || !data.ok) throw new Error(data.msg || ('HTTP ' + resp.status));
    return data;
  }

  function schedulePush(delay) {
    if (!serverSync.enabled || !serverSync.ready || !serverSync.key) return;
    clearTimeout(serverSync.timer);
    const k = serverSync.key;
    serverSync.timer = setTimeout(() => { pushNow(k); }, delay == null ? 300 : delay);
  }

  async function pushNow(k) {
    if (!serverSync.enabled || !serverSync.key || serverSync.key !== k || !serverSync.ready) return;
    if (serverSync.inflight) { serverSync.again = true; return; }
    serverSync.inflight = true;
    const revAtSend = localRev;
    let ok = false;
    try {
      await postServerState(S);
      ok = true;
      if (serverSync.key === k) {
        const meta = readMeta(k);
        meta.lastSync = Date.now();
        meta.dirty = localRev !== revAtSend ? 1 : 0;
        writeMeta(meta, k);
        serverSync.dirty = localRev !== revAtSend;
      }
    } catch (e) {
      if (serverSync.key === k) serverSync.dirty = true;
    } finally {
      serverSync.inflight = false;
      if (serverSync.again) {
        serverSync.again = false;
        schedulePush(120);
      } else if (ok && serverSync.dirty) {
        schedulePush(100);
      }
    }
  }

  async function loadServerSave(k, hadLocal, revAtStart) {
    try {
      const data = await fetchServerState();
      if (ownerKey !== k) return;
      const meta = readMeta(k);
      const serverState = data && data.state ? data.state : null;
      const localChanged = localRev !== revAtStart;
      const unsynced = hadLocal && (!meta.lastSync || meta.dirty);
      let next;
      let needUpload = false;
      if (serverState) {
        if (unsynced || localChanged) {
          // 首次把本地老存档并入服务器时资源相加；离线改动/加载期间操作只做保守合并
          next = mergeStates(S, serverState, !meta.lastSync && !meta.dirty);
          needUpload = true;
        } else {
          next = normalizeState(serverState);
        }
      } else {
        next = normalizeState(S);
        needUpload = true;
      }
      S = next;
      writeLocal(S, k);
      renderAll();
      serverSync.enabled = true;
      serverSync.key = k;
      serverSync.ready = true;
      serverSync.loading = false;
      serverSync.needsReload = false;
      if (needUpload) {
        serverSync.dirty = true;
        const m = readMeta(k);
        m.dirty = 1;
        writeMeta(m, k);
        schedulePush(0);
      } else {
        writeMeta(Object.assign({}, meta, { lastSync: Date.now(), dirty: 0 }), k);
        serverSync.dirty = false;
      }
    } catch (e) {
      if (ownerKey !== k) return;
      // 拉取失败：先用本地继续玩，联网后再同步
      serverSync.enabled = true;
      serverSync.key = k;
      serverSync.ready = true;
      serverSync.loading = false;
      serverSync.needsReload = true;
      serverSync.dirty = true;
      const m = readMeta(k);
      m.dirty = 1;
      writeMeta(m, k);
      renderAll();
    }
  }

  function beginServerSync(k) {
    clearTimeout(serverSync.timer);
    serverSync.enabled = true;
    serverSync.key = k;
    serverSync.ready = false;
    serverSync.loading = true;
    serverSync.dirty = false;
    serverSync.inflight = false;
    serverSync.again = false;
    serverSync.needsReload = false;
    const hadLocal = hasLocalSave(k);
    const revAtStart = localRev;
    loadServerSave(k, hadLocal, revAtStart);
  }

  function flushServerSave() {
    if (!serverSync.enabled || !serverSync.ready || !serverSync.dirty || !S || !serverSync.key) return;
    try {
      const body = JSON.stringify({ state: S });
      if (body.length > 60000) return; // keepalive 请求体上限
      fetch('/api/cardgame/state', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
        keepalive: true,
      }).catch(() => {});
    } catch (e) { /* ignore */ }
  }

  // 切回页面/打开卡牌页时拉一次服务器最新存档（例如刚在群聊里抽过卡）
  async function refreshFromServer(k) {
    if (!serverSync.enabled || !serverSync.ready || serverSync.key !== k) return;
    if (serverSync.dirty || serverSync.inflight || serverSync.needsReload) return;
    try {
      const data = await fetchServerState();
      if (ownerKey !== k || serverSync.dirty || serverSync.inflight) return;
      if (data && data.state) {
        S = normalizeState(data.state);
        writeLocal(S, k);
        renderAll();
      }
    } catch (e) { /* 断网就先用本地 */ }
  }

  window.addEventListener('online', () => {
    const k = serverSync.key;
    if (!serverSync.enabled || !k) return;
    if (serverSync.needsReload) beginServerSync(k);
    else if (serverSync.ready && serverSync.dirty) schedulePush(0);
  });
  window.addEventListener('pagehide', flushServerSave);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flushServerSave();
    else if (serverSync.enabled && serverSync.ready) refreshFromServer(serverSync.key);
  });

  // ==================== 卡池 ====================
  let poolState = 'idle';
  let poolDone = 0;
  let poolTotal = 0;
  const allCards = [];
  const byId = new Map();
  const byRarity = {};
  RARITY_ORDER.forEach((k) => { byRarity[k] = []; });

  // ==================== 卡图本地缓存 ====================
  // 卡池一就绪就在后台把所有雪碧图存进 Cache Storage，抽卡时直接用本地 blob，断网也有图
  const SPRITE_CACHE = 'cg-sprite-v2';
  const memSprites = new Map();      // 原图 URL -> blob URL
  const spriteInflight = new Map();  // 原图 URL -> Promise
  const warm = { done: 0, total: 0, bytes: 0, fail: 0 };
  const canCache = typeof caches !== 'undefined' && typeof fetch === 'function';
  // HTTP 访问时浏览器不提供 Cache Storage（只有 https/localhost 才有），图片只能走普通 HTTP 缓存
  const warmMode = canCache ? 'cache' : 'http';

  // cards.json / manifest 也落一份到本地，服务抖动时还能从缓存读到卡池
  // v2：卡池数据（稀有度/六维/总评）会随版本更新，旧版缓存名直接作废，避免一直读到旧数据
  const POOL_CACHE = 'cg-pool-v2';

  async function fetchJsonCached(url, preferCache) {
    // no-cache：每次都向服务器确认有没有更新（没变时走 304，不浪费流量）
    const plain = () => fetch(url, { cache: 'no-cache' }).then((r) => r.json());
    if (!canCache) return plain();
    try {
      const cache = await caches.open(POOL_CACHE);
      const hit = await cache.match(url);
      if (preferCache && hit) return hit.json();
      const resp = await fetch(url, { cache: 'no-cache' });
      if (resp.ok) await cache.put(url, resp.clone());
      return resp.json();
    } catch (e) {
      const hit = await caches.open(POOL_CACHE).then((c) => c.match(url)).catch(() => null);
      if (hit) return hit.json();
      throw e;
    }
  }

  function imgSrc(card) {
    return memSprites.get(card.sprite) || card.sprite;
  }

  function cacheSprite(url) {
    if (memSprites.has(url)) return Promise.resolve(memSprites.get(url));
    if (spriteInflight.has(url)) return spriteInflight.get(url);
    if (!canCache) return Promise.resolve(url);
    const task = (async () => {
      try {
        const cache = await caches.open(SPRITE_CACHE);
        let resp = await cache.match(url);
        if (!resp) {
          resp = await fetch(url, { cache: 'force-cache' });
          if (!resp.ok) return url;
          await cache.put(url, resp.clone());
        }
        const blob = await resp.blob();
        if (!blob.size) return url;
        warm.bytes += blob.size;
        const objUrl = URL.createObjectURL(blob);
        memSprites.set(url, objUrl);
        return objUrl;
      } catch (e) {
        return url;
      } finally {
        spriteInflight.delete(url);
      }
    })();
    spriteInflight.set(url, task);
    return task;
  }

  async function ensureSprites(cards) {
    const urls = Array.from(new Set(cards.map((c) => c.sprite)));
    await Promise.all(urls.map((u) => cacheSprite(u)));
  }

  async function warmupSprites() {
    const urls = Array.from(new Set(allCards.map((c) => c.sprite)));
    if (!urls.length) return;
    if (!canCache) {
      // 没有 Cache Storage：用 Image 顺序预取，交给浏览器普通 HTTP 缓存
      const queue = urls.slice();
      const worker = async () => {
        while (queue.length) {
          const url = queue.shift();
          await new Promise((resolve) => {
            const img = new Image();
            img.onload = img.onerror = () => resolve();
            img.src = url;
          });
          warm.done += 1;
          if (warm.done % 3 === 0 || warm.done === warm.total) updatePoolStatus();
        }
      };
      warm.total = urls.length;
      updatePoolStatus();
      await Promise.all(Array.from({ length: 4 }, worker));
      updatePoolStatus();
      return;
    }
    // 换过图源就清掉旧版本的卡图缓存，避免继续用老的大图
    try {
      const keys = await caches.keys();
      await Promise.all(keys.filter((k) => k.startsWith('cg-sprite-') && k !== SPRITE_CACHE)
        .map((k) => caches.delete(k)));
    } catch (e) { /* 忽略 */ }
    warm.total = urls.length;
    updatePoolStatus();
    const queue = urls.slice();
    const worker = async () => {
      while (queue.length) {
        const url = queue.shift();
        await cacheSprite(url);
        if (memSprites.has(url)) warm.done += 1;
        else warm.fail += 1;
        const n = warm.done + warm.fail;
        if (n % 3 === 0 || n === warm.total) updatePoolStatus();
      }
    };
    await Promise.all(Array.from({ length: canCache ? 6 : 2 }, worker));
    updatePoolStatus();
    // 缓存完成后把当前界面切成本地图，断网也能显示
    if (warm.done === warm.total) renderAll();
  }

  async function loadPool() {
    if (poolState === 'loading' || poolState === 'ready') return;
    poolState = 'loading';
    updatePoolStatus();
    let list = [];
    try {
      const mf = await fetchJsonCached(POOL_BASE + 'manifest.json', false);
      list = mf.packs || [];
    } catch (e) {
      poolState = 'error';
      updatePoolStatus();
      return;
    }
    let done = 0;
    poolTotal = list.length;
    const queue = list.slice();
    const worker = async () => {
      while (queue.length) {
        const p = queue.shift();
        try {
          const data = await fetchJsonCached(`${POOL_BASE}packs/${p.id}/cards.json`, false);
          (data.cards || []).forEach((c) => {
            const meta = RARITY[c.rarity];
            if (!meta) return;
            const img = c.image || {};
            const card = {
              id: c.id,
              name: c.name || '',
              source: c.source || '',
              rarity: c.rarity,
              stats: c.stats || [],
              total: c.total || 0,
              sprite: `${POOL_BASE}packs/${p.id}/${img.sprite || 'sprite-01.webp'}`,
              col: img.col || 0,
              row: img.row || 0,
            };
            allCards.push(card);
            byId.set(card.id, card);
            byRarity[card.rarity].push(card);
          });
        } catch (e) { /* 单个包读坏了不影响其它包 */ }
        done += 1;
        if (done % 4 === 0 || done === list.length) {
          poolDone = done;
          poolTotal = list.length;
          updatePoolStatus();
        }
      }
    };
    await Promise.all(Array.from({ length: 8 }, worker));
    poolState = allCards.length ? 'ready' : 'error';
    updatePoolStatus();
    renderAll();
    warmupSprites();
  }

  function updatePoolStatus() {
    const el = $('cg-pool-status');
    if (!el) return;
    el.classList.toggle('err', poolState === 'error');
    const mb = warm.total
      ? ` · 卡图已存 ${warm.done}/${warm.total}`
        + (warmMode === 'http' ? '（HTTP 访问只有浏览器普通缓存，换 HTTPS 才能离线看）' : '')
        + (warm.fail ? ` · ${warm.fail} 张没下下来，刷新可重试` : '')
      : '';
    if (poolState === 'ready') el.textContent = `卡池就绪 · 共 ${fmt(allCards.length)} 张卡牌${mb}`;
    else if (poolState === 'error') el.textContent = '卡池加载失败，刷新页面再试一次喵';
    else if (poolState === 'loading') el.textContent = `卡池加载中 ${poolDone} / ${poolTotal || '?'}`;
    else el.textContent = '卡池待加载';
  }

  // ==================== 抽卡 ====================
  function pickRarity(minLabel) {
    const start = minLabel ? Math.max(0, RARITY_ORDER.indexOf(minLabel)) : 0;
    const keys = RARITY_ORDER.slice(start);
    const total = keys.reduce((s, k) => s + RARITY[k].weight, 0);
    let r = Math.random() * total;
    for (const k of keys) {
      r -= RARITY[k].weight;
      if (r <= 0) return k;
    }
    return keys[0];
  }

  function drawCard(minLabel) {
    if (poolState !== 'ready') return null;
    let label = pickRarity(minLabel);
    let list = byRarity[label];
    if (!list || !list.length) {
      // 该稀有度没有卡就往后找一档
      for (let i = RARITY_ORDER.indexOf(label) + 1; i < RARITY_ORDER.length; i += 1) {
        if (byRarity[RARITY_ORDER[i]].length) { list = byRarity[RARITY_ORDER[i]]; break; }
      }
    }
    if (!list || !list.length) return null;
    return list[(Math.random() * list.length) | 0];
  }

  // ==================== 免费刷新 ====================
  function freeAvailable(type, now) {
    if (!S) return 0;
    const t = now || Date.now();
    const anchor = S.free[type] || 0;
    if (!anchor || anchor > t) return 0;
    return Math.min(FREE_CAP, Math.floor((t - anchor) / PACKS[type].free));
  }

  function resetFreeAnchor(type, now) {
    // 领完从当前这一轮重新计时；超过上限的那部分等待时间作废
    const iv = PACKS[type].free;
    const anchor = S.free[type] || now;
    S.free[type] = now - (((now - anchor) % iv) + iv) % iv;
  }

  function consumeFree(type, n, now) {
    // 攒满后计时应当停住：领满时直接从现在开始整轮重新计时
    if (n >= FREE_CAP) S.free[type] = now;
    else resetFreeAnchor(type, now);
  }

  function fmtLeft(ms) {
    const s = Math.max(0, Math.ceil(ms / 1000));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const sec = s % 60;
    const pad = (n) => String(n).padStart(2, '0');
    return h > 0 ? `${h}:${pad(m)}:${pad(sec)}` : `${m}:${pad(sec)}`;
  }

  function tickFree() {
    if (!S) return;
    const now = Date.now();
    let total = 0;
    PACK_ORDER.forEach((t) => {
      const n = freeAvailable(t, now);
      total += n;
      const cEl = document.querySelector(`[data-free-count="${t}"]`);
      if (cEl) { cEl.textContent = String(n); cEl.classList.toggle('zero', n <= 0); }
      const tEl = document.querySelector(`[data-free-timer="${t}"]`);
      if (tEl) {
        const iv = PACKS[t].free;
        const anchor = S.free[t] || now;
        const passed = ((now - anchor) % iv + iv) % iv;
        if (n >= FREE_CAP) tEl.textContent = '已攒满';
        else tEl.textContent = fmtLeft(iv - passed);
      }
      const btn = document.querySelector(`[data-claim="${t}"]`);
      if (btn) {
        btn.disabled = n <= 0;
        btn.textContent = n > 0 ? `领取 ${n} 个` : '还没刷新';
      }
    });
    const all = $('cg-claim-all');
    if (all) all.disabled = total <= 0;
  }

  function claim(type) {
    const n = freeAvailable(type);
    if (n <= 0) { gachaMsg('还没刷新好，再等等喵'); return; }
    S.packs[type] = (S.packs[type] || 0) + n;
    consumeFree(type, n, Date.now());
    save();
    renderAll();
    gachaMsg(`领到 ${n} 个${PACKS[type].name}，去「抽卡」撕开吧喵`, true);
  }

  function claimAll() {
    const now = Date.now();
    let got = 0;
    PACK_ORDER.forEach((t) => {
      const n = freeAvailable(t, now);
      if (n > 0) {
        S.packs[t] = (S.packs[t] || 0) + n;
        consumeFree(t, n, now);
        got += n;
      }
    });
    if (!got) { gachaMsg('还没刷新好，再等等喵'); return; }
    save();
    renderAll();
    gachaMsg(`领到 ${got} 个卡包，去「抽卡」撕开吧喵`, true);
  }

  // ==================== 开包 ====================
  let openBusy = false;
  async function startOpen(type) {
    if (openBusy) return;
    if (poolState !== 'ready') { openMsg('卡池还在加载，稍等一下喵'); return; }
    if ((S.packs[type] || 0) <= 0) { openMsg('这个卡包已经开完了喵'); return; }
    openBusy = true;
    try {
      const p = PACKS[type];
      S.packs[type] -= 1;
      const results = [];
      for (let i = 0; i < p.count; i += 1) {
        const card = drawCard(p.min);
        if (!card) continue;
        const dup = (S.owned[card.id] || 0) > 0;
        const gain = dup ? RARITY[card.rarity].yarn : 0;
        if (dup) S.yarn += gain;
        else S.owned[card.id] = 1;
        results.push({ card, dup, gain });
      }
      results.sort((a, b) => RARITY_ORDER.indexOf(a.card.rarity) - RARITY_ORDER.indexOf(b.card.rarity));
      S.history.unshift({
        t: Date.now(),
        type,
        items: results.map((r) => ({ n: r.card.name, r: r.card.rarity, dup: r.dup, gain: r.gain })),
      });
      if (S.history.length > 20) S.history.length = 20;
      save();
      renderAll();
      // 先把这一包要用的卡图落到本地，再开动画，避免翻牌时出现空白
      await ensureSprites(results.map((r) => r.card));
      showOverlay(type, results);
    } finally {
      openBusy = false;
    }
  }

  // 一键全开：把所有卡包合到一起开，结果按卡包类型分组，卡背颜色/图标区分类型
  async function startOpenAll() {
    if (openBusy) return;
    if (poolState !== 'ready') { openMsg('卡池还在加载，稍等一下喵'); return; }
    const counts = {};
    let totalPacks = 0;
    PACK_ORDER.forEach((t) => { counts[t] = S.packs[t] || 0; totalPacks += counts[t]; });
    if (totalPacks <= 0) { openMsg('没有可以开的卡包了喵'); return; }
    openBusy = true;
    try {
      const results = [];
      const now = Date.now();
      PACK_ORDER.forEach((t) => {
        const n = counts[t];
        if (!n) return;
        const p = PACKS[t];
        for (let k = 0; k < n; k += 1) {
          const packCards = [];
          for (let i = 0; i < p.count; i += 1) {
            const card = drawCard(p.min);
            if (!card) continue;
            const dup = (S.owned[card.id] || 0) > 0;
            const gain = dup ? RARITY[card.rarity].yarn : 0;
            if (dup) S.yarn += gain;
            else S.owned[card.id] = 1;
            packCards.push({ card, dup, gain, pack: t });
          }
          packCards.sort((a, b) => RARITY_ORDER.indexOf(a.card.rarity) - RARITY_ORDER.indexOf(b.card.rarity));
          results.push(...packCards);
          S.history.unshift({
            t: now + k,
            type: t,
            items: packCards.map((r) => ({ n: r.card.name, r: r.card.rarity, dup: r.dup, gain: r.gain })),
          });
        }
        S.packs[t] = 0;
      });
      if (S.history.length > 20) S.history.length = 20;
      save();
      renderAll();
      await ensureSprites(results.map((r) => r.card));
      showOverlay('', results, { bulk: true, packs: totalPacks });
    } finally {
      openBusy = false;
    }
  }

  // ==================== 开包舞台 ====================
  const ov = {};
  let ovState = 'hidden';
  let ovResults = [];
  let ovPackType = 'normal';
  let ovSlots = [];
  let ovTimers = [];
  let ovBulk = false;
  let ovPackTotal = 0;

  // 一键全开：扇形卡阵状态（炉石手机版开包手感：拖动跟手、惯性、可来回滑）
  const fan = {
    pos: 0, vel: 0, target: null, dragging: false, moved: false, axis: '',
    pointerId: -1, lastX: 0, lastT: 0, downX: 0, downY: 0,
    spacing: 80, cw: 160, raf: 0, readyAt: 0,
  };
  let dragMoved = false;

  const later = (fn, ms) => { ovTimers.push(setTimeout(fn, ms)); };
  const clearTimers = () => { ovTimers.forEach(clearTimeout); ovTimers = []; };

  function spriteStyle(card) {
    return `width:1000%;margin-left:${-card.col * 100}%;margin-top:${-card.row * 125}%`;
  }

  function packArtHtml(type) {
    const p = PACKS[type];
    return `<div class="cg-pack-art art-${type}">
      <div class="cg-pack-foil"></div>
      <div class="cg-pack-emblem">${p.icon}</div>
      <div class="cg-pack-name">${p.name}</div>
      <div class="cg-pack-sub">${p.count} CARD${p.count > 1 ? 'S' : ''}${p.min ? ` · ${p.min}保底` : ''}</div>
      <div class="cg-pack-shine"></div>
    </div>`;
  }

  function ensureOverlay() {
    if (ov.el) return;
    const el = document.createElement('div');
    el.id = 'cg-overlay';
    el.className = 'cg-overlay hidden';
    el.innerHTML = `
      <div class="cg-stage" id="cg-stage">
        <div class="cg-pack-wrap" id="cg-pack-wrap">
          <div class="cg-pack-glow"></div>
          <div class="cg-pack" id="cg-pack">
            <div class="cg-pack-half cg-pack-top"></div>
            <div class="cg-pack-half cg-pack-bottom"></div>
          </div>
        </div>
        <button id="cg-snd" class="cg-snd" type="button" title="音效开关">♪</button>
        <div class="cg-slots" id="cg-slots"></div>
        <div class="cg-hint" id="cg-hint">点击卡包撕开</div>
        <div class="cg-summary" id="cg-summary"></div>
        <div class="cg-ov-actions">
          <button id="cg-flip-all" class="btn btn-ghost btn-sm hidden" type="button">全部翻开</button>
          <button id="cg-open-again" class="btn btn-primary btn-sm hidden" type="button">再开一包</button>
          <button id="cg-ov-close" class="btn btn-ghost btn-sm" type="button">收下</button>
        </div>
      </div>
      <canvas id="cg-fx"></canvas>
      <div class="cg-flash" id="cg-flash"></div>`;
    document.body.appendChild(el);
    ov.el = el;
    ov.stage = el.querySelector('#cg-stage');
    ov.packWrap = el.querySelector('#cg-pack-wrap');
    ov.pack = el.querySelector('#cg-pack');
    ov.slots = el.querySelector('#cg-slots');
    ov.hint = el.querySelector('#cg-hint');
    ov.summary = el.querySelector('#cg-summary');
    ov.flipAll = el.querySelector('#cg-flip-all');
    ov.again = el.querySelector('#cg-open-again');
    ov.close = el.querySelector('#cg-ov-close');
    ov.flash = el.querySelector('#cg-flash');
    ov.snd = el.querySelector('#cg-snd');
    fxSetup(el.querySelector('#cg-fx'));

    ov.snd.addEventListener('click', (event) => {
      event.stopPropagation();
      const on = Sfx.toggle();
      ov.snd.classList.toggle('off', !on);
    });
    ov.pack.addEventListener('click', tearPack);
    ov.slots.addEventListener('click', (event) => {
      if (dragMoved) return;
      const el2 = event.target.closest('.cg-slot');
      if (!el2) return;
      const s = ovSlots.find((x) => x.el === el2);
      if (!s) return;
      if (ovBulk) {
        // 点卡牌：把它滑到中间；未翻开且已在中间则直接翻开
        const idx = ovSlots.indexOf(s);
        fan.vel = 0;
        fan.target = idx;
        if (!s.flipped && ovState === 'reveal' && Math.abs(idx - fan.pos) < 0.52) flipSlot(s);
        fanWake();
        return;
      }
      flipSlot(s);
    });
    ov.flipAll.addEventListener('click', flipAll);
    ov.again.addEventListener('click', () => {
      if (ovState !== 'done') return;
      if ((S.packs[ovPackType] || 0) <= 0) { updateAgainBtn(true); return; }
      startOpen(ovPackType);
    });
    ov.close.addEventListener('click', closeOverlay);
    // 一键全开：扇形卡阵，按住左右拖动跟手，松手惯性/吸附，可随时往回滑
    ov.slots.addEventListener('pointerdown', fanDown);
    ov.slots.addEventListener('pointermove', fanMove);
    ov.slots.addEventListener('pointerup', fanUp);
    ov.slots.addEventListener('pointercancel', fanUp);
    window.addEventListener('resize', () => {
      if (ovBulk && ovSlots.length) layoutSlots();
    });
  }

  function fanStop() {
    if (fan.raf) cancelAnimationFrame(fan.raf);
    fan.raf = 0;
    fan.dragging = false;
    fan.moved = false;
    fan.axis = '';
    fan.vel = 0;
    fan.target = null;
    if (ov.slots) ov.slots.classList.remove('dragging');
  }

  function fanWake() {
    if (!fan.raf) fan.raf = requestAnimationFrame(fanTick);
  }

  function fanClampPos(p) {
    const n = ovSlots.length;
    if (p < 0) return p * 0.35;
    if (p > n - 1) return (n - 1) + (p - (n - 1)) * 0.35;
    return p;
  }

  function fanRender() {
    if (!ovBulk || !ovSlots.length) return;
    ovSlots.forEach((s, i) => {
      const d = i - fan.pos;
      const ad = Math.abs(d);
      const cd = Math.max(-5, Math.min(5, d));
      const x = d * fan.spacing;
      const y = Math.pow(Math.min(ad, 6), 1.3) * 5;
      const rot = cd * 2.8;
      const sc = Math.max(0.66, 1 - Math.min(ad, 4) * 0.075);
      const z = -Math.min(ad, 6) * 46;
      s.el.style.transform = `translate3d(${x.toFixed(2)}px, ${y.toFixed(2)}px, ${z.toFixed(1)}px) rotate(${rot.toFixed(2)}deg) scale(${sc.toFixed(3)})`;
      s.el.style.zIndex = String(1000 - Math.round(ad * 10));
    });
  }

  // 滑到卡阵中间的牌自动翻开（翻过的保持翻开，往回滑可回看）
  function fanFlipCheck() {
    if (ovState !== 'reveal' || performance.now() < fan.readyAt) return;
    for (let i = 0; i < ovSlots.length; i += 1) {
      const s = ovSlots[i];
      if (!s.flipped && Math.abs(i - fan.pos) < 0.52) flipSlot(s);
    }
  }

  function fanTick() {
    fan.raf = 0;
    if (!ovBulk || !ov.slots || !ovSlots.length) return;
    const n = ovSlots.length;
    if (!fan.dragging) {
      if (fan.target !== null) {
        const diff = fan.target - fan.pos;
        if (Math.abs(diff) < 0.004) {
          fan.pos = fan.target;
          fan.target = null;
          fan.vel = 0;
        } else {
          fan.pos += diff * 0.22;
        }
      } else if (Math.abs(fan.vel) > 0.0025) {
        fan.pos = fanClampPos(fan.pos + fan.vel);
        fan.vel *= 0.94;
        if (fan.pos < 0 || fan.pos > n - 1) fan.vel *= 0.55;
        if (Math.abs(fan.vel) <= 0.0025) {
          fan.vel = 0;
          fan.target = Math.max(0, Math.min(n - 1, Math.round(fanClampPos(fan.pos))));
        }
      } else {
        const near = Math.max(0, Math.min(n - 1, Math.round(fanClampPos(fan.pos))));
        if (Math.abs(near - fan.pos) > 0.0001) fan.pos = near;
      }
    }
    fanRender();
    fanFlipCheck();
    const busy = fan.dragging || fan.target !== null || Math.abs(fan.vel) > 0.0025
      || performance.now() < fan.readyAt;
    if (busy) fan.raf = requestAnimationFrame(fanTick);
  }

  function fanDown(event) {
    if (!ovBulk || (ovState !== 'reveal' && ovState !== 'done')) return;
    if (event.pointerType === 'mouse' && event.button !== 0) return;
    fan.dragging = true;
    fan.moved = false;
    fan.axis = '';
    fan.pointerId = event.pointerId;
    fan.lastX = event.clientX;
    fan.lastT = performance.now();
    fan.downX = event.clientX;
    fan.downY = event.clientY;
    fan.vel = 0;
    fan.target = null;
    ov.slots.classList.add('dragging');
    fanWake();
  }

  function fanMove(event) {
    if (!fan.dragging || event.pointerId !== fan.pointerId) return;
    const dxTotal = event.clientX - fan.downX;
    const dyTotal = event.clientY - fan.downY;
    if (!fan.axis) {
      if (Math.abs(dxTotal) < 6 && Math.abs(dyTotal) < 6) return;
      fan.axis = Math.abs(dxTotal) >= Math.abs(dyTotal) ? 'x' : 'y';
      if (fan.axis === 'y') {
        // 竖向滑动交给页面滚动，不抢手势
        fan.dragging = false;
        ov.slots.classList.remove('dragging');
        return;
      }
      try { ov.slots.setPointerCapture(event.pointerId); } catch (e) { /* 忽略 */ }
    }
    const now = performance.now();
    const dx = event.clientX - fan.lastX;
    const dt = Math.max(8, now - fan.lastT);
    const dp = -dx / fan.spacing;
    fan.pos = fanClampPos(fan.pos + dp);
    fan.vel = fan.vel * 0.65 + (dp * (16 / dt)) * 0.35;
    fan.lastX = event.clientX;
    fan.lastT = now;
    if (Math.abs(dxTotal) > 5) fan.moved = true;
    fanRender();
    fanFlipCheck();
  }

  function fanUp(event) {
    if (!fan.dragging || (event && event.pointerId !== fan.pointerId)) return;
    fan.dragging = false;
    ov.slots.classList.remove('dragging');
    if (event && event.pointerId != null) {
      try { ov.slots.releasePointerCapture(event.pointerId); } catch (e) { /* 忽略 */ }
    }
    const n = ovSlots.length;
    if (fan.moved) {
      dragMoved = true;
      setTimeout(() => { dragMoved = false; }, 80);
      if (Math.abs(fan.vel) > 0.045) {
        // 快速甩动保留惯性，自然减速后吸附最近一张
        fan.vel = Math.max(-0.85, Math.min(0.85, fan.vel));
      } else {
        fan.vel = 0;
        fan.target = Math.max(0, Math.min(n - 1, Math.round(fanClampPos(fan.pos))));
      }
    } else {
      fan.vel = 0;
      fan.target = Math.max(0, Math.min(n - 1, Math.round(fan.pos)));
    }
    fanWake();
  }

  // 「再开一包」按钮：翻完牌才出现；数量为 0 时直接禁用
  function updateAgainBtn(show, forceDisabled) {
    if (ovBulk) { ov.again.classList.add('hidden'); return; }
    const left = S.packs[ovPackType] || 0;
    ov.again.textContent = left > 0 ? `再开一包（剩 ${left}）` : '没有这个卡包了';
    ov.again.disabled = !!forceDisabled || left <= 0;
    if (show) ov.again.classList.remove('hidden');
  }

  // ---------- 音效（WebAudio 合成，零素材） ----------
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
    function tone(freq, dur, opt) {
      const { type = 'sine', vol = 0.12, delay = 0, slide = 0 } = opt || {};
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
    function noise(dur, opt) {
      const { vol = 0.1, delay = 0, freq = 1200, q = 0.8, sweep = 0 } = opt || {};
      const c = get();
      if (!c || !on) return;
      const t = c.currentTime + delay;
      const len = Math.floor(c.sampleRate * dur);
      const buf = c.createBuffer(1, len, c.sampleRate);
      const d = buf.getChannelData(0);
      for (let i = 0; i < len; i += 1) d[i] = Math.random() * 2 - 1;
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
      toggle() { on = !on; if (on) get(); return on; },
      isOn() { return on; },
      tear() {
        noise(0.35, { vol: 0.2, freq: 2600, q: 0.5, sweep: 500 });
        tone(180, 0.3, { type: 'sawtooth', vol: 0.05, slide: 70 });
      },
      deal(i) { tone(420 + (i || 0) * 45, 0.12, { type: 'triangle', vol: 0.05 }); },
      flip(idx) {
        if (idx <= 1) {
          tone(idx === 0 ? 460 : 520, 0.12, { type: 'triangle', vol: 0.09 });
        } else if (idx === 2) {
          tone(520, 0.14, { type: 'triangle', vol: 0.09 });
          tone(780, 0.2, { type: 'triangle', vol: 0.08, delay: 0.07 });
        } else if (idx === 3) {
          [523, 659, 784, 1047].forEach((f, i) => tone(f, 0.26, { type: 'triangle', vol: 0.09, delay: i * 0.07 }));
          noise(0.4, { vol: 0.06, freq: 3200, q: 1, delay: 0.05 });
        } else {
          [523, 659, 784, 1047, 1319].forEach((f, i) => tone(f, 0.5, { type: 'triangle', vol: 0.1, delay: i * 0.075 }));
          [261.6, 329.6, 392].forEach((f) => tone(f, 1.1, { type: 'sawtooth', vol: 0.04, delay: 0.38 }));
          noise(1.0, { vol: 0.09, freq: 5200, q: 0.7, delay: 0.05, sweep: 1400 });
        }
      },
    };
  })();

  // ---------- 粒子特效（canvas） ----------
  const fx = { cv: null, ctx: null, parts: [], raf: 0, w: 0, h: 0, dpr: 1 };

  function fxSetup(cv) {
    if (!cv) return;
    fx.cv = cv;
    fx.ctx = cv.getContext('2d');
    fxResize();
    window.addEventListener('resize', fxResize);
  }

  function fxResize() {
    if (!fx.cv) return;
    fx.dpr = Math.min(window.devicePixelRatio || 1, 2);
    fx.w = window.innerWidth;
    fx.h = window.innerHeight;
    fx.cv.width = fx.w * fx.dpr;
    fx.cv.height = fx.h * fx.dpr;
    fx.ctx.setTransform(fx.dpr, 0, 0, fx.dpr, 0, 0);
  }

  function spawn(n, opt) {
    const {
      x, y, colors, speed = [2, 8], gravity = 0.14, size = [2, 5],
      life = [0.5, 1.1], shape = 'circle', angle = null,
      spread = Math.PI * 2, drag = 0.99, jitter = 0,
    } = opt;
    for (let i = 0; i < n; i += 1) {
      const a = angle === null ? Math.random() * Math.PI * 2 : angle + (Math.random() - 0.5) * spread;
      const sp = speed[0] + Math.random() * (speed[1] - speed[0]);
      const l = life[0] + Math.random() * (life[1] - life[0]);
      fx.parts.push({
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
    if (!fx.raf) fx.raf = requestAnimationFrame(fxTick);
  }

  function fxTick() {
    fx.raf = 0;
    const ctx = fx.ctx;
    if (!ctx) return;
    ctx.clearRect(0, 0, fx.w, fx.h);
    for (let i = fx.parts.length - 1; i >= 0; i -= 1) {
      const p = fx.parts[i];
      p.life -= 1 / 60;
      if (p.life <= 0) { fx.parts.splice(i, 1); continue; }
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
    if (fx.parts.length) fx.raf = requestAnimationFrame(fxTick);
    else ctx.clearRect(0, 0, fx.w, fx.h);
  }

  function fxClear() {
    fx.parts = [];
    if (fx.ctx) fx.ctx.clearRect(0, 0, fx.w, fx.h);
  }

  function burstTear() {
    const rect = ov.packWrap.getBoundingClientRect();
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

  function burstFlip(el, key) {
    const rect = el.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const idx = RARITY_KEYS.indexOf(key);
    const color = RAR_COLOR[key] || '#ffffff';
    spawn([14, 24, 40, 60, 84, 110][idx] || 24, {
      x: cx, y: cy, jitter: 40,
      colors: [color, '#ffffff', color],
      speed: idx <= 1 ? [1, 4] : [2, 9],
      gravity: 0.1, size: [1.5, 4], life: [0.45, 1.0],
    });
    if (idx >= 3) {
      spawn([0, 0, 0, 20, 36, 60][idx] || 20, {
        x: cx, y: cy, jitter: 22,
        colors: [color, '#ffffff'],
        speed: [4, 13], gravity: 0.25, size: [2.5, 5], life: [0.8, 1.5],
        shape: 'rect',
      });
    }
  }

  function confettiRain(count) {
    for (let i = 0; i < count; i += 1) {
      later(() => spawn(1, {
        x: Math.random() * fx.w, y: -10,
        colors: ['#ffe066', '#ff6b9d', '#7dd3fc', '#ffffff', '#a78bfa'],
        speed: [1.5, 5], gravity: 0.08, size: [2.5, 5.5], life: [1.4, 2.4],
        shape: 'rect', angle: Math.PI / 2, spread: 0.9,
      }), i * 18);
    }
  }

  function flash(strong) {
    ov.flash.className = 'cg-flash' + (strong ? ' strong' : '');
    void ov.flash.offsetWidth;
    ov.flash.classList.add('on');
    later(() => { ov.flash.className = 'cg-flash'; }, strong ? 950 : 600);
  }

  function shake(strong) {
    ov.stage.classList.remove('shake', 'shake-strong');
    void ov.stage.offsetWidth;
    ov.stage.classList.add(strong ? 'shake-strong' : 'shake');
    later(() => ov.stage.classList.remove('shake', 'shake-strong'), strong ? 760 : 520);
  }

  function showOverlay(type, results, opts) {
    ensureOverlay();
    clearTimers();
    fanStop();
    ovBulk = !!(opts && opts.bulk);
    ovPackTotal = (opts && opts.packs) || 0;
    ovPackType = type;
    ovResults = results;
    ovSlots = [];
    ovState = 'idle';
    ov.el.classList.remove('hidden');
    ov.stage.classList.remove('shake', 'shake-strong');
    ov.slots.classList.toggle('cg-fan', ovBulk);
    ov.slots.innerHTML = '';
    ov.summary.innerHTML = '';
    ov.close.textContent = '收下';
    ov.again.classList.add('hidden');
    fxClear();
    if (ovBulk) {
      // 一键全开：不撕单个卡包，直接铺开扇形卡阵
      ov.packWrap.classList.add('gone');
      ov.pack.classList.remove('tearing', 'torn');
      ov.flipAll.classList.add('hidden');
      ov.hint.classList.remove('hidden');
      dealCards();
      return;
    }
    ov.packWrap.classList.remove('gone');
    ov.pack.classList.remove('tearing', 'torn');
    const topArt = packArtHtml(type);
    ov.pack.querySelector('.cg-pack-top').innerHTML = topArt;
    ov.pack.querySelector('.cg-pack-bottom').innerHTML = topArt;
    ov.hint.classList.remove('hidden');
    const leftNow = S.packs[ovPackType] || 0;
    ov.hint.textContent = `点击卡包撕开 · 剩余卡包 ${leftNow} 个`;
    ov.flipAll.classList.add('hidden');
    updateAgainBtn(false);
    // 不点也会自动撕开，避免看起来“卡住没动画”
    later(tearPack, 1200);
  }

  function tearPack() {
    if (ovState !== 'idle') return;
    ovState = 'opening';
    ov.hint.classList.add('hidden');
    ov.pack.classList.add('tearing');
    Sfx.tear();
    later(() => {
      ov.pack.classList.add('torn');
      burstTear();
      flash(false);
      shake(false);
    }, 420);
    later(() => {
      ov.packWrap.classList.add('gone');
      dealCards();
    }, 780);
  }

  function frontHtml(r) {
    const c = r.card;
    const meta = RARITY[c.rarity];
    return `<div class="cg-art">
        <img src="${imgSrc(c)}" alt="" style="${spriteStyle(c)}">
        <span class="cg-rarity">${meta.label} ${'★'.repeat(meta.stars)}</span>
        ${r.dup ? `<span class="cg-dup-badge">重复 +${r.gain} 🧶</span>` : ''}
      </div>
      <div class="cg-head">
        <div class="cg-head-text">
          <div class="cg-name">${esc(c.name)}</div>
          <div class="cg-source">${srcText(c.source)}</div>
        </div>
        <div class="cg-total"><span>总评</span><b>${c.total}</b></div>
      </div>
      <div class="cg-radar">${radarSvg(c.stats)}</div>`;
  }

  function layoutSlots() {
    if (ovBulk) {
      // 扇形卡阵：卡片尺寸按窗口高度定，间距让约 5 张卡在一屏内叠成扇形
      const vh = window.innerHeight;
      const vw = window.innerWidth;
      const ratio = vh < 620 ? 0.42 : (vh < 780 ? 0.50 : 0.58);
      const cw = Math.max(112, Math.min(210, (vh * ratio) / 1.8));
      ov.slots.style.setProperty('--cw', `${cw.toFixed(0)}px`);
      fan.cw = cw;
      const span = Math.min(vw * 0.86, 760);
      fan.spacing = Math.max(cw * 0.34, Math.min(cw * 0.64, (span - cw) / 4));
      fanRender();
      return;
    }
    const n = ovSlots.length || 1;
    const narrow = window.innerWidth < 720;
    const perRow = narrow ? Math.min(n, 2) : Math.min(n, 3);
    const avail = Math.min(window.innerWidth - 40, 960);
    // 窗口越矮，卡片按档位再缩一点，保证卡片和底部按钮尽量一屏放得下
    const vh = window.innerHeight;
    const ratio = vh < 620 ? 0.40 : (vh < 780 ? 0.48 : 0.58);
    const heightCap = (vh * ratio) / 1.8;
    const cw = Math.max(112, Math.min(206, avail / Math.max(perRow, 1) - 24, heightCap));
    ov.slots.style.setProperty('--cw', `${cw.toFixed(0)}px`);
    ovSlots.forEach((s, i) => {
      const k = i - (n - 1) / 2;
      s.el.style.setProperty('--ty', `${(Math.abs(k) * 10).toFixed(1)}px`);
      s.el.style.setProperty('--rot', `${(k * 3).toFixed(1)}deg`);
    });
  }

  function dealCards() {
    ovState = 'reveal';
    ov.slots.innerHTML = '';
    ovSlots = ovResults.map((r, i) => {
      const el = document.createElement('div');
      el.className = 'cg-slot';
      el.dataset.rarity = RARITY[r.card.rarity].key;
      const delay = ovBulk ? Math.min(i, 12) * 60 : i * 90;
      el.style.setProperty('--delay', `${delay}ms`);
      const back = ovBulk
        ? `<div class="cg-face cg-back cg-back-${r.pack}"><span class="cg-back-icon">${PACKS[r.pack].icon}</span></div>`
        : '<div class="cg-face cg-back">✦</div>';
      el.innerHTML = `<div class="cg-rays"></div>
        <div class="cg-slot-inner">
          ${back}
          <div class="cg-face cg-front">${ovBulk ? '' : frontHtml(r)}</div>
        </div>`;
      ov.slots.appendChild(el);
      return { el, r, flipped: false };
    });
    if (ovBulk) {
      fan.pos = 0;
      fan.vel = 0;
      fan.target = null;
      fan.dragging = false;
      fan.moved = false;
      fan.axis = '';
      dragMoved = false;
    }
    layoutSlots();
    requestAnimationFrame(() => requestAnimationFrame(() => {
      ovSlots.forEach((s) => s.el.classList.add('dealt'));
      ovSlots.forEach((s, i) => {
        if (i < 16) later(() => Sfx.deal(i), 120 + i * 90);
      });
    }));
    const n = ovSlots.length;
    ov.hint.classList.remove('hidden');
    ov.flipAll.classList.toggle('hidden', n <= 1);
    if (ovBulk) {
      ov.hint.textContent = `左右拖动翻牌 · 点卡牌查看 · 共 ${n} 张`;
      fan.readyAt = performance.now() + 700;
      fanRender();
      fanWake();
      return;
    }
    const left = S.packs[ovPackType] || 0;
    ov.hint.textContent = n > 1
      ? `点击卡牌翻开 · 共 ${n} 张 · 剩余卡包 ${left} 个`
      : `正在翻开… · 剩余卡包 ${left} 个`;
    updateAgainBtn(false);
    if (n === 1) later(() => flipSlot(ovSlots[0]), 640);
  }

  function flipSlot(s) {
    if (!s || s.flipped || ovState !== 'reveal') return;
    s.flipped = true;
    if (ovBulk && s.r && !s.frontDone) {
      // 一键全开时卡面延迟到翻牌前再渲染，卡很多也不卡
      s.frontDone = true;
      const f = s.el.querySelector('.cg-front');
      if (f) f.innerHTML = frontHtml(s.r);
    }
    s.el.classList.add('flipped');
    if (ovBulk) {
      const done = ovSlots.filter((x) => x.flipped).length;
      ov.hint.textContent = `左右拖动翻牌 · 已翻开 ${done} / ${ovSlots.length}`;
    }
    const key = RARITY[s.r.card.rarity].key;
    const idx = RARITY_KEYS.indexOf(key);
    Sfx.flip(idx);
    later(() => burstFlip(s.el, key), 230);
    if (idx === 5) { flash(true); shake(true); later(() => confettiRain(90), 120); }
    else if (idx === 4) { flash(true); shake(true); later(() => confettiRain(56), 120); }
    else if (idx === 3) { flash(false); shake(false); }
    const allFlipped = ovSlots.every((x) => x.flipped);
    ov.flipAll.classList.toggle('hidden', allFlipped);
    if (allFlipped) {
      // 全部翻开后立刻显示剩余数量，但等翻牌动画收尾完才允许再开
      if (!ovBulk) updateAgainBtn(true, true);
      later(finishReveal, idx >= 4 ? 1500 : 950);
    }
  }

  function flipAll() {
    if (ovState !== 'reveal') return;
    const step = ovBulk ? 60 : 170;
    ovSlots.filter((s) => !s.flipped).forEach((s, i) => later(() => flipSlot(s), i * step));
  }

  function finishReveal() {
    if (ovState !== 'reveal') return;
    ovState = 'done';
    ov.hint.classList.add('hidden');
    const newCount = ovResults.filter((r) => !r.dup).length;
    const yarn = ovResults.reduce((s, r) => s + r.gain, 0);
    const chipOf = (r) => {
      const meta = RARITY[r.card.rarity];
      return `<span class="cg-sum-chip ${r.dup ? '' : 'new'}" style="color:${metaColor(meta)}">
        ${esc(r.card.name)} · ${meta.label}${r.dup ? ` · 🧶+${r.gain}` : ' · 新卡'}</span>`;
    };
    if (ovBulk) {
      // 一键全开卡多，只列史诗及以上，其余合并成一条
      const high = ovResults.filter((r) => RARITY_ORDER.indexOf(r.card.rarity) >= 2);
      const rest = ovResults.length - high.length;
      ov.summary.innerHTML = `<span class="cg-sum-chip new">共开 ${ovPackTotal} 包 · ${ovResults.length} 张卡 · 新卡 ${newCount} 张 · 毛线球 +${yarn}</span>`
        + high.slice(0, 24).map(chipOf).join('')
        + (high.length > 24 ? `<span class="cg-sum-chip">…还有 ${high.length - 24} 张史诗及以上</span>` : '')
        + (rest > 0 ? `<span class="cg-sum-chip">其余 ${rest} 张普通/稀有</span>` : '');
      updateAgainBtn(false);
    } else {
      ov.summary.innerHTML = ovResults.map(chipOf).join('')
        + `<span class="cg-sum-chip new">共 ${newCount} 张新卡 · 毛线球 +${yarn}</span>`;
      updateAgainBtn(true);
    }
    ov.close.textContent = '收下';
    renderAll();
  }

  function closeOverlay() {
    clearTimers();
    fanStop();
    fxClear();
    ovState = 'hidden';
    ovBulk = false;
    ovPackTotal = 0;
    if (ov.el) ov.el.classList.add('hidden');
    ovSlots = [];
    if (ov.slots) { ov.slots.innerHTML = ''; ov.slots.classList.remove('cg-fan', 'cg-carousel'); }
    if (ov.summary) ov.summary.innerHTML = '';
  }

  // ==================== 渲染：抽卡页 ====================
  function gachaMsg(text, ok) {
    const el = $('cg-gacha-msg');
    if (!el) return;
    el.textContent = text || '';
    el.classList.toggle('ok', !!ok);
  }

  function openMsg(text, ok) {
    const el = $('cg-open-msg');
    if (!el) return;
    el.textContent = text || '';
    el.classList.toggle('ok', !!ok);
  }

  function shopMsg(text, ok) {
    const el = $('cg-shop-msg');
    if (!el) return;
    el.textContent = text || '';
    el.classList.toggle('ok', !!ok);
  }

  function renderHeader() {
    if (!S) return;
    $('cg-yarn').textContent = fmt(S.yarn);
    $('cg-collect').textContent = `已收集 ${fmt(Object.keys(S.owned).length)} / ${allCards.length ? fmt(allCards.length) : '—'}`;
  }

  function renderFree() {
    const box = $('cg-free-list');
    if (!box) return;
    box.innerHTML = PACK_ORDER.map((t) => {
      const p = PACKS[t];
      const every = p.free / 60000;
      return `<div class="cg-free-row">
        <div class="cg-free-icon">${p.icon}</div>
        <div class="cg-free-main">
          <div class="cg-free-name">${p.name}</div>
          <div class="cg-free-desc">每 ${every} 分钟刷新 1 个 · ${p.desc}${p.min ? `（${p.min}及以上）` : ''}</div>
        </div>
        <div class="cg-free-right">
          <div class="cg-free-count">下个刷新<b class="zero" data-free-timer="${t}">--</b></div>
          <div class="cg-free-count">可领取<b data-free-count="${t}">0</b></div>
          <button class="btn btn-primary btn-sm" data-claim="${t}" type="button">领取</button>
        </div>
      </div>`;
    }).join('');
    tickFree();
  }

  function renderInv() {
    const box = $('cg-inv');
    if (!box) return;
    box.innerHTML = PACK_ORDER.map((t) => {
      const p = PACKS[t];
      const n = S.packs[t] || 0;
      return `<div class="cg-inv-item">
        <div class="cg-inv-head"><span class="cg-inv-name">${p.icon} ${p.name}</span><span class="cg-inv-num">×${n}</span></div>
        <div class="cg-inv-desc">${p.desc}${p.min ? ` · ${p.min}及以上` : ''}</div>
        <button class="btn ${n > 0 ? 'btn-primary' : 'btn-ghost'} btn-sm" data-open="${t}" type="button"${n > 0 ? '' : ' disabled'}>${n > 0 ? '撕开卡包' : '没有存货'}</button>
      </div>`;
    }).join('');
    const allBtn = $('cg-open-all');
    if (allBtn) {
      const total = PACK_ORDER.reduce((sum, t) => sum + (S.packs[t] || 0), 0);
      allBtn.textContent = total > 0 ? `一键全开（共 ${total} 包）` : '一键全开';
      allBtn.disabled = total <= 0;
    }
  }

  function renderHistory() {
    const box = $('cg-history');
    if (!box) return;
    if (!S.history.length) { box.innerHTML = '<p class="cg-empty">还没有开包记录喵</p>'; return; }
    box.innerHTML = S.history.slice(0, 8).map((h) => {
      const d = new Date(h.t);
      const time = `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
      const chips = (h.items || []).map((it) => {
        const meta = RARITY[it.r] || RARITY.普通;
        return `<span class="cg-chip ${it.dup ? 'dup' : 'new'}" style="color:${metaColor(meta)}">${esc(it.n)}${it.dup ? ` ·🧶${it.gain}` : ' ·新'}</span>`;
      }).join('');
      return `<div class="cg-history-row"><span class="cg-history-time">${time}</span>
        <span>${PACKS[h.type] ? PACKS[h.type].name : '卡包'}</span>${chips}</div>`;
    }).join('');
  }

  function metaColor(meta) {
    return RAR_COLOR[meta.key] || '#b0bccb';
  }

  function renderShop() {
    const box = $('cg-shop');
    if (!box) return;
    const buy = PACK_ORDER.map((t) => {
      const p = PACKS[t];
      const lack = S.yarn < p.price;
      return `<div class="cg-shop-item">
        <div class="cg-shop-name">${p.icon} ${p.name}</div>
        <div class="cg-shop-desc">${p.desc}${p.min ? ` · ${p.min}及以上` : ''}</div>
        <div class="cg-shop-price">🧶 ${p.price}</div>
        <button class="btn ${lack ? 'btn-ghost' : 'btn-primary'} btn-sm" data-buy="${t}" type="button">${lack ? '毛线球不够' : '购买'}</button>
      </div>`;
    }).join('');
    box.innerHTML = buy;
  }

  function buy(type) {
    const p = PACKS[type];
    if (S.yarn < p.price) {
      shopMsg(`毛线球不够喵，还差 ${fmt(p.price - S.yarn)} 个`);
      return;
    }
    S.yarn -= p.price;
    S.packs[type] = (S.packs[type] || 0) + 1;
    save();
    renderAll();
    shopMsg(`买到 1 个${p.name}，去「开包」撕开吧喵`, true);
  }

  // ==================== 渲染：仓库 ====================
  const vault = { rarity: '', work: '', name: '', sort: 'total', limit: 48 };
  let workPool = [];
  let namePool = [];

  function rebuildSuggestPools() {
    const ws = new Set();
    const ns = new Set();
    Object.keys(S.owned).forEach((id) => {
      const c = byId.get(id);
      if (!c) return;
      if (c.source) ws.add(c.source);
      if (c.name) ns.add(c.name);
    });
    workPool = Array.from(ws);
    namePool = Array.from(ns);
  }

  function vaultCards() {
    const w = vault.work.trim().toLowerCase();
    const nm = vault.name.trim().toLowerCase();
    const out = [];
    Object.keys(S.owned).forEach((id) => {
      const c = byId.get(id);
      if (!c) return;
      if (vault.rarity && c.rarity !== vault.rarity) return;
      if (w && !(c.source || '').toLowerCase().includes(w)) return;
      if (nm && !(c.name || '').toLowerCase().includes(nm)) return;
      out.push(c);
    });
    if (vault.sort === 'total') out.sort((a, b) => b.total - a.total);
    else if (vault.sort === 'rarity') {
      out.sort((a, b) => RARITY_ORDER.indexOf(b.rarity) - RARITY_ORDER.indexOf(a.rarity) || b.total - a.total);
    } else out.sort((a, b) => a.name.localeCompare(b.name, 'zh-Hans-CN'));
    return out;
  }

  function cellHtml(c) {
    const meta = RARITY[c.rarity];
    return `<div class="cg-cell" data-rarity="${meta.key}" data-id="${esc(c.id)}">
      <div class="cg-cell-art">
        <img src="${imgSrc(c)}" alt="" style="${spriteStyle(c)}" decoding="async">
        <span class="cg-cell-rarity">${meta.label}</span>
      </div>
      <div class="cg-cell-body">
        <div class="cg-cell-name">${esc(c.name)}</div>
        <div class="cg-cell-src">${esc(c.source || '暂无作品')}</div>
        <div class="cg-cell-foot"><span class="cg-cell-total">${c.total}</span><span class="cg-cell-stars">${'★'.repeat(meta.stars)}</span></div>
        <div class="cg-cell-stats">${(c.stats || []).map((s) => `<span title="${esc(s.label)} ${s.value}"><em>${esc(s.label)}</em><b>${s.value}</b></span>`).join('')}</div>
      </div>
    </div>`;
  }

  function renderVault() {
    const grid = $('cg-vault');
    if (!grid) return;
    const list = vaultCards();
    const sub = $('cg-vault-sub');
    if (sub) sub.textContent = `已拥有 ${fmt(Object.keys(S.owned).length)} 张 · 当前条件筛出 ${fmt(list.length)} 张`;
    if (!list.length) {
      grid.innerHTML = `<p class="cg-empty">${Object.keys(S.owned).length ? '没有符合条件的卡牌，换个条件试试喵' : '仓库还是空的，先去抽卡吧喵'}</p>`;
    } else {
      grid.innerHTML = list.slice(0, vault.limit).map(cellHtml).join('');
    }
    const wrap = $('cg-more-wrap');
    const btn = $('cg-more');
    const left = list.length - vault.limit;
    wrap.classList.toggle('hidden', left <= 0);
    if (left > 0) btn.textContent = `加载更多（还有 ${fmt(left)} 张）`;
  }

  function radarSvg(stats) {
    const cx = 80;
    const cy = 50;
    const R = 32;
    const LR = 42.5;
    const ang = (i) => ((-90 + i * 60) * Math.PI) / 180;
    const pt = (r, i) => `${(cx + r * Math.cos(ang(i))).toFixed(1)},${(cy + r * Math.sin(ang(i))).toFixed(1)}`;
    const ring = (r) => Array.from({ length: 6 }, (_, i) => pt(r, i)).join(' ');
    const rings = [0.25, 0.5, 0.75, 1]
      .map((k) => `<polygon class="radar-grid${k === 1 ? ' outer' : ''}" points="${ring(R * k)}"/>`).join('');
    const axes = Array.from({ length: 6 }, (_, i) => {
      const [x, y] = pt(R, i).split(',');
      return `<line class="radar-axis" x1="${cx}" y1="${cy}" x2="${x}" y2="${y}"/>`;
    }).join('');
    const vals = stats.map((s) => s.value || 0);
    const shape = vals.map((v, i) => pt((R * Math.max(0, Math.min(100, v))) / 100, i)).join(' ');
    const dots = vals.map((v, i) => {
      const [x, y] = pt((R * Math.max(0, Math.min(100, v))) / 100, i).split(',');
      return `<circle class="radar-dot" cx="${x}" cy="${y}" r="1.5"/>`;
    }).join('');
    const labels = stats.map((s, i) => {
      const a = ang(i);
      const lx = cx + LR * Math.cos(a);
      const ly = cy + LR * Math.sin(a);
      const anchor = Math.abs(Math.cos(a)) < 0.1 ? 'middle' : Math.cos(a) > 0 ? 'start' : 'end';
      const cls = (s.label || '').length >= 4 ? 'radar-label tight' : 'radar-label';
      return `<text class="${cls}" x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="${anchor}" dy="0.35em">${esc(s.label)}<tspan class="radar-val" dx="1.2">${s.value}</tspan></text>`;
    }).join('');
    return `<svg viewBox="0 0 160 104" aria-hidden="true">${rings}${axes}<polygon class="radar-shape" points="${shape}"/>${dots}${labels}</svg>`;
  }

  async function showDetail(card) {
    await ensureSprites([card]);
    let modal = $('cg-modal');
    if (!modal) {
      modal = document.createElement('div');
      modal.id = 'cg-modal';
      modal.className = 'modal hidden';
      modal.innerHTML = `<div class="modal-mask" id="cg-modal-mask"></div>
        <div class="modal-card cg-modal-card">
          <div class="modal-head">
            <div class="panel-title" id="cg-modal-title">卡牌详情</div>
            <button class="btn btn-ghost btn-sm" id="cg-modal-close" type="button">关闭</button>
          </div>
          <div id="cg-modal-body"></div>
        </div>`;
      document.body.appendChild(modal);
      const hide = () => modal.classList.add('hidden');
      modal.querySelector('#cg-modal-mask').addEventListener('click', hide);
      modal.querySelector('#cg-modal-close').addEventListener('click', hide);
    }
    const meta = RARITY[card.rarity];
    $('cg-modal-body').innerHTML = `<div class="cg-detail" data-rarity="${meta.key}">
      <div class="cg-detail-card">
        <div class="cg-detail-art"><img src="${imgSrc(card)}" alt="" style="${spriteStyle(card)}"></div>
        <div class="cg-front-foot"><span>${meta.label} ${'★'.repeat(meta.stars)}</span><b>${card.total}</b></div>
      </div>
      <div class="cg-detail-info">
        <div class="cg-detail-name">${esc(card.name)}</div>
        <div class="cg-detail-src">${srcText(card.source)}</div>
        <div class="cg-detail-radar">${radarSvg(card.stats)}</div>
        ${card.stats.map((s) => `<div class="cg-stat-row"><span>${esc(s.label)}</span><b>${s.value}</b></div>`).join('')}
        <div class="cg-detail-foot">已拥有 · 再抽到重复的会变成 <b>${meta.yarn} 毛线球</b></div>
        <button class="btn btn-ghost btn-sm cg-report-btn" id="cg-detail-report" type="button">这张卡有问题？点这里反馈</button>
      </div>
    </div>`;
    modal.classList.remove('hidden');
    const rep = $('cg-detail-report');
    if (rep) rep.addEventListener('click', () => { modal.classList.add('hidden'); openFeedback(card); });
  }

  // ==================== 卡牌问题反馈 ====================
  let fbCard = null;
  let fbBound = false;

  function fbMsg(text, ok) {
    const el = $('cg-fb-msg');
    if (!el) return;
    el.textContent = text || '';
    el.classList.toggle('ok', !!ok);
  }

  function openFeedback(card) {
    fbCard = card || null;
    switchSub('feedback');
    const nameEl = $('cg-fb-card');
    if (nameEl) nameEl.value = card ? `${card.name}《${card.source}》` : '';
    fbMsg('');
    const t = $('cg-fb-text');
    if (t) { t.value = ''; t.focus(); }
  }

  function fbBind() {
    if (fbBound) return;
    fbBound = true;
    const btn = $('cg-fb-submit');
    if (btn) btn.addEventListener('click', submitFeedback);
    const clear = $('cg-fb-clear');
    if (clear) clear.addEventListener('click', () => {
      fbCard = null;
      const n = $('cg-fb-card');
      if (n) n.value = '';
      const t = $('cg-fb-text');
      if (t) t.value = '';
      fbMsg('');
    });
    const filter = $('cg-admin-filter');
    if (filter) filter.addEventListener('click', (event) => {
      const btn = event.target.closest('[data-fb-filter]');
      if (!btn) return;
      fbAdmin.filter = btn.dataset.fbFilter;
      filter.querySelectorAll('[data-fb-filter]').forEach((b) => b.classList.toggle('is-active', b === btn));
      renderAdminList();
    });
    const adminList = $('cg-admin-list');
    if (adminList) adminList.addEventListener('click', (event) => {
      const btn = event.target.closest('[data-fb-act]');
      if (!btn) return;
      const id = Number(btn.dataset.fbId);
      const act = btn.dataset.fbAct;
      const input = adminList.querySelector(`[data-fb-reply-for="${id}"]`);
      if (act === 'reply') fbReview(id, { reply: input ? input.value.trim() : '' }, btn);
      else fbReview(id, { status: act }, btn);
    });
  }

  // ---- 管理员处理反馈 ----
  const fbAdmin = { isAdmin: false, items: [], filter: 'pending' };

  function fbTime(ts) {
    const d = new Date((ts || 0) * 1000);
    const p = (n) => String(n).padStart(2, '0');
    return `${d.getMonth() + 1}/${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}`;
  }

  async function loadAdminFeedback() {
    const card = $('cg-admin-card');
    if (!card) return;
    let data = null;
    try {
      const resp = await fetch('/api/cg/feedback');
      if (!resp.ok) { card.classList.add('hidden'); return; }
      data = await resp.json();
    } catch (e) {
      card.classList.add('hidden');
      return;
    }
    if (!data || !data.ok || !data.is_admin) { card.classList.add('hidden'); return; }
    fbAdmin.isAdmin = true;
    fbAdmin.items = data.items || [];
    card.classList.remove('hidden');
    renderAdminList();
  }

  function renderAdminList() {
    const list = $('cg-admin-list');
    const sub = $('cg-admin-sub');
    if (!list) return;
    const pending = fbAdmin.items.filter((it) => it.status === 'pending').length;
    if (sub) sub.textContent = `共 ${fbAdmin.items.length} 条 · 待处理 ${pending} 条`;
    const items = fbAdmin.items.filter((it) => {
      if (fbAdmin.filter === 'pending') return it.status === 'pending';
      if (fbAdmin.filter === 'done') return it.status !== 'pending';
      return true;
    });
    if (!items.length) {
      list.innerHTML = `<p class="cg-empty">${fbAdmin.filter === 'pending' ? '没有待处理的反馈喵' : '这里还是空的喵'}</p>`;
      return;
    }
    list.innerHTML = items.map((it) => {
      const state = it.status === 'approved' ? ['已处理 · 采纳', 'ok']
        : it.status === 'rejected' ? ['已处理 · 忽略', 'off'] : ['待处理', 'wait'];
      const card = it.card_name
        ? `${esc(it.card_name)}${it.source ? `《${esc(it.source)}》` : ''}`
        : '未指明卡牌';
      return `<div class="cg-fb-item">
        <div class="cg-fb-item-head">
          <b>${card}${it.type ? ` · ${esc(it.type)}` : ''}</b>
          <span>${esc(it.nick || '')} · ${fbTime(it.ts)} · <em class="fb-st ${state[1]}">${state[0]}</em></span>
        </div>
        <div class="cg-fb-item-text">${esc(it.text || '')}</div>
        ${it.reply ? `<div class="cg-fb-item-reply">回复：${esc(it.reply)}</div>` : ''}
        <div class="cg-fb-admin-row">
          <button class="btn btn-ghost btn-sm" data-fb-act="approved" data-fb-id="${it.id}" type="button">标记已处理</button>
          <button class="btn btn-ghost btn-sm" data-fb-act="rejected" data-fb-id="${it.id}" type="button">忽略</button>
          ${it.status !== 'pending'
            ? `<button class="btn btn-ghost btn-sm" data-fb-act="pending" data-fb-id="${it.id}" type="button">改回未处理</button>` : ''}
          <input class="cg-fb-reply" data-fb-reply-for="${it.id}" maxlength="300" placeholder="回复内容（可留空）" value="${esc(it.reply || '')}">
          <button class="btn btn-ghost btn-sm" data-fb-act="reply" data-fb-id="${it.id}" type="button">回复</button>
        </div>
      </div>`;
    }).join('');
  }

  async function fbReview(id, body, btn) {
    if (btn) btn.disabled = true;
    const say = (text, ok) => {
      fbMsg(text, ok);
      const el = $('cg-admin-msg');
      if (el) { el.textContent = text || ''; el.classList.toggle('ok', !!ok); }
    };
    try {
      const resp = await fetch('/api/cg/feedback/review', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.assign({ id }, body)),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok) say(data.msg || `处理失败（${resp.status}）喵`);
      else say(body.status === 'pending' ? '已改回待处理喵' : '已处理喵', true);
    } catch (e) {
      say('网络不通，处理失败喵');
    }
    if (btn) btn.disabled = false;
    await loadAdminFeedback();
  }

  function renderFeedback() {
    fbBind();
    loadAdminFeedback();
    const list = $('cg-fb-list');
    if (!list || !S) return;
    if (!S.feedback.length) {
      list.innerHTML = '<p class="cg-empty">还没提过问题喵，卡图、卡名、六维有不对的地方都可以在这里说</p>';
      return;
    }
    list.innerHTML = S.feedback.slice().reverse().map((f) => {
      const d = new Date(f.t);
      const hh = String(d.getHours()).padStart(2, '0');
      const mi = String(d.getMinutes()).padStart(2, '0');
      return `<div class="cg-fb-item">
        <div class="cg-fb-item-head"><b>${esc(f.type)}</b><span>${d.getMonth() + 1}/${d.getDate()} ${hh}:${mi}${f.sent ? ' · 已送到意见栏' : ' · 存在本机'}</span></div>
        ${f.card ? `<div class="cg-fb-item-card">${esc(f.card)}</div>` : ''}
        <div class="cg-fb-item-text">${esc(f.text)}</div>
      </div>`;
    }).join('');
  }

  async function submitFeedback() {
    if (!S) return;
    const typeEl = $('cg-fb-type');
    const nameEl = $('cg-fb-card');
    const textEl = $('cg-fb-text');
    const type = typeEl ? typeEl.value : '其他';
    const cardName = nameEl ? nameEl.value.trim() : '';
    const desc = textEl ? textEl.value.trim() : '';
    if (!desc) { fbMsg('先写一下问题是什么喵'); return; }
    const entry = { t: Date.now(), type, card: cardName, text: desc, sent: false };
    fbMsg('提交中…');
    try {
      const resp = await fetch('/api/cg/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          card_id: fbCard ? fbCard.id : '',
          card_name: cardName,
          source: fbCard ? fbCard.source : '',
          type,
          text: desc,
        }),
      });
      if (resp.ok) {
        entry.sent = true;
        fbMsg('反馈已提交，管理员会来看喵～', true);
      } else if (resp.status === 401) {
        fbMsg('已记在本机：登录网页后再提交一次就能送到管理员那边', true);
      } else {
        fbMsg(`服务器没接住（${resp.status}），先记在本机了喵`);
      }
    } catch (e) {
      fbMsg('网络不通，先记在本机了喵');
    }
    S.feedback.push(entry);
    if (S.feedback.length > 60) S.feedback = S.feedback.slice(-60);
    save();
    if (textEl) textEl.value = '';
    renderFeedback();
  }

  // ==================== 自动补全 ====================
  function setupSuggest(input, box, getPool, onPick) {
    let items = [];
    let active = -1;
    const close = () => {
      box.classList.add('hidden');
      box.innerHTML = '';
      items = [];
      active = -1;
    };
    const render = () => {
      const q = input.value.trim().toLowerCase();
      if (!q) { close(); return; }
      const pool = getPool();
      const starts = [];
      const has = [];
      for (const v of pool) {
        const low = v.toLowerCase();
        if (low.startsWith(q)) { if (starts.length < 12) starts.push(v); }
        else if (low.includes(q) && has.length < 12) has.push(v);
        if (starts.length >= 12 && has.length >= 12) break;
      }
      items = starts.concat(has).slice(0, 12);
      if (!items.length) {
        box.innerHTML = '<div class="cg-sugg-empty">没有匹配，换个关键词喵</div>';
        box.classList.remove('hidden');
        return;
      }
      box.innerHTML = items.map((v, i) => `<div class="cg-sugg-item${i === active ? ' is-active' : ''}" data-idx="${i}">${esc(v)}</div>`).join('');
      box.classList.remove('hidden');
    };
    const pick = (i) => {
      if (items[i] == null) return;
      input.value = items[i];
      close();
      onPick(items[i]);
    };
    input.addEventListener('input', () => { active = -1; render(); onPick(input.value.trim()); });
    input.addEventListener('focus', render);
    input.addEventListener('keydown', (event) => {
      if (box.classList.contains('hidden')) return;
      if (event.key === 'ArrowDown') { active = Math.min(items.length - 1, active + 1); render(); event.preventDefault(); }
      else if (event.key === 'ArrowUp') { active = Math.max(0, active - 1); render(); event.preventDefault(); }
      else if (event.key === 'Enter') { event.preventDefault(); pick(active >= 0 ? active : 0); }
      else if (event.key === 'Escape') close();
    });
    box.addEventListener('mousedown', (event) => {
      const it = event.target.closest('.cg-sugg-item');
      if (!it) return;
      event.preventDefault();
      pick(Number(it.dataset.idx));
    });
    input.addEventListener('blur', () => setTimeout(close, 120));
  }

  // ==================== 汇总渲染 ====================
  function renderAll() {
    if (!S) return;
    renderHeader();
    renderFree();
    renderInv();
    renderHistory();
    renderShop();
    rebuildSuggestPools();
    renderVault();
  }

  // ==================== 事件 ====================
  function switchSub(name) {
    const box = $('cg-subtabs');
    if (box) box.querySelectorAll('.subtab').forEach((b) => b.classList.toggle('is-active', b.dataset.cgsub === name));
    ['open', 'shop', 'vault', 'feedback'].forEach((k) => {
      const pane = $('cgsub-' + k);
      if (pane) pane.classList.toggle('hidden', k !== name);
    });
    if (name === 'vault') { rebuildSuggestPools(); renderVault(); }
    if (name === 'feedback') renderFeedback();
    if (name === 'open') renderInv();
  }

  function bind() {
    const subs = $('cg-subtabs');
    if (subs) {
      subs.addEventListener('click', (event) => {
        const btn = event.target.closest('.subtab');
        if (btn) switchSub(btn.dataset.cgsub);
      });
    }
    const list = $('cg-free-list');
    if (list) {
      list.addEventListener('click', (event) => {
        const btn = event.target.closest('[data-claim]');
        if (btn) claim(btn.dataset.claim);
      });
    }
    const claimAllBtn = $('cg-claim-all');
    if (claimAllBtn) claimAllBtn.addEventListener('click', claimAll);
    const inv = $('cg-inv');
    if (inv) {
      inv.addEventListener('click', (event) => {
        const btn = event.target.closest('[data-open]');
        if (btn && !btn.disabled) startOpen(btn.dataset.open);
      });
    }
    const openAllBtn = $('cg-open-all');
    if (openAllBtn) openAllBtn.addEventListener('click', startOpenAll);
    const shop = $('cg-shop');
    if (shop) {
      shop.addEventListener('click', (event) => {
        const btn = event.target.closest('[data-buy]');
        if (btn && !btn.disabled) buy(btn.dataset.buy);
      });
    }
    const rarSel = $('cg-filter-rarity');
    if (rarSel) {
      rarSel.innerHTML = '<option value="">全部稀有度</option>'
        + RARITY_ORDER.map((k) => `<option value="${k}">${k}</option>`).join('');
      rarSel.addEventListener('change', () => { vault.rarity = rarSel.value; vault.limit = 48; renderVault(); });
    }
    const workInput = $('cg-filter-work');
    if (workInput) {
      setupSuggest(workInput, $('cg-sugg-work'), () => workPool, (v) => {
        vault.work = v;
        vault.limit = 48;
        renderVault();
      });
    }
    const nameInput = $('cg-filter-name');
    if (nameInput) {
      setupSuggest(nameInput, $('cg-sugg-name'), () => namePool, (v) => {
        vault.name = v;
        vault.limit = 48;
        renderVault();
      });
    }
    const reset = $('cg-filter-reset');
    if (reset) {
      reset.addEventListener('click', () => {
        vault.rarity = '';
        vault.work = '';
        vault.name = '';
        vault.limit = 48;
        if (rarSel) rarSel.value = '';
        if (workInput) workInput.value = '';
        if (nameInput) nameInput.value = '';
        renderVault();
      });
    }
    const sortBox = $('cg-sort');
    if (sortBox) {
      sortBox.addEventListener('click', (event) => {
        const btn = event.target.closest('.seg-btn');
        if (!btn) return;
        vault.sort = btn.dataset.sort;
        sortBox.querySelectorAll('.seg-btn').forEach((b) => b.classList.toggle('is-active', b === btn));
        renderVault();
      });
    }
    const more = $('cg-more');
    if (more) more.addEventListener('click', () => { vault.limit += 48; renderVault(); });
    const grid = $('cg-vault');
    if (grid) {
      grid.addEventListener('click', (event) => {
        const cell = event.target.closest('.cg-cell');
        if (!cell) return;
        const card = byId.get(cell.dataset.id);
        if (card) showDetail(card);
      });
    }
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && ovState !== 'hidden') closeOverlay();
    });
    setInterval(() => {
      const pane = $('tab-cardgame');
      if (!pane || pane.classList.contains('hidden')) return;
      tickFree();
    }, 1000);
  }

  // ==================== 对外接口 ====================
  window.CardGame = {
    setOwner(key) {
      const k = key || 'guest';
      if (k === ownerKey && S) return;
      clearTimeout(serverSync.timer);
      serverSync.enabled = false;
      serverSync.key = '';
      serverSync.ready = false;
      serverSync.loading = false;
      serverSync.dirty = false;
      serverSync.inflight = false;
      serverSync.again = false;
      serverSync.needsReload = false;
      ownerKey = k;
      localRev = 0;
      S = load();
      vault.limit = 48;
      renderAll();
      // 登录玩家从服务器拉存档；游客只用本地
      if (isLoggedOwner(k)) beginServerSync(k);
    },
    show() {
      if (!S) S = load();
      loadPool();
      renderAll();
      if (serverSync.enabled && serverSync.ready) refreshFromServer(serverSync.key);
    },
    isReady() { return !!S; },
  };

  bind();
  S = load();
})();
