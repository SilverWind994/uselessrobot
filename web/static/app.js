const loginPanel = document.getElementById('login-panel');
const homePanel = document.getElementById('home-panel');
const pwdPanel = document.getElementById('pwd-panel');
const pwdForm = document.getElementById('pwd-form');
const pwdMsg = document.getElementById('pwd-msg');
const loginForm = document.getElementById('login-form');
const loginMsg = document.getElementById('login-msg');
const btnLogin = document.getElementById('btn-login');

// 游客模式：不用 QQ 号，存档只放在本机浏览器（不能参与猫眼石相关的玩法）
const GUEST_FLAG = 'lineCatGuest';
let isGuest = false;

function setNavTabs(allowed) {
  // 「管理」页单独由管理员身份控制，这里不改
  document.querySelectorAll('#main-nav .nav-tab').forEach((b) => {
    if (b.dataset.tab === 'admin') return;
    b.classList.toggle('hidden', !allowed.includes(b.dataset.tab));
  });
}

async function api(path, options) {
  const resp = await fetch(path, options);
  const data = await resp.json().catch(() => ({}));
  return { status: resp.status, data };
}

function setMsg(text, ok) {
  loginMsg.textContent = text || '';
  loginMsg.classList.toggle('ok', !!ok);
}

function showLogin(notice) {
  isGuest = false;
  pwdPanel.classList.add('hidden');
  loginPanel.classList.remove('hidden');
  homePanel.classList.add('hidden');
  document.getElementById('main-nav').classList.add('hidden');
  document.getElementById('btn-logout').textContent = '登出';
  if (notice) setMsg(notice, false);
}

function showPwd(forced) {
  loginPanel.classList.add('hidden');
  homePanel.classList.add('hidden');
  document.getElementById('main-nav').classList.add('hidden');
  pwdPanel.classList.remove('hidden');
  document.getElementById('btn-pwd-back').classList.toggle('hidden', !!forced);
  document.getElementById('pwd-desc').textContent = forced
    ? '首次登录默认密码就是你的 QQ 号，请先设置一个新密码'
    : '修改网页密码需要先输入原密码';
  pwdMsg.textContent = '';
  pwdForm.reset();
}

function showHome(player) {
  pwdPanel.classList.add('hidden');
  loginPanel.classList.add('hidden');
  homePanel.classList.remove('hidden');
  document.getElementById('player-name').textContent = player.name || player.nick || `玩家${player.qq}`;
  document.getElementById('player-qq').textContent = `QQ ${player.qq}`;
  document.getElementById('player-avatar-wrap').innerHTML = avatarHtml(player, 'avatar-lg');
  document.getElementById('stat-fish').textContent = player.fish;
  document.getElementById('stat-stone').textContent = player.eye_stones;
  document.getElementById('stat-cats').textContent = player.cats;
  document.getElementById('stat-summon').textContent = player.summon_count;
  document.getElementById('stat-signin').textContent = player.signin_total;
  // 「管理」导航页只有管理员可见；普通玩家即使上次停在管理页也要退回远征页
  document.getElementById('nav-admin').classList.toggle('hidden', !player.is_admin);
  document.getElementById('nav-guessfix').classList.toggle('hidden', !player.is_admin);
  if (!player.is_admin && currentTab === 'admin') currentTab = 'expedition';
  isGuest = false;
  localStorage.removeItem(GUEST_FLAG);
  document.getElementById('btn-logout').textContent = '登出';
  document.getElementById('btn-change-pwd').classList.remove('hidden');
  document.getElementById('player-stats').classList.remove('hidden');
  setNavTabs(['expedition', 'games', 'cardgame', 'stock', 'feedback',
    'tournament', 'ucml', 'profile']);
  if (window.CardGame) CardGame.setOwner('qq' + player.qq);
  afterShowHome();
}

function showGuestHome() {
  // 游客：卡牌数据存本机，只能玩卡牌，小游戏需要登录
  isGuest = true;
  pwdPanel.classList.add('hidden');
  loginPanel.classList.add('hidden');
  homePanel.classList.remove('hidden');
  document.getElementById('player-name').textContent = '游客';
  document.getElementById('player-qq').textContent = '存档在本机浏览器 · 只开放卡牌玩法';
  document.getElementById('player-avatar-wrap').innerHTML = '<span class="avatar avatar-fallback avatar-lg">客</span>';
  document.getElementById('player-stats').classList.add('hidden');
  document.getElementById('btn-change-pwd').classList.add('hidden');
  document.getElementById('btn-logout').textContent = '退出游客';
  document.getElementById('nav-admin').classList.add('hidden');
  setNavTabs(['games', 'cardgame']);
  currentTab = 'cardgame';
  if (window.CardGame) CardGame.setOwner('guest');
  afterShowHome();
}

async function refresh() {
  // 先让脚本整体跑完，避免 currentTab 等后面才声明的变量还处在 TDZ
  await Promise.resolve();
  if (localStorage.getItem(GUEST_FLAG) === '1') {
    showGuestHome();
    return;
  }
  const { status, data } = await api('/api/me');
  if (status === 200 && data.ok) {
    if (data.player.must_change_pwd) showPwd(true);
    else showHome(data.player);
  } else {
    showLogin();
  }
}

loginForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  btnLogin.disabled = true;
  setMsg('登录中…', false);
  const { status, data } = await api('/api/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      qq: document.getElementById('input-qq').value.trim(),
      password: document.getElementById('input-pwd').value,
    }),
  });
  btnLogin.disabled = false;
  if (status === 200 && data.ok) {
    document.getElementById('input-pwd').value = '';
    setMsg('');
    if (data.player.must_change_pwd) showPwd(true);
    else showHome(data.player);
  } else {
    setMsg(data.msg || '登录失败喵', false);
  }
});

document.getElementById('btn-logout').addEventListener('click', async () => {
  if (isGuest) {
    localStorage.removeItem(GUEST_FLAG);
    document.getElementById('input-pwd').value = '';
    showLogin('已退出游客模式喵');
    return;
  }
  await api('/api/logout', { method: 'POST' });
  document.getElementById('input-pwd').value = '';
  showLogin('已登出喵');
});

document.getElementById('btn-guest').addEventListener('click', () => {
  localStorage.setItem(GUEST_FLAG, '1');
  setMsg('');
  showGuestHome();
});

// 游客点小游戏入口时给出提示（捕获阶段拦下，不触发各游戏自己的进入逻辑）
document.getElementById('tab-games').addEventListener('click', (event) => {
  if (!isGuest) return;
  const btn = event.target.closest('.game-card .btn');
  if (!btn) return;
  event.preventDefault();
  event.stopPropagation();
  const msg = document.getElementById('games-msg');
  msg.classList.remove('ok');
  msg.textContent = '游客模式只能玩卡牌喵，想联机对战请先登录';
}, true);

document.getElementById('btn-change-pwd').addEventListener('click', () => showPwd(false));
document.getElementById('btn-pwd-back').addEventListener('click', () => refresh());

pwdForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const oldPwd = document.getElementById('pwd-old').value;
  const newPwd = document.getElementById('pwd-new').value;
  const newPwd2 = document.getElementById('pwd-new2').value;
  if (newPwd !== newPwd2) {
    pwdMsg.textContent = '两次输入的新密码不一致喵';
    return;
  }
  pwdMsg.textContent = '提交中…';
  const { status, data } = await api('/api/change_password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ old: oldPwd, new: newPwd }),
  });
  if (status === 200 && data.ok) {
    pwdForm.reset();
    pwdMsg.textContent = '';
    await refresh();
  } else {
    pwdMsg.textContent = data.msg || '修改失败喵';
  }
});

refresh();

// ==================== Farkle 网页版 ====================

const fkPanel = document.getElementById('farkle-panel');
const fkLobby = document.getElementById('fk-lobby');
const fkRoom = document.getElementById('fk-room');
const fkRooms = document.getElementById('fk-rooms');
const fkLobbyMsg = document.getElementById('fk-lobby-msg');
const fkToast = document.getElementById('fk-toast');

const PIPS = {
  1: [4], 2: [0, 8], 3: [0, 4, 8],
  4: [0, 2, 6, 8], 5: [0, 2, 4, 6, 8], 6: [0, 2, 3, 5, 6, 8],
};

let fkCode = null;
let fkState = null;
let fkSig = null;
let fkHandSig = null;
let fkLastPhase = null;
let fkSelected = new Set();
let fkLobbyTimer = null;
let fkRoomTimer = null;
let fkToastTimer = null;
let fkBustSeq = null;
let fkBustTimer = null;
let fkBustQueue = [];
let fkShowingBust = false;

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function avatarHtml(row, cls) {
  // 圆形头像：有上传图片就用图片，没有则用昵称首字回退
  const name = (row && (row.name || row.nick)) || '';
  const avatar = row && row.avatar;
  const extra = cls ? ` ${cls}` : '';
  if (avatar) {
    return `<span class="avatar${extra}"><img src="${esc(avatar)}" alt="" loading="lazy"></span>`;
  }
  const ch = Array.from(String(name).trim())[0] || '喵';
  return `<span class="avatar avatar-fallback${extra}">${esc(ch)}</span>`;
}

function fkMsg(text, ok) {
  fkToast.textContent = text || '';
  fkToast.classList.toggle('ok', !!ok);
  clearTimeout(fkToastTimer);
  if (text) fkToastTimer = setTimeout(() => { fkToast.textContent = ''; }, 4000);
}

function fmtOpen(bid) {
  const v = -bid;
  return (v >= 0 ? '+' : '') + v;
}

function dieEl(die, opts) {
  opts = opts || {};
  const el = document.createElement('div');
  el.className = 'die' + (opts.small ? ' small' : '')
    + (opts.selectable ? ' selectable' : '') + (opts.selected ? ' sel' : '');
  el.style.background = die.fill;
  el.style.borderColor = die.outline;
  if (die.kind === 'd20' && die.raw) {
    el.classList.add('d20');
    el.style.display = 'flex';
    el.style.flexDirection = 'column';
    el.style.alignItems = 'center';
    el.style.justifyContent = 'center';
    const big = document.createElement('span');
    big.className = 'd20-face';
    big.textContent = String(die.raw);
    el.appendChild(big);
    if (die.value) {
      const sub = document.createElement('span');
      sub.className = 'd20-sub';
      sub.textContent = '=' + die.value;
      el.appendChild(sub);
    }
    return el;
  }
  if (die.wild || die.even_wild || !die.value) {
    el.style.display = 'flex';
    el.style.alignItems = 'center';
    el.style.justifyContent = 'center';
    const span = document.createElement('span');
    span.className = die.wild || die.even_wild ? 'wild' : 'blank';
    span.textContent = die.even_wild ? '8万' : (die.wild ? '万' : '?');
    el.appendChild(span);
    return el;
  }
  const lit = new Set(PIPS[die.value] || []);
  for (let i = 0; i < 9; i++) {
    const cell = document.createElement('div');
    cell.className = 'cell';
    if (lit.has(i)) {
      const pip = document.createElement('span');
      pip.className = 'pip';
      cell.appendChild(pip);
    }
    el.appendChild(cell);
  }
  return el;
}

function fkToggle(id, show) {
  document.getElementById(id).classList.toggle('hidden', !show);
}

async function enterFarkle() {
  loginPanel.classList.add('hidden');
  homePanel.classList.add('hidden');
  pwdPanel.classList.add('hidden');
  fkPanel.classList.remove('hidden');
  fkLobby.classList.remove('hidden');
  fkRoom.classList.add('hidden');
  fkCode = null;
  fkLobbyMsg.textContent = '';
  loadLoadouts();
  const { status, data } = await api('/api/farkle/mine');
  if (status === 401) { fkPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 200 && data.ok && data.code) { enterRoom(data.code); return; }
  await refreshRooms();
  loadBotRank();
  loadDumbWeek();
  clearInterval(fkRoomTimer);
  fkLobbyTimer = setInterval(refreshRooms, 2500);
}

function backToLobby() {
  clearInterval(fkRoomTimer);
  fkRoomTimer = null;
  fkCode = null;
  fkLastPhase = null;
  hideChat('fk');
  fkRoom.classList.add('hidden');
  fkLobby.classList.remove('hidden');
  refreshRooms();
  loadBotRank();
  loadDumbWeek();
  clearInterval(fkLobbyTimer);
  fkLobbyTimer = setInterval(refreshRooms, 2500);
}

async function refreshRooms() {
  const { status, data } = await api('/api/farkle/rooms');
  if (status === 401) { clearInterval(fkLobbyTimer); fkPanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  fkRooms.innerHTML = '';
  if (!data.rooms.length) {
    const p = document.createElement('p');
    p.className = 'room-empty';
    p.textContent = '还没有房间，创建一个等对手来吧';
    fkRooms.appendChild(p);
    return;
  }
  data.rooms.forEach((r) => {
    const row = document.createElement('div');
    row.className = 'room-row';
    const ongoing = r.phase !== 'waiting';
    const meta = document.createElement('div');
    meta.className = 'room-meta';
    meta.innerHTML = (ongoing ? '<span class="room-stone">对局中</span> · ' : '')
      + (r.bot ? `${esc(r.bot_name || '人机局')} · ` : '')
      + `目标 ${r.target} 分 · `
      + (r.stones > 0 ? `<span class="room-stone">猫眼石 ${r.stones}</span>` : '普通局')
      + ` · 房间号 ${esc(r.code)}`;
    const host = document.createElement('div');
    host.className = 'room-host';
    host.textContent = ongoing ? (r.players || []).join(' vs ') : r.host;
    const btn = document.createElement('button');
    btn.className = 'btn btn-primary btn-sm';
    btn.textContent = ongoing ? '观战' : '加入';
    btn.addEventListener('click', () => (ongoing ? spectateRoom(r.code) : joinRoom(r.code)));
    row.appendChild(host);
    row.appendChild(meta);
    row.appendChild(btn);
    fkRooms.appendChild(row);
  });
}

async function createRoom() {
  fkLobbyMsg.textContent = '';
  const target = document.getElementById('fk-target').value;
  const on = document.getElementById('fk-stones-on').checked;
  const stones = on ? document.getElementById('fk-stones').value : 0;
  const { status, data } = await api('/api/farkle/create', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ target: target, stones: stones }),
  });
  if (status === 200 && data.ok) enterRoom(data.code);
  else fkLobbyMsg.textContent = data.msg || '创建失败喵';
}

async function startBotGame(dumb = false) {
  const msg = document.getElementById(dumb ? 'fk-dumb-msg' : 'fk-bot-msg');
  const target = dumb ? 4000 : document.getElementById('fk-bot-target').value;
  const stones = dumb ? 0 : document.getElementById('fk-bot-stones').value;
  msg.textContent = '';
  const { status, data } = await api('/api/farkle/bot', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ target: target, stones: stones, dumb: dumb }),
  });
  if (status === 200 && data.ok) enterRoom(data.code);
  else msg.textContent = data.msg || '开局失败喵';
}

async function loadLoadouts() {
  const box = document.getElementById('fk-loadouts');
  const { status, data } = await api('/api/farkle/loadouts');
  if (status !== 200 || !data.ok) return;
  box.innerHTML = data.loadouts.map((l) => {
    const parts = String(l.desc || '').split('｜');
    const comp = parts[0] || '';
    const effect = parts[1] || '无特效，与普通骰一致';
    return `<div class="loadout-row">
      <span class="loadout-name">${esc(comp)}</span>
      <span class="loadout-desc">${esc(effect)}</span>
    </div>`;
  }).join('');
}

async function loadBotRank() {
  const box = document.getElementById('fk-bot-rank');
  const { status, data } = await api('/api/farkle/bot_rank');
  if (status === 401) { fkPanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  const rows = data.rows.map((r, i) => `
    <div class="rank-row">
      <span class="rank-no">${i + 1}</span>
      ${avatarHtml(r)}
      <span class="rank-name">${esc(r.name)}</span>
      <span class="rank-val">${r.wins} 胜 ${r.losses} 负</span>
      <span class="rank-reward">胜率 ${(r.rate * 100).toFixed(1)}% · 净 ${r.net > 0 ? '+' : ''}${r.net}</span>
    </div>`).join('');
  const mine = data.mine
    ? `<p class="hint">你的战绩：${data.mine.wins} 胜 ${data.mine.losses} 负（胜率 ${(data.mine.rate * 100).toFixed(1)}%）· 净 ${data.mine.net > 0 ? '+' : ''}${data.mine.net} 猫眼石</p>`
    : '<p class="hint">你还没有对战记录，挑战一次机器人吧</p>';
  box.innerHTML = (rows || '<p class="room-empty">还没有人对战过机器人喵</p>') + mine;
}

async function loadDumbWeek() {
  const box = document.getElementById('fk-dumb-week');
  const { status, data } = await api('/api/farkle/dumb_week');
  if (status === 401) { fkPanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  document.getElementById('fk-dumb-week-sub').textContent = data.new_rule
    ? `本周（${data.week}）· 排行依据：${data.basis} · 前 ${data.reward_games} 局每局 ${data.play_reward} 鱼干，赢局再 +${data.win_reward} · 周三 00:00 刷新`
    : `本周（${data.week}）· 排行依据：${data.basis} · 满 ${data.min_games} 局才领奖 · 周三 00:00 刷新`;
  const rows = data.rows.map((r) => `
    <div class="rank-row">
      <span class="rank-no">${r.rank}</span>
      ${avatarHtml(r)}
      <span class="rank-name">${esc(r.name)}</span>
      <span class="rank-val">${r.wins} 胜 ${r.losses} 负（${r.games} 局）· 胜率 ${(r.rate * 100).toFixed(1)}%</span>
      <span class="rank-reward">${data.new_rule ? `已领 ${r.earned} 鱼干` : `奖励 ${r.reward} 鱼干`}</span>
    </div>`).join('');
  const restRows = (data.rest || []).map((r) => `
    <div class="rank-row">
      <span class="rank-no">—</span>
      ${avatarHtml(r)}
      <span class="rank-name">${esc(r.name)}</span>
      <span class="rank-val">${r.wins} 胜 ${r.losses} 负（${r.games} 局）· 胜率 ${(r.rate * 100).toFixed(1)}%</span>
      <span class="rank-reward">不满 ${data.min_games} 局，${data.new_rule ? '不计入排名' : '不领奖'}</span>
    </div>`).join('');
  const restBlock = restRows
    ? `<p class="hint">本周不满 ${data.min_games} 局（${data.new_rule ? '不计入排名' : '不参与领奖'}）</p>${restRows}`
    : '';
  const leftText = data.new_rule
    ? (data.mine.left > 0 ? `，还能领 ${data.mine.left} 局奖励` : '，本周奖励局数已打满')
    : (data.mine.left > 0 ? `，还差 ${data.mine.left} 局上榜` : '，已上榜');
  const mine = data.mine
    ? `<p class="hint">你对${data.name}：${data.mine.wins} 胜 ${data.mine.losses} 负（${data.mine.games} 局）`
      + `${leftText}${data.new_rule ? ` · 已领 ${data.mine.earned} 鱼干` : ''}</p>`
    : `<p class="hint">你本周还没和${data.name}对战过，挑战一次吧</p>`;
  const note = data.new_rule
    ? `<p class="hint">每局打完即时到账：每局 ${data.play_reward} 鱼干，赢局再 +${data.win_reward}`
      + `（每周前 ${data.reward_games} 局，全胜最多 `
      + `${data.reward_games * (data.play_reward + data.win_reward)}），不用等下周</p>`
    : `<p class="hint">每周按胜率排名发鱼干：第1名 ${data.rewards[0]}，逐名 -100，`
      + `发到第 ${data.rewards.length} 名 ${data.rewards[data.rewards.length - 1]}；同分并列领同一档</p>`;
  const empty = `<p class="room-empty">本周还没有人打满 ${data.min_games} 局，去挑战吧</p>`;
  box.innerHTML = (rows || empty) + restBlock + mine + note;
}

document.getElementById('btn-fk-bot').addEventListener('click', () => startBotGame(false));
document.getElementById('btn-fk-dumb').addEventListener('click', () => startBotGame(true));
document.getElementById('btn-fk-bot-rank').addEventListener('click', loadBotRank);
document.getElementById('btn-fk-dumb-week').addEventListener('click', loadDumbWeek);

async function joinRoom(code) {
  fkLobbyMsg.textContent = '';
  const { status, data } = await api('/api/farkle/join', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: code }),
  });
  if (status === 200 && data.ok) enterRoom(data.code);
  else fkLobbyMsg.textContent = data.msg || '加入失败喵';
}

function spectateRoom(code) {
  // 观战不加入对局，直接进入只读视图
  fkLobbyMsg.textContent = '';
  enterRoom(code);
}

async function cancelRoom() {
  if (!fkCode) return;
  const { status, data } = await api('/api/farkle/cancel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: fkCode }),
  });
  if (status === 200 && data.ok) backToLobby();
  else fkMsg(data.msg || '取消失败喵');
}

async function fkAct(action, extra) {
  if (!fkCode) return;
  const body = Object.assign({ code: fkCode, action: action }, extra || {});
  const { status, data } = await api('/api/farkle/action', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (status === 200 && data.ok) {
    fkSig = fkSignature(data.room);
    renderRoom(data.room);
  } else {
    fkMsg(data.msg || '操作失败喵');
  }
}

function fkSignature(r) {
  return JSON.stringify([
    r.phase, r.turn, r.auction,
    r.players.map((p) => p.total),
    r.hand.map((d) => d.kind + ':' + d.value),
    r.locked.map((d) => d.kind + ':' + d.value),
    r.turn_score, r.winner, r.log.length, r.bust_seq,
  ]);
}

// 开司骰每次掷出都必须计分，网页端始终帮玩家选中
function fkKaijiIndices(state) {
  const out = [];
  (state.hand || []).forEach((d, i) => { if (d.kind === 'kaiji') out.push(i); });
  return out;
}

// 三张及以上同点却只选了一部分时提示确认，避免少点一下白白少分
function fkPartialTripleWarn() {
  const state = fkState;
  if (!state || state.phase !== 'keep') return '';
  const counts = {};
  const picked = {};
  (state.hand || []).forEach((d, i) => {
    if (d.wild) return;      // 恶魔骰的万能面不按点数统计
    const v = d.value;
    if (!v) return;
    counts[v] = (counts[v] || 0) + 1;
    if (fkSelected.has(i)) picked[v] = (picked[v] || 0) + 1;
  });
  const warns = [];
  Object.keys(counts).forEach((v) => {
    const total = counts[v];
    const sel = picked[v] || 0;
    if (total >= 3 && sel > 0 && sel < total) {
      warns.push(`${v} 有 ${total} 颗，只选了 ${sel} 颗`);
    }
  });
  if (!warns.length) return '';
  return `${warns.join('；')}。\n三张及以上同点一起锁定分数更高，确定要这样锁吗？`;
}

async function enterRoom(code) {
  clearInterval(fkLobbyTimer);
  fkLobbyTimer = null;
  fkCode = code;
  fkState = null;
  fkSig = null;
  fkHandSig = null;
  fkSelected = new Set();
  fkBustSeq = null;
  clearTimeout(fkBustTimer);
  fkBustTimer = null;
  fkBustQueue = [];
  fkShowingBust = false;
  fkLobby.classList.add('hidden');
  fkRoom.classList.remove('hidden');
  showChat('fk');
  buildRoomDom();
  await pollRoom();
  clearInterval(fkRoomTimer);
  fkRoomTimer = setInterval(pollRoom, 1200);
}

async function pollRoom() {
  const code = fkCode;
  if (!code) return;
  const { status, data } = await api('/api/farkle/state?code=' + encodeURIComponent(code));
  if (code !== fkCode) return;   // 已离开或换了房间，丢弃旧响应
  if (status === 401) { clearInterval(fkRoomTimer); fkPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 404) {
    fkMsg('房间已结束喵');
    backToLobby();
    return;
  }
  if (status !== 200 || !data.ok) return;
  const s = fkSignature(data.room);
  if (s !== fkSig) {
    fkSig = s;
    renderRoom(data.room);
  }
  renderChat('fk', data.room.chat);
}

function buildRoomDom() {
  fkRoom.innerHTML = `
    <div id="fk-bust-alert" class="fk-bust-alert hidden"></div>

    <div class="card fk-head">
      <div class="fk-head-top">
        <div class="fk-title">Farkle · 目标 <span id="fk-target-show"></span> 分<span id="fk-stones-show"></span></div>
        <div class="fk-head-right">
          <div class="fk-code">房间号 <b id="fk-code-show"></b></div>
          <div id="fk-spectate-badge" class="fk-spectate hidden">观战中</div>
        </div>
      </div>
      <div id="fk-players" class="fk-players"></div>
    </div>

    <div id="fk-waiting" class="card fk-card hidden">
      <div class="fk-info">等待另一位玩家加入……把房间号 <b id="fk-wait-code"></b> 发给对手即可</div>
      <div class="actions"><button id="fk-cancel" class="btn btn-ghost btn-sm">解散房间</button></div>
    </div>

    <div id="fk-auction" class="card fk-card hidden">
      <div class="panel-title">先手拍卖</div>
      <div id="fk-seat" class="fk-seat"></div>
      <div id="fk-auction-info" class="fk-info"></div>
      <div id="fk-auction-actions" class="actions">
        <input id="fk-bid-input" type="number" step="50" placeholder="出价（50 的倍数，可为负）">
        <button id="fk-bid" class="btn btn-primary btn-sm">出价</button>
        <button id="fk-accept" class="btn btn-ghost btn-sm">接受</button>
        <span id="fk-auction-hint" class="hint"></span>
      </div>
    </div>

    <div id="fk-table" class="card fk-card hidden">
      <div class="fk-table-top">
        <div id="fk-turn-label" class="fk-turn"></div>
        <div id="fk-score" class="fk-score"></div>
      </div>
      <div id="fk-locked-label" class="locked-label hidden">已锁定</div>
      <div id="fk-locked" class="dice-row locked"></div>
      <div id="fk-hand" class="dice-row"></div>
      <div id="fk-shakuni" class="actions hidden"></div>
      <div id="fk-table-actions" class="actions">
        <button id="fk-lock" class="btn btn-primary btn-sm">锁定选中</button>
        <button id="fk-roll" class="btn btn-ghost btn-sm">继续掷</button>
        <button id="fk-reroll-float" class="btn btn-ghost btn-sm hidden">重投浮骰</button>
        <button id="fk-bank" class="btn btn-ghost btn-sm">入账</button>
        <span id="fk-table-hint" class="hint"></span>
      </div>
    </div>

    <div id="fk-result" class="card fk-result hidden"></div>

    <div class="card fk-card">
      <div class="panel-title">对局记录</div>
      <div id="fk-log" class="log"></div>
    </div>

    <div class="actions">
      <button id="fk-surrender" class="btn btn-ghost btn-sm">投降</button>
      <button id="fk-back-lobby" class="btn btn-ghost btn-sm">返回大厅</button>
    </div>`;

  document.getElementById('fk-bid').addEventListener('click', () => {
    const el = document.getElementById('fk-bid-input');
    const v = el.value.trim();
    // 留空 = 交给后端按「对方出价 + 50」补默认值
    fkAct('bid', { value: v });
    if (v === '') { delete el.dataset.forBid; }
  });
  document.getElementById('fk-accept').addEventListener('click', () => fkAct('accept'));
  document.getElementById('fk-lock').addEventListener('click', () => {
    if (!fkSelected.size) { fkMsg('先点选要锁定的骰子喵'); return; }
    const warn = fkPartialTripleWarn();
    if (warn && !window.confirm(warn)) return;
    fkAct('lock', { indices: Array.from(fkSelected) });
  });
  document.getElementById('fk-roll').addEventListener('click', () => fkAct('roll'));
  document.getElementById('fk-reroll-float').addEventListener('click', () => fkAct('reroll_float'));
  document.getElementById('fk-bank').addEventListener('click', () => fkAct('bank'));
  document.getElementById('fk-surrender').addEventListener('click', () => {
    if (window.confirm('确定投降吗？对方将直接获胜喵')) fkAct('surrender');
  });
  document.getElementById('fk-cancel').addEventListener('click', cancelRoom);
  document.getElementById('fk-back-lobby').addEventListener('click', backToLobby);
}

function renderRoom(state) {
  fkState = state;
  document.getElementById('fk-target-show').textContent = state.target;
  document.getElementById('fk-stones-show').textContent = state.stones > 0 ? ` · 猫眼石 ${state.stones}` : '';
  document.getElementById('fk-code-show').textContent = state.code;
  const waitCode = document.getElementById('fk-wait-code');
  if (waitCode) waitCode.textContent = state.code;

  const handSig = state.hand.map((d) => d.kind + ':' + d.value).join(',');
  // 带上轮次与阶段：换人或进入锁定阶段时即使骰面相同也要重新预选
  const presetKey = state.turn + '|' + state.phase + '|' + handSig;
  if (presetKey !== fkHandSig) {
    fkHandSig = presetKey;
    // 只在本人的锁定阶段预选：开司骰永久选中，其余用服务端推荐（全选 / 400 分以上最高分 / 唯一选法）
    const preset = state.phase === 'keep' && state.is_turn;
    fkSelected = preset
      ? new Set([...(state.suggest || []), ...fkKaijiIndices(state)])
      : new Set();
  }

  renderPlayers(state);

  const isWaiting = state.phase === 'waiting';
  const isAuction = state.phase === 'auction';
  const isPlay = state.phase === 'keep' || state.phase === 'decide'
    || state.phase === 'shakuni';
  const isOver = state.phase === 'finished';

  fkToggle('fk-waiting', isWaiting);
  fkToggle('fk-auction', isAuction);
  fkToggle('fk-table', isPlay);
  fkToggle('fk-result', isOver);

  // 观战者：只读，隐藏所有操作入口
  const spectator = !state.is_player;
  document.getElementById('fk-spectate-badge').classList.toggle('hidden', !spectator);
  document.getElementById('fk-auction-actions').classList.toggle('hidden', spectator);
  document.getElementById('fk-table-actions').classList.toggle('hidden', spectator);
  document.getElementById('fk-surrender').classList.toggle('hidden', isWaiting || isOver || spectator);
  if (isWaiting) {
    document.getElementById('fk-cancel').classList.toggle('hidden', state.my_index !== 0);
  }
  if (isAuction) renderAuction(state);
  if (isPlay) renderTable(state);
  if (isOver) renderResult(state);
  if (isOver && fkLastPhase !== 'finished') loadDumbWeek();
  fkLastPhase = state.phase;
  renderLog(state);
  notifyBust(state);
}

function renderPlayers(state) {
  const wrap = document.getElementById('fk-players');
  wrap.innerHTML = '';
  state.players.forEach((p, i) => {
    const div = document.createElement('div');
    div.className = 'fk-player'
      + (i === state.turn && state.phase !== 'finished' && state.phase !== 'auction' ? ' active' : '')
      + (i === state.my_index ? ' you' : '');
    div.innerHTML = `<div class="pname">${esc(p.name)}${i === state.my_index ? '（你）' : ''}</div>`
      + `<div class="pmeta">骰组：${esc(p.dice_desc)}</div>`
      + `<div class="ptotal">${p.total} 分</div>`;
    wrap.appendChild(div);
  });
}

function renderAuction(state) {
  const au = state.auction || {};
  const seat = document.getElementById('fk-seat');
  seat.innerHTML = '';
  (state.seat || []).forEach((desc, i) => {
    const d = document.createElement('div');
    d.textContent = (i === 0 ? '先手位：' : '后手位：') + desc;
    seat.appendChild(d);
  });

  const curIdx = au.turn;
  const cur = state.players[curIdx] || {};
  const holder = au.holder != null ? state.players[au.holder] : null;
  const info = document.getElementById('fk-auction-info');
  if (au.bid == null) {
    info.innerHTML = `<b>${esc(cur.name)}</b> 先出价：出价越高的越有资格拿先手`;
  } else {
    info.innerHTML = `当前最高出价 <b>${au.bid}</b>（<b>${esc(holder.name)}</b> 若成交即先手，`
      + `以 <b>${fmtOpen(au.bid)}</b> 分开局）；接受方为后手、0 分开局`;
  }

  const mine = state.my_index >= 0 && state.my_index === curIdx;
  const bidInput = document.getElementById('fk-bid-input');
  bidInput.disabled = !mine;
  document.getElementById('fk-bid').disabled = !mine;
  document.getElementById('fk-accept').disabled = !mine || au.bid == null;
  // 默认出价 = 对方出价 + 50：轮到本人且对方出价变化时自动填好，直接点「出价」即可
  if (mine && au.bid != null && bidInput.dataset.forBid !== String(au.bid)) {
    bidInput.value = au.bid + 50;
    bidInput.dataset.forBid = String(au.bid);
  }
  document.getElementById('fk-auction-hint').textContent = mine
    ? (au.bid == null
        ? '正数 = 拿先手但以该负分开局；负数 = 拿先手反而以正分开局'
        : `出价高于当前最高出价；留空直接「出价」= 默认加到 ${au.bid + 50}；或点「接受」让出先手`)
    : '等待对方出价……';
}

function renderTable(state) {
  const p = state.players[state.turn] || {};
  const myTurn = state.is_turn;
  const label = document.getElementById('fk-turn-label');
  if (state.phase === 'shakuni') {
    label.textContent = myTurn
      ? '轮到你：选择沙恭尼骰的点数'
      : `${p.name} 正在选择沙恭尼点数……`;
  } else if (state.phase === 'keep') {
    label.textContent = myTurn ? '轮到你：点选计分骰后锁定' : `${p.name} 正在锁定骰子……`;
  } else {
    label.textContent = myTurn ? '轮到你：继续掷 或 入账' : `${p.name} 正在决定……`;
  }
  label.classList.toggle('waiting', !myTurn);
  document.getElementById('fk-score').textContent = `本回合 ${state.turn_score} 分`;

  const lockedWrap = document.getElementById('fk-locked');
  lockedWrap.innerHTML = '';
  document.getElementById('fk-locked-label').classList.toggle('hidden', !state.locked.length);
  state.locked.forEach((d) => lockedWrap.appendChild(dieEl(d, { small: true })));

  const canSelect = state.phase === 'keep' && myTurn;
  const handWrap = document.getElementById('fk-hand');
  handWrap.innerHTML = '';
  state.hand.forEach((d, i) => {
    if (canSelect && d.kind === 'kaiji') fkSelected.add(i);
    const el = dieEl(d, { selectable: canSelect, selected: fkSelected.has(i) });
    if (canSelect) {
      el.addEventListener('click', () => {
        if (d.kind === 'kaiji') { fkSelected.add(i); renderRoom(fkState); return; }
        if (fkSelected.has(i)) fkSelected.delete(i);
        else fkSelected.add(i);
        renderRoom(fkState);
      });
    }
    handWrap.appendChild(el);
  });

  const isKeep = state.phase === 'keep';
  const isDecide = state.phase === 'decide';
  const isShakuni = state.phase === 'shakuni';
  const canBank = isDecide && state.can_bank !== false;
  const lockBtn = document.getElementById('fk-lock');
  const rollBtn = document.getElementById('fk-roll');
  const bankBtn = document.getElementById('fk-bank');
  const rerollBtn = document.getElementById('fk-reroll-float');
  const floatInHand = (state.hand || []).some(d => d.kind === 'float');
  const canRerollFloat = isKeep && floatInHand && state.can_reroll_float !== false;
  lockBtn.classList.toggle('hidden', !isKeep);
  rollBtn.classList.toggle('hidden', !isDecide);
  bankBtn.classList.toggle('hidden', !canBank);
  rerollBtn.classList.toggle('hidden', !(isKeep && floatInHand));
  lockBtn.disabled = !myTurn || !fkSelected.size;
  rollBtn.disabled = !myTurn;
  bankBtn.disabled = !myTurn || !canBank;
  rerollBtn.disabled = !myTurn || !canRerollFloat;
  rerollBtn.textContent = canRerollFloat ? '重投浮骰' : '本次已重投';

  const shakuniBox = document.getElementById('fk-shakuni');
  shakuniBox.classList.toggle('hidden', !isShakuni);
  if (isShakuni) {
    shakuniBox.innerHTML = '';
    if (myTurn) {
      const tip = document.createElement('span');
      tip.textContent = '选择沙恭尼点数：';
      shakuniBox.appendChild(tip);
      for (let face = 1; face <= 6; face += 1) {
        const btn = document.createElement('button');
        btn.className = 'btn btn-primary btn-sm';
        btn.textContent = face;
        btn.addEventListener('click', () => fkAct('choose_shakuni', { face }));
        shakuniBox.appendChild(btn);
      }
    } else {
      shakuniBox.textContent = '等待对方选择沙恭尼点数……';
    }
  }

  let hint;
  if (!myTurn) {
    hint = '等待对方行动……';
  } else if (isShakuni) {
    hint = '先选沙恭尼骰的点数，再摇剩下 2 颗普通骰';
  } else if (isKeep && floatInHand) {
    hint = state.float_used
      ? '浮骰本次已重投过，不能再次重投；锁定后继续掷会重新获得一次'
      : '可点「重投浮骰」免费重投它一次；也可先锁定计分骰';
  } else if (isKeep) {
    hint = state.suggest_score != null
      ? '已按最优组合预选，可直接「锁定选中」，也可手动增减'
      : '选中后点「锁定选中」';
  } else if (isDecide && !canBank) {
    hint = '赌怪骰还在桌上，必须先锁定它才能入账';
  } else {
    hint = '掷有爆骰风险，入账则收下本回合分';
  }
  document.getElementById('fk-table-hint').textContent = hint;
}

function renderResult(state) {
  const winner = state.players.find((p) => p.qq === state.winner);
  const lines = [`🏆 ${winner ? winner.name : '?'} 获胜！`];
  state.players.forEach((p) => lines.push(`${p.name}：${p.total} 分`));
  (state.settle_lines || []).forEach((l) => lines.push(l));
  const box = document.getElementById('fk-result');
  box.innerHTML =
    '<div class="panel-title">对局结束</div>'
    + lines.map((l) => `<div class="line">${esc(l)}</div>`).join('')
    + rematchButton('fk', state.is_player);
  bindRematch(box, 'fk', rematchFk);
}

function renderLog(state) {
  const box = document.getElementById('fk-log');
  box.innerHTML = '';
  state.log.forEach((l) => {
    const d = document.createElement('div');
    d.textContent = l;
    if (l.includes('爆骰')) d.className = 'bust';
    box.appendChild(d);
  });
  box.scrollTop = box.scrollHeight;
}

// 爆骰后立刻换手重掷，新骰子一出来上一把就看不见了，单独弹提示
function notifyBust(state) {
  const seq = state.bust_seq || 0;
  if (fkBustSeq == null || seq <= fkBustSeq) {
    fkBustSeq = seq;
    return;
  }
  const missed = seq - fkBustSeq;
  fkBustSeq = seq;
  // 两次轮询之间可能连续爆骰（例如机器人接手后立刻爆），逐条入队
  const lines = [];
  const log = state.log || [];
  for (let i = log.length - 1; i >= 0 && lines.length < missed; i--) {
    if (log[i].includes('爆骰')) lines.unshift(log[i]);
  }
  if (!lines.length) lines.push('本回合分数作废');
  fkBustQueue.push(...lines);
  // 机器人可能连续爆骰，队列最多留 4 条，保证自己的爆骰不会被挤掉
  while (fkBustQueue.length > 4) fkBustQueue.shift();
  showNextBust();
}

// 逐条显示爆骰提示：看完一条再弹下一条，避免机器人的爆骰瞬间盖掉玩家的
function showNextBust() {
  if (fkShowingBust) return;
  const box = document.getElementById('fk-bust-alert');
  if (!box) { fkBustQueue = []; return; }
  const text = fkBustQueue.shift();
  if (text == null) return;
  fkShowingBust = true;
  box.textContent = '💥 ' + text;
  box.classList.remove('hidden');
  // 重置动画，连续爆骰时也能重新弹出
  box.style.animation = 'none';
  void box.offsetWidth;
  box.style.animation = '';
  clearTimeout(fkBustTimer);
  fkBustTimer = setTimeout(() => {
    box.classList.add('hidden');
    fkShowingBust = false;
    if (fkBustQueue.length) fkBustTimer = setTimeout(showNextBust, 350);
  }, 3200);
}

document.getElementById('btn-farkle').addEventListener('click', enterFarkle);
document.getElementById('btn-fk-back').addEventListener('click', () => {
  closeGamePanels();
  refresh();
});
document.getElementById('fk-stones-on').addEventListener('change', (e) => {
  document.getElementById('fk-stones').disabled = !e.target.checked;
});
document.getElementById('btn-fk-create').addEventListener('click', createRoom);

// ==================== 快艇骰子 网页版 ====================

const yzPanel = document.getElementById('yahtzee-panel');
const yzLobby = document.getElementById('yz-lobby');
const yzRoom = document.getElementById('yz-room');
const yzRooms = document.getElementById('yz-rooms');
const yzLobbyMsg = document.getElementById('yz-lobby-msg');
const yzToast = document.getElementById('yz-toast');

const YZ_MAX_ROLL = 3;

let yzCode = null;
let yzState = null;
let yzSig = null;
let yzDiceSig = null;
let yzSelected = new Set();
let yzLobbyTimer = null;
let yzRoomTimer = null;
let yzToastTimer = null;
// 操作在途时递增，用来丢弃比操作更早发出的轮询响应，避免画面先跳新状态又闪回旧状态
let yzBarrier = 0;
let yzBusy = false;

function yzMsg(text, ok) {
  yzToast.textContent = text || '';
  yzToast.classList.toggle('ok', !!ok);
  clearTimeout(yzToastTimer);
  if (text) yzToastTimer = setTimeout(() => { yzToast.textContent = ''; }, 4000);
}

async function enterYahtzee() {
  loginPanel.classList.add('hidden');
  homePanel.classList.add('hidden');
  pwdPanel.classList.add('hidden');
  yzPanel.classList.remove('hidden');
  yzLobby.classList.remove('hidden');
  yzRoom.classList.add('hidden');
  yzCode = null;
  yzLobbyMsg.textContent = '';
  loadWeekly();
  const { status, data } = await api('/api/yahtzee/mine');
  if (status === 401) { yzPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 200 && data.ok && data.code) { enterYzRoom(data.code); return; }
  await refreshYzRooms();
  clearInterval(yzRoomTimer);
  yzRoomTimer = null;
  yzLobbyTimer = setInterval(refreshYzRooms, 2500);
}

function backToYzLobby() {
  clearInterval(yzRoomTimer);
  yzRoomTimer = null;
  yzCode = null;
  hideChat('yz');
  yzRoom.classList.add('hidden');
  yzLobby.classList.remove('hidden');
  refreshYzRooms();
  loadWeekly();
  clearInterval(yzLobbyTimer);
  yzLobbyTimer = setInterval(refreshYzRooms, 2500);
}

async function refreshYzRooms() {
  const { status, data } = await api('/api/yahtzee/rooms');
  if (status === 401) { clearInterval(yzLobbyTimer); yzPanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  yzRooms.innerHTML = '';
  if (!data.rooms.length) {
    const p = document.createElement('p');
    p.className = 'room-empty';
    p.textContent = '还没有房间，创建一个等对手来吧';
    yzRooms.appendChild(p);
    return;
  }
  data.rooms.forEach((r) => {
    const row = document.createElement('div');
    row.className = 'room-row';
    const ongoing = r.phase !== 'waiting';
    const meta = document.createElement('div');
    meta.className = 'room-meta';
    meta.textContent = (ongoing ? '对局中 · ' : '') + `${r.count}/${r.max} 人` + ` · 房间号 ${r.code}`;
    const host = document.createElement('div');
    host.className = 'room-host';
    host.textContent = ongoing ? (r.players || []).join(' vs ') : r.host;
    const btn = document.createElement('button');
    btn.className = 'btn btn-primary btn-sm';
    btn.textContent = ongoing ? '观战' : '加入';
    btn.addEventListener('click', () => (ongoing ? enterYzRoom(r.code) : joinYzRoom(r.code)));
    row.appendChild(host);
    row.appendChild(meta);
    row.appendChild(btn);
    yzRooms.appendChild(row);
  });
}

async function createYzRoom() {
  yzLobbyMsg.textContent = '';
  const { status, data } = await api('/api/yahtzee/create', { method: 'POST' });
  if (status === 200 && data.ok) enterYzRoom(data.code);
  else yzLobbyMsg.textContent = data.msg || '创建失败喵';
}

async function joinYzRoom(code) {
  yzLobbyMsg.textContent = '';
  const { status, data } = await api('/api/yahtzee/join', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: code }),
  });
  if (status === 200 && data.ok) enterYzRoom(data.code);
  else yzLobbyMsg.textContent = data.msg || '加入失败喵';
}

async function cancelYzRoom() {
  if (!yzCode) return;
  const { status, data } = await api('/api/yahtzee/cancel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: yzCode }),
  });
  if (status === 200 && data.ok) backToYzLobby();
  else yzMsg(data.msg || '取消失败喵');
}

async function yzAct(action, extra) {
  if (!yzCode || yzBusy) return;
  yzBusy = true;
  yzBarrier++;
  const body = Object.assign({ code: yzCode, action: action }, extra || {});
  try {
    const { status, data } = await api('/api/yahtzee/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (status === 200 && data.ok) {
      if (!data.room) { backToYzLobby(); yzMsg('对局已取消喵'); return; }
      yzSig = yzSignature(data.room);
      renderYzRoom(data.room);
    } else {
      yzMsg(data.msg || '操作失败喵');
    }
  } finally {
    yzBusy = false;
  }
}

function yzSignature(r) {
  return JSON.stringify([
    r.phase, r.turn, r.roll, r.dice.map((d) => d.value),
    r.players.map((p) => [p.total, p.score]),
    r.winner, r.log.length,
  ]);
}

async function enterYzRoom(code) {
  clearInterval(yzLobbyTimer);
  yzLobbyTimer = null;
  yzCode = code;
  yzState = null;
  yzSig = null;
  yzDiceSig = null;
  yzSelected = new Set();
  yzBarrier++;
  yzBusy = false;
  yzLobby.classList.add('hidden');
  yzRoom.classList.remove('hidden');
  showChat('yz');
  buildYzRoomDom();
  await pollYzRoom();
  clearInterval(yzRoomTimer);
  yzRoomTimer = setInterval(pollYzRoom, 1200);
}

async function pollYzRoom() {
  const code = yzCode;
  if (!code) return;
  const barrier = yzBarrier;
  const { status, data } = await api('/api/yahtzee/state?code=' + encodeURIComponent(code));
  if (code !== yzCode) return;   // 已离开或换了房间，丢弃旧响应
  if (barrier !== yzBarrier) return;   // 请求发出后有操作完成，这份状态已过期
  if (status === 401) { clearInterval(yzRoomTimer); yzPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 404) { yzMsg('房间已结束喵'); backToYzLobby(); return; }
  if (status !== 200 || !data.ok) return;
  const s = yzSignature(data.room);
  if (s !== yzSig) {
    yzSig = s;
    renderYzRoom(data.room);
  }
  renderChat('yz', data.room.chat);
}

function buildYzRoomDom() {
  yzRoom.innerHTML = `
    <div class="card fk-head">
      <div class="fk-head-top">
        <div class="fk-title">快艇骰子 · <span id="yz-progress"></span></div>
        <div class="fk-head-right">
          <div class="fk-code">房间号 <b id="yz-code-show"></b></div>
          <div id="yz-spectate-badge" class="fk-spectate hidden">观战中</div>
        </div>
      </div>
      <div id="yz-players" class="fk-players"></div>
    </div>

    <div id="yz-waiting" class="card fk-card hidden">
      <div class="fk-info">等待玩家加入……现在是 <b id="yz-count"></b> 人，把房间号 <b id="yz-wait-code"></b> 发给朋友即可（最多 4 人）</div>
      <div class="actions">
        <button id="yz-start" class="btn btn-primary btn-sm">开始对局</button>
        <button id="yz-cancel" class="btn btn-ghost btn-sm">解散房间</button>
      </div>
    </div>

    <div id="yz-play" class="card fk-card hidden">
      <div class="fk-table-top">
        <div id="yz-turn-label" class="fk-turn"></div>
        <div id="yz-roll-label" class="fk-turn"></div>
      </div>
      <div id="yz-dice" class="dice-row"></div>
      <div class="actions">
        <button id="yz-reroll" class="btn btn-primary btn-sm">重投选中</button>
        <span class="hint">点选要重投的骰子（最多 3 投），或直接在计分板点空格计分</span>
      </div>
      <div id="yz-table" class="yz-table-wrap"></div>
    </div>

    <div id="yz-result" class="card fk-result hidden"></div>

    <div class="card fk-card">
      <div class="panel-title">对局记录</div>
      <div id="yz-log" class="log"></div>
    </div>

    <div class="actions">
      <button id="yz-giveup" class="btn btn-ghost btn-sm">放弃本局</button>
      <button id="yz-back-lobby" class="btn btn-ghost btn-sm">返回大厅</button>
    </div>`;

  document.getElementById('yz-start').addEventListener('click', () => yzAct('start'));
  document.getElementById('yz-reroll').addEventListener('click', () => {
    if (!yzSelected.size) { yzMsg('先点选要重投的骰子喵'); return; }
    yzAct('reroll', { indices: Array.from(yzSelected) });
  });
  document.getElementById('yz-giveup').addEventListener('click', () => {
    if (window.confirm('确定放弃本局吗？剩余格子将按 0 分锁定喵')) yzAct('giveup');
  });
  document.getElementById('yz-cancel').addEventListener('click', cancelYzRoom);
  document.getElementById('yz-back-lobby').addEventListener('click', backToYzLobby);
}

function renderYzRoom(state) {
  yzState = state;
  document.getElementById('yz-progress').textContent = `进度 ${state.progress}/12`;
  document.getElementById('yz-code-show').textContent = state.code;
  const waitCode = document.getElementById('yz-wait-code');
  if (waitCode) waitCode.textContent = state.code;

  const diceSig = state.dice.map((d) => d.value).join(',');
  if (diceSig !== yzDiceSig) { yzDiceSig = diceSig; yzSelected = new Set(); }

  const isWaiting = state.phase === 'waiting';
  const isPlay = state.phase === 'playing';
  const isOver = state.phase === 'finished';
  fkToggle('yz-waiting', isWaiting);
  fkToggle('yz-play', isPlay);
  fkToggle('yz-result', isOver);

  const spectator = !state.is_player;
  document.getElementById('yz-spectate-badge').classList.toggle('hidden', !spectator);
  document.getElementById('yz-giveup').classList.toggle('hidden', isWaiting || isOver || spectator);
  if (isWaiting) {
    document.getElementById('yz-count').textContent = state.players.length;
    document.getElementById('yz-start').classList.toggle('hidden', spectator || state.my_index !== 0);
    document.getElementById('yz-cancel').classList.toggle('hidden', spectator || state.my_index !== 0);
  }

  renderYzPlayers(state);
  if (isPlay) { renderYzDice(state); renderYzTable(state); }
  if (isOver) renderYzResult(state);
  renderYzLog(state);
}

function renderYzPlayers(state) {
  const wrap = document.getElementById('yz-players');
  wrap.innerHTML = '';
  state.players.forEach((p, i) => {
    const div = document.createElement('div');
    div.className = 'fk-player'
      + (i === state.turn && state.phase === 'playing' ? ' active' : '')
      + (i === state.my_index ? ' you' : '');
    div.innerHTML = `<div class="pname">${esc(p.name)}${i === state.my_index ? '（你）' : ''}`
      + `${p.given_up ? '（已放弃）' : ''}</div>`
      + `<div class="ptotal">${p.total} 分</div>`;
    wrap.appendChild(div);
  });
}

function renderYzDice(state) {
  const canSelect = state.is_turn && state.roll < YZ_MAX_ROLL;
  const wrap = document.getElementById('yz-dice');
  wrap.innerHTML = '';
  state.dice.forEach((d, i) => {
    const el = dieEl(d, { selectable: canSelect, selected: yzSelected.has(i) });
    if (canSelect) {
      el.addEventListener('click', () => {
        if (yzSelected.has(i)) yzSelected.delete(i);
        else yzSelected.add(i);
        renderYzRoom(yzState);
      });
    }
    wrap.appendChild(el);
  });
  const p = state.players[state.turn] || {};
  document.getElementById('yz-turn-label').textContent = state.is_turn
    ? '轮到你行动'
    : `${p.name} 正在行动……`;
  document.getElementById('yz-turn-label').classList.toggle('waiting', !state.is_turn);
  document.getElementById('yz-roll-label').textContent = `第 ${state.roll}/${YZ_MAX_ROLL} 投`;
  document.getElementById('yz-reroll').disabled = !(state.is_turn && state.roll < YZ_MAX_ROLL);
}

function renderYzTable(state) {
  const wrap = document.getElementById('yz-table');
  const cats = state.categories || [];
  let html = '<table class="yz-table"><thead><tr><th class="yz-rowlabel"></th>';
  state.players.forEach((p, i) => {
    html += `<th class="${i === state.turn ? 'active' : ''}${i === state.my_index ? ' you' : ''}">`
      + `${esc(p.name)}${i === state.my_index ? '（你）' : ''}</th>`;
  });
  html += '</tr></thead><tbody>';
  cats.forEach((name, r) => {
    html += `<tr><td class="yz-rowlabel">${esc(name)}</td>`;
    state.players.forEach((p, i) => {
      const v = p.score[r];
      const can = state.is_turn && i === state.my_index && v === null;
      html += `<td class="yz-cell${can ? ' clickable' : ''}${v === null ? ' empty' : ''}" data-r="${r}">`
        + (v === null ? (can ? '计分' : '·') : v) + '</td>';
    });
    html += '</tr>';
  });
  html += '<tr class="yz-bonus"><td class="yz-rowlabel">奖励分</td>';
  state.players.forEach((p) => { html += `<td>${p.bonus ? p.bonus : '·'}</td>`; });
  html += '</tr>';
  html += '<tr class="yz-total"><td class="yz-rowlabel">总分</td>';
  state.players.forEach((p) => { html += `<td>${p.total}</td>`; });
  html += '</tr></tbody></table>';
  wrap.innerHTML = html;
  wrap.querySelectorAll('.yz-cell.clickable').forEach((td) => {
    td.addEventListener('click', () => yzAct('score', { index: Number(td.dataset.r) }));
  });
}

function renderYzResult(state) {
  const lines = state.result_lines || [];
  const box = document.getElementById('yz-result');
  box.innerHTML =
    '<div class="panel-title">对局结束</div>'
    + lines.map((l) => `<div class="line">${esc(l)}</div>`).join('')
    + rematchButton('yz', state.is_player);
  bindRematch(box, 'yz', rematchYz);
}

function renderYzLog(state) {
  const box = document.getElementById('yz-log');
  box.innerHTML = '';
  state.log.forEach((l) => {
    const d = document.createElement('div');
    d.textContent = l;
    box.appendChild(d);
  });
  box.scrollTop = box.scrollHeight;
}

document.getElementById('btn-yahtzee').addEventListener('click', enterYahtzee);
document.getElementById('btn-yz-back').addEventListener('click', () => {
  closeGamePanels();
  refresh();
});
document.getElementById('btn-yz-create').addEventListener('click', createYzRoom);

// ==================== 17步麻将 网页版 ====================

const mjPanel = document.getElementById('mahjong-panel');
const mjLobby = document.getElementById('mj-lobby');
const mjRoom = document.getElementById('mj-room');
const mjRooms = document.getElementById('mj-rooms');
const mjLobbyMsg = document.getElementById('mj-lobby-msg');
const mjToast = document.getElementById('mj-toast');

const MJ_LAST_TURN = 17;

let mjCode = null;
let mjState = null;
let mjSig = null;
let mjMy34Sig = null;
let mjSel = new Set();
let mjLobbyTimer = null;
let mjRoomTimer = null;
let mjToastTimer = null;

function mjMsg(text, ok) {
  mjToast.textContent = text || '';
  mjToast.classList.toggle('ok', !!ok);
  clearTimeout(mjToastTimer);
  if (text) mjToastTimer = setTimeout(() => { mjToast.textContent = ''; }, 4000);
}

function mjTileLabel(i) {
  const suit = 'mpsz'[Math.floor(i / 10)];
  return (i % 10) + suit;
}

function tileImg(i) {
  return `<img class="tile" src="/mahjong/mj${i}.png" alt="${mjTileLabel(i)}" title="${mjTileLabel(i)}">`;
}

function tilesToText(tiles) {
  const groups = { m: [], p: [], s: [], z: [] };
  tiles.forEach((t) => { groups['mpsz'[Math.floor(t / 10)]].push(t % 10); });
  let out = '';
  ['m', 'p', 's', 'z'].forEach((s) => {
    if (groups[s].length) out += groups[s].sort((a, b) => a - b).join('') + s;
  });
  return out;
}

function mjChips(container, tiles, opts) {
  opts = opts || {};
  container.innerHTML = '';
  (tiles || []).forEach((t, i) => {
    const span = document.createElement('span');
    span.className = 'tile-chip' + (opts.selected && opts.selected.has(i) ? ' picked' : '');
    span.innerHTML = tileImg(t);
    if (opts.onClick) span.addEventListener('click', () => opts.onClick(i, t));
    container.appendChild(span);
  });
}

function mjDiscardRow(label, row, active) {
  let html = `<div class="mj-discard-row${active ? ' active' : ''}">`
    + `<span class="mj-disc-label">${esc(label)}</span><span class="mj-discard-pool">`;
  row.forEach((t) => { html += `<span class="tile-chip sm">${tileImg(t)}</span>`; });
  return html + '</span></div>';
}

async function enterMahjong() {
  loginPanel.classList.add('hidden');
  homePanel.classList.add('hidden');
  pwdPanel.classList.add('hidden');
  mjPanel.classList.remove('hidden');
  mjLobby.classList.remove('hidden');
  mjRoom.classList.add('hidden');
  mjCode = null;
  mjLobbyMsg.textContent = '';
  const { status, data } = await api('/api/mahjong17/mine');
  if (status === 401) { mjPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 200 && data.ok && data.code) { enterMjRoom(data.code); return; }
  await refreshMjRooms();
  clearInterval(mjRoomTimer);
  mjRoomTimer = null;
  mjLobbyTimer = setInterval(refreshMjRooms, 2500);
}

function backToMjLobby() {
  clearInterval(mjRoomTimer);
  mjRoomTimer = null;
  mjCode = null;
  hideChat('mj');
  mjRoom.classList.add('hidden');
  mjLobby.classList.remove('hidden');
  refreshMjRooms();
  clearInterval(mjLobbyTimer);
  mjLobbyTimer = setInterval(refreshMjRooms, 2500);
}

async function refreshMjRooms() {
  const { status, data } = await api('/api/mahjong17/rooms');
  if (status === 401) { clearInterval(mjLobbyTimer); mjPanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  mjRooms.innerHTML = '';
  if (!data.rooms.length) {
    const p = document.createElement('p');
    p.className = 'room-empty';
    p.textContent = '还没有房间，创建一个等对手来吧';
    mjRooms.appendChild(p);
    return;
  }
  data.rooms.forEach((r) => {
    const row = document.createElement('div');
    row.className = 'room-row';
    const ongoing = r.phase !== 'waiting';
    const meta = document.createElement('div');
    meta.className = 'room-meta';
    meta.textContent = (ongoing ? '对局中 · ' : '')
      + (r.stones ? '猫眼石局' : '普通局') + ` · 房间号 ${r.code}`;
    const host = document.createElement('div');
    host.className = 'room-host';
    host.textContent = ongoing ? (r.players || []).join(' vs ') : r.host;
    const btn = document.createElement('button');
    btn.className = 'btn btn-primary btn-sm';
    btn.textContent = ongoing ? '观战' : '加入';
    btn.addEventListener('click', () => (ongoing ? enterMjRoom(r.code) : joinMjRoom(r.code)));
    row.appendChild(host);
    row.appendChild(meta);
    row.appendChild(btn);
    mjRooms.appendChild(row);
  });
}

async function createMjRoom() {
  mjLobbyMsg.textContent = '';
  const stones = document.getElementById('mj-stones-on').checked;
  const { status, data } = await api('/api/mahjong17/create', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ stones: stones }),
  });
  if (status === 200 && data.ok) enterMjRoom(data.code);
  else mjLobbyMsg.textContent = data.msg || '创建失败喵';
}

async function joinMjRoom(code) {
  mjLobbyMsg.textContent = '';
  const { status, data } = await api('/api/mahjong17/join', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: code }),
  });
  if (status === 200 && data.ok) enterMjRoom(data.code);
  else mjLobbyMsg.textContent = data.msg || '加入失败喵';
}

async function cancelMjRoom() {
  if (!mjCode) return;
  const { status, data } = await api('/api/mahjong17/cancel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: mjCode }),
  });
  if (status === 200 && data.ok) backToMjLobby();
  else mjMsg(data.msg || '取消失败喵');
}

async function mjAct(action, extra) {
  if (!mjCode) return false;
  const body = Object.assign({ code: mjCode, action: action }, extra || {});
  const { status, data } = await api('/api/mahjong17/action', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (status === 200 && data.ok) {
    mjSig = mjSignature(data.room);
    renderMjRoom(data.room);
    return true;
  }
  if (data && data.need_confirm) {
    if (window.confirm(data.msg || '这套牌暂时听不了牌喵，确定要这样选吗？')) {
      return mjAct(action, Object.assign({}, extra || {}, { confirm: true }));
    }
    return false;
  }
  mjMsg(data.msg || '操作失败喵');
  return false;
}

function mjSignature(r) {
  return JSON.stringify([
    r.phase, r.turn, r.player_turn, r.dora, r.discards,
    r.hand, r.left, r.my34, r.furiten, r.result, r.log.length,
  ]);
}

async function enterMjRoom(code) {
  clearInterval(mjLobbyTimer);
  mjLobbyTimer = null;
  mjCode = code;
  mjState = null;
  mjSig = null;
  mjMy34Sig = null;
  mjSel = new Set();
  mjLobby.classList.add('hidden');
  mjRoom.classList.remove('hidden');
  showChat('mj');
  buildMjRoomDom();
  await pollMjRoom();
  clearInterval(mjRoomTimer);
  mjRoomTimer = setInterval(pollMjRoom, 1200);
}

async function pollMjRoom() {
  const code = mjCode;
  if (!code) return;
  const { status, data } = await api('/api/mahjong17/state?code=' + encodeURIComponent(code));
  if (code !== mjCode) return;   // 已离开或换了房间，丢弃旧响应
  if (status === 401) { clearInterval(mjRoomTimer); mjPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 404) { mjMsg('房间已结束喵'); backToMjLobby(); return; }
  if (status !== 200 || !data.ok) return;
  const s = mjSignature(data.room);
  if (s !== mjSig) {
    mjSig = s;
    renderMjRoom(data.room);
  }
  renderChat('mj', data.room.chat);
}

function buildMjRoomDom() {
  mjRoom.innerHTML = `
    <div class="card fk-head">
      <div class="fk-head-top">
        <div class="fk-title">17步麻将<span id="mj-stones-show"></span></div>
        <div class="fk-head-right">
          <div class="fk-code">房间号 <b id="mj-code-show"></b></div>
          <div id="mj-spectate-badge" class="fk-spectate hidden">观战中</div>
          <div id="mj-furiten" class="fk-furiten hidden">振听中：本局不能再荣和</div>
        </div>
      </div>
      <div id="mj-players" class="fk-players"></div>
    </div>

    <div id="mj-waiting" class="card fk-card hidden">
      <div class="fk-info">等待另一位玩家加入……把房间号 <b id="mj-wait-code"></b> 发给对手即可</div>
      <div class="actions"><button id="mj-cancel" class="btn btn-ghost btn-sm">解散房间</button></div>
    </div>

    <div id="mj-select" class="card fk-card hidden">
      <div class="panel-title">选择 13 张手牌</div>
      <div class="mj-hint">宝牌指示牌：<span id="mj-dora-select"></span></div>
      <div id="mj-my34" class="tile-pool"></div>
      <div class="actions">
        <button id="mj-submit" class="btn btn-primary btn-sm">确认手牌</button>
        <span id="mj-count" class="hint"></span>
      </div>
    </div>

    <div id="mj-play" class="card fk-card hidden">
      <div class="mj-hint">宝牌指示牌：<span id="mj-dora-play"></span></div>
      <div class="mj-section">
        <div class="mj-label">牌桌 · 双方舍牌</div>
        <div id="mj-discards" class="mj-discards"></div>
      </div>
      <div class="mj-section">
        <div class="mj-label">我的手牌（13 张）</div>
        <div id="mj-myhand" class="tile-pool"></div>
      </div>
      <div class="mj-section">
        <div class="mj-label">舍牌候补（点选打出）</div>
        <div id="mj-myleft" class="tile-pool"></div>
      </div>
      <div class="actions">
        <button id="mj-ron" class="btn btn-primary btn-sm">荣和</button>
        <button id="mj-draw" class="btn btn-ghost btn-sm hidden">流局</button>
        <span id="mj-turn-hint" class="hint"></span>
      </div>
    </div>

    <div id="mj-spectate" class="card fk-card hidden">
      <div class="panel-title">观战视角</div>
      <div class="mj-hint">观战中：可以看到双方手牌与待排（舍牌候补）</div>
      <div class="mj-hint">宝牌指示牌：<span id="mj-dora-spec"></span></div>
      <div class="mj-section">
        <div class="mj-label">牌桌 · 双方舍牌</div>
        <div id="mj-discards-spec" class="mj-discards"></div>
      </div>
      <div id="mj-spectate-body"></div>
    </div>

    <div id="mj-result" class="card fk-result hidden"></div>

    <div class="card fk-card">
      <div class="panel-title">对局记录</div>
      <div id="mj-log" class="log"></div>
    </div>

    <div class="actions">
      <button id="mj-back-lobby" class="btn btn-ghost btn-sm">返回大厅</button>
    </div>`;

  document.getElementById('mj-submit').addEventListener('click', () => {
    const tiles = (mjState.my34 || []).filter((_, i) => mjSel.has(i));
    if (tiles.length !== 13) { mjMsg('需要正好选 13 张喵'); return; }
    mjAct('select', { text: tilesToText(tiles) });
  });
  document.getElementById('mj-ron').addEventListener('click', () => mjAct('play', { text: '荣' }));
  document.getElementById('mj-draw').addEventListener('click', () => mjAct('play', { text: '流局' }));
  document.getElementById('mj-cancel').addEventListener('click', cancelMjRoom);
  document.getElementById('mj-back-lobby').addEventListener('click', backToMjLobby);
}

function renderMjRoom(state) {
  mjState = state;
  document.getElementById('mj-code-show').textContent = state.code;
  document.getElementById('mj-stones-show').textContent = state.stones ? ' · 猫眼石局' : '';
  const waitCode = document.getElementById('mj-wait-code');
  if (waitCode) waitCode.textContent = state.code;

  const isWaiting = state.phase === 'waiting';
  const isSelect = state.phase === 'selecting';
  const isPlay = state.phase === 'playing';
  const isOver = state.phase === 'finished';
  const spectator = !state.is_player;
  fkToggle('mj-waiting', isWaiting);
  fkToggle('mj-select', isSelect && !spectator);
  fkToggle('mj-play', isPlay && !spectator);
  fkToggle('mj-spectate', spectator && (isSelect || isPlay));
  fkToggle('mj-result', isOver);

  document.getElementById('mj-spectate-badge').classList.toggle('hidden', !spectator);
  document.getElementById('mj-furiten').classList.toggle('hidden', !(state.is_player && state.furiten));
  if (isWaiting) {
    document.getElementById('mj-cancel').classList.toggle('hidden', spectator || state.my_index !== 0);
  }

  const names = state.names || [];
  const wrap = document.getElementById('mj-players');
  wrap.innerHTML = '';
  names.forEach((n, i) => {
    const div = document.createElement('div');
    div.className = 'fk-player'
      + (i === state.player_turn && isPlay ? ' active' : '')
      + (i === state.my_index ? ' you' : '');
    div.innerHTML = `<div class="pname">${esc(n || '等待中')}${i === state.my_index ? '（你）' : ''}</div>`
      + `<div class="pmeta">${i === state.player_turn && isPlay ? '行动中' : ''}</div>`;
    wrap.appendChild(div);
  });

  if (isSelect && !spectator) renderMjSelect(state);
  if (isPlay && !spectator) renderMjPlay(state);
  if (spectator && (isSelect || isPlay)) renderMjSpectate(state);
  if (isOver) renderMjResult(state);
  renderMjLog(state);
}

function renderMjSpectate(state) {
  document.getElementById('mj-dora-spec').innerHTML = (state.dora || []).map(tileImg).join('');

  const disc = document.getElementById('mj-discards-spec');
  disc.innerHTML = '';
  (state.discards || []).forEach((row, i) => {
    const label = (state.names[i] || `P${i + 1}`);
    disc.insertAdjacentHTML('beforeend', mjDiscardRow(label, row, i === state.player_turn));
  });

  const showPool = state.phase === 'selecting';
  const html = [];
  (state.spectate || []).forEach((r) => {
    html.push(`<div class="mj-reveal"><div class="mj-label">${esc(r.name || '等待中')}</div>`);
    if (showPool) {
      html.push(`<div class="mj-label">发牌（${(r.pool || []).length} 张）</div>`
        + `<div class="tile-pool">${(r.pool || []).map((t) => tileImg(t)).join('')}</div>`);
    }
    html.push(`<div class="mj-label">手牌（${(r.hand || []).length} 张）</div>`
      + `<div class="tile-pool">${(r.hand || []).map((t) => tileImg(t)).join('')}</div>`);
    if (!showPool) {
      html.push(`<div class="mj-label">待排（${(r.left || []).length} 张）</div>`
        + `<div class="tile-pool">${(r.left || []).map((t) => tileImg(t)).join('')}</div>`);
    }
    html.push('</div>');
  });
  document.getElementById('mj-spectate-body').innerHTML = html.join('');
}

function renderMjSelect(state) {
  const dora = (state.dora || []).map(tileImg).join('');
  document.getElementById('mj-dora-select').innerHTML = dora;
  const done = (state.hand || []).length === 13;
  const my34 = state.my34 || [];
  const pool = document.getElementById('mj-my34');
  mjChips(pool, my34, {
    selected: mjSel,
    onClick: done ? null : (i) => {
      if (mjSel.has(i)) mjSel.delete(i);
      else if (mjSel.size < 13) mjSel.add(i);
      else { mjMsg('最多选 13 张喵'); return; }
      renderMjRoom(mjState);
    },
  });
  pool.classList.toggle('disabled', done);
  const btn = document.getElementById('mj-submit');
  const cnt = document.getElementById('mj-count');
  if (done) {
    cnt.textContent = '已确认手牌，等待对手选牌……';
    btn.classList.add('hidden');
  } else {
    cnt.textContent = `已选 ${mjSel.size}/13`;
    btn.classList.remove('hidden');
    btn.disabled = mjSel.size !== 13;
  }
}

function renderMjPlay(state) {
  document.getElementById('mj-dora-play').innerHTML = (state.dora || []).map(tileImg).join('');

  const disc = document.getElementById('mj-discards');
  disc.innerHTML = '';
  (state.discards || []).forEach((row, i) => {
    const label = (state.names[i] || `P${i + 1}`) + (i === state.my_index ? '（你）' : '');
    disc.insertAdjacentHTML('beforeend', mjDiscardRow(label, row, i === state.player_turn));
  });

  mjChips(document.getElementById('mj-myhand'), state.hand || []);

  const myTurn = state.is_turn;
  const atLast = state.turn >= MJ_LAST_TURN;
  mjChips(document.getElementById('mj-myleft'), state.left || [], {
    onClick: (i, t) => {
      if (!myTurn) { mjMsg('当前不是你的回合喵'); return; }
      if (atLast) { mjMsg('最后一巡只能荣和或流局喵'); return; }
      mjAct('play', { text: mjTileLabel(t) });
    },
  });

  const hint = document.getElementById('mj-turn-hint');
  hint.textContent = myTurn
    ? (atLast ? '最后一巡：只能「荣和」或「流局」' : '轮到你：点「舍牌候补」里的牌打出，或点「荣和」')
    : '等待对手行动……';
  document.getElementById('mj-ron').disabled = !myTurn;
  document.getElementById('mj-draw').classList.toggle('hidden', !(myTurn && atLast));
}

function renderMjResult(state) {
  const res = state.result || {};
  const lines = [];
  if (res.winner === null || res.winner === undefined) {
    lines.push('本局无胜负');
  } else {
    lines.push(`🏆 ${esc((state.names || [])[res.winner] || '')} 获胜`);
  }
  lines.push(`结果：${esc(res.reason || '')}`);
  if (res.fan === 0 && res.pid !== null && res.pid !== undefined && res.cut !== null) {
    lines.push('（宣布荣和但无役，按诈胡处理）');
  }
  if (res.score) {
    if (res.fan >= 100) lines.push(`得分 ${res.score} 点`);
    else if (res.fan > 0) lines.push(`${res.fu}符 ${res.fan}番 · ${res.score} 点`);
  }
  (res.fans || []).forEach((f) => {
    const name = Array.isArray(f) ? f[0] : f;
    const val = Array.isArray(f) ? f[1] : '';
    lines.push(`· ${esc(name)}${val ? ' ' + esc(val) : ''}`);
  });
  (res.lines || []).forEach((l) => lines.push(l));

  const html = ['<div class="panel-title">对局结束</div>']
    .concat(lines.map((l) => `<div class="line">${esc(l)}</div>`));
  if (state.reveal) {
    state.reveal.forEach((r) => {
      html.push('<div class="mj-reveal">'
        + `<div class="mj-label">${esc(r.name)} 手牌（${r.hand.length} 张）</div>`
        + `<div class="tile-pool">${r.hand.map((t) => tileImg(t)).join('')}</div>`
        + `<div class="mj-label">舍牌（${r.discards.length} 张）</div>`
        + `<div class="tile-pool">${r.discards.map((t) => tileImg(t)).join('')}</div>`
        + `<div class="mj-label">剩余未打出（${(r.left || []).length} 张）</div>`
        + `<div class="tile-pool">${(r.left || []).map((t) => tileImg(t)).join('')}</div>`
        + '</div>');
    });
  }
  document.getElementById('mj-result').innerHTML = html.join('') + rematchButton('mj', state.is_player);
  bindRematch(document.getElementById('mj-result'), 'mj', rematchMj);
}

function renderMjLog(state) {
  const box = document.getElementById('mj-log');
  box.innerHTML = '';
  (state.log || []).forEach((l) => {
    const d = document.createElement('div');
    d.textContent = l;
    box.appendChild(d);
  });
  box.scrollTop = box.scrollHeight;
}

document.getElementById('btn-mahjong').addEventListener('click', enterMahjong);
document.getElementById('btn-mj-back').addEventListener('click', () => {
  closeGamePanels();
  refresh();
});
document.getElementById('btn-mj-create').addEventListener('click', createMjRoom);

// ==================== 麻酱宝藏（印加宝藏麻将版） ====================

const goldPanel = document.getElementById('gold-panel');
const goldLobby = document.getElementById('gold-lobby');
const goldRoom = document.getElementById('gold-room');
const goldRooms = document.getElementById('gold-rooms');
const goldLobbyMsg = document.getElementById('gold-lobby-msg');
const goldToast = document.getElementById('gold-toast');

const GOLD_MISTAKE_NAMES = ['舞蹈', '诈立', '错吃', '诈和', '夏哒！'];

let goldCode = null;
let goldState = null;
let goldSig = null;
let goldLobbyTimer = null;
let goldRoomTimer = null;
let goldToastTimer = null;

function goldMsg(text, ok) {
  goldToast.textContent = text || '';
  goldToast.classList.toggle('ok', !!ok);
  clearTimeout(goldToastTimer);
  if (text) goldToastTimer = setTimeout(() => { goldToast.textContent = ''; }, 4000);
}

function goldCardImg(card) {
  return `<img class="mg-card" src="/mgold/${card.id}.png" alt="${esc(card.label)}"`
    + ` title="${esc(card.label)}">`;
}

async function enterGold() {
  loginPanel.classList.add('hidden');
  homePanel.classList.add('hidden');
  pwdPanel.classList.add('hidden');
  goldPanel.classList.remove('hidden');
  goldLobby.classList.remove('hidden');
  goldRoom.classList.add('hidden');
  goldCode = null;
  goldLobbyMsg.textContent = '';
  const { status, data } = await api('/api/mahjong_gold/mine');
  if (status === 401) { goldPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 200 && data.ok && data.code) { enterGoldRoom(data.code); return; }
  await refreshGoldRooms();
  clearInterval(goldRoomTimer);
  goldRoomTimer = null;
  clearInterval(goldLobbyTimer);
  goldLobbyTimer = setInterval(refreshGoldRooms, 2500);
}

function backToGoldLobby() {
  clearInterval(goldRoomTimer);
  goldRoomTimer = null;
  goldCode = null;
  hideChat('gold');
  goldRoom.classList.add('hidden');
  goldLobby.classList.remove('hidden');
  refreshGoldRooms();
  clearInterval(goldLobbyTimer);
  goldLobbyTimer = setInterval(refreshGoldRooms, 2500);
}

async function refreshGoldRooms() {
  const { status, data } = await api('/api/mahjong_gold/rooms');
  if (status === 401) { clearInterval(goldLobbyTimer); goldPanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  goldRooms.innerHTML = '';
  if (!data.rooms.length) {
    const p = document.createElement('p');
    p.className = 'room-empty';
    p.textContent = '还没有房间，创建一个等队友来吧';
    goldRooms.appendChild(p);
    return;
  }
  data.rooms.forEach((r) => {
    const row = document.createElement('div');
    row.className = 'room-row';
    const ongoing = r.phase !== 'waiting';
    const meta = document.createElement('div');
    meta.className = 'room-meta';
    meta.textContent = (ongoing ? '探险中 · ' : '等待中 · ')
      + `房间号 ${r.code} · ${r.count}/${r.max} 人`;
    const host = document.createElement('div');
    host.className = 'room-host';
    host.textContent = ongoing ? (r.players || []).join(' / ') : r.host;
    const btn = document.createElement('button');
    btn.className = 'btn btn-primary btn-sm';
    btn.textContent = ongoing ? '观战' : '加入';
    btn.addEventListener('click', () => (ongoing ? enterGoldRoom(r.code) : joinGoldRoom(r.code)));
    row.appendChild(host);
    row.appendChild(meta);
    row.appendChild(btn);
    goldRooms.appendChild(row);
  });
}

async function createGoldRoom() {
  goldLobbyMsg.textContent = '';
  const { status, data } = await api('/api/mahjong_gold/create', { method: 'POST' });
  if (status === 200 && data.ok) enterGoldRoom(data.code);
  else goldLobbyMsg.textContent = data.msg || '创建失败喵';
}

async function joinGoldRoom(code) {
  goldLobbyMsg.textContent = '';
  const { status, data } = await api('/api/mahjong_gold/join', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: code }),
  });
  if (status === 200 && data.ok) enterGoldRoom(data.code);
  else goldLobbyMsg.textContent = data.msg || '加入失败喵';
}

async function cancelGoldRoom() {
  if (!goldCode) return;
  const { status, data } = await api('/api/mahjong_gold/cancel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: goldCode }),
  });
  if (status === 200 && data.ok) backToGoldLobby();
  else goldMsg(data.msg || '取消失败喵');
}

async function goldAct(action) {
  if (!goldCode) return;
  const { status, data } = await api('/api/mahjong_gold/action', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: goldCode, action: action }),
  });
  if (status === 200 && data.ok) {
    goldSig = goldSignature(data.room);
    renderGoldRoom(data.room);
    renderChat('gold', data.room.chat);
  } else {
    goldMsg(data.msg || '操作失败喵');
  }
}

function goldSignature(r) {
  return JSON.stringify([
    r.phase, r.round, r.pot_gold, r.pot_yakuman, r.turn_score, r.deck_left,
    (r.revealed || []).map((c) => c.id), r.mistake_left, r.can_decide,
    r.players, r.result, r.log.length,
  ]);
}

async function enterGoldRoom(code) {
  clearInterval(goldLobbyTimer);
  goldLobbyTimer = null;
  goldCode = code;
  goldState = null;
  goldSig = null;
  goldLobby.classList.add('hidden');
  goldRoom.classList.remove('hidden');
  showChat('gold');
  buildGoldRoomDom();
  await pollGoldRoom();
  clearInterval(goldRoomTimer);
  goldRoomTimer = setInterval(pollGoldRoom, 1200);
}

async function pollGoldRoom() {
  const code = goldCode;
  if (!code) return;
  const { status, data } = await api('/api/mahjong_gold/state?code=' + encodeURIComponent(code));
  if (code !== goldCode) return;   // 已离开或换了房间，丢弃旧响应
  if (status === 401) { clearInterval(goldRoomTimer); goldPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 404) { goldMsg('房间已结束喵'); backToGoldLobby(); return; }
  if (status !== 200 || !data.ok) return;
  const s = goldSignature(data.room);
  if (s !== goldSig) {
    goldSig = s;
    renderGoldRoom(data.room);
  }
  renderChat('gold', data.room.chat);
}

function buildGoldRoomDom() {
  goldRoom.innerHTML = `
    <div class="card fk-head">
      <div class="fk-head-top">
        <div class="fk-title">麻酱宝藏<span id="gold-round-show"></span></div>
        <div class="fk-head-right">
          <div class="fk-code">房间号 <b id="gold-code-show"></b></div>
          <div id="gold-spectate-badge" class="fk-spectate hidden">观战中</div>
        </div>
      </div>
      <div id="gold-players" class="fk-players mg-players"></div>
    </div>

    <div id="gold-waiting" class="card fk-card hidden">
      <div class="fk-info">等待玩家加入……把房间号 <b id="gold-wait-code"></b> 发给大家，2~5 人，满 5 人自动开始</div>
      <div class="actions">
        <button id="gold-start" class="btn btn-primary btn-sm">开始探险</button>
        <button id="gold-add-bot" class="btn btn-ghost btn-sm">添加机器人</button>
        <button id="gold-cancel" class="btn btn-ghost btn-sm">解散房间</button>
      </div>
      <p id="gold-wait-hint" class="hint"></p>
    </div>

    <div id="gold-explore" class="card fk-card hidden">
      <div class="mg-pools">
        <div class="mg-pool"><div class="mg-pool-num" id="gold-turn-score">0</div><div class="mg-pool-label">本轮携带</div></div>
        <div class="mg-pool"><div class="mg-pool-num" id="gold-pot-gold">0</div><div class="mg-pool-label">点棒池</div></div>
        <div class="mg-pool"><div class="mg-pool-num" id="gold-pot-yakuman">0</div><div class="mg-pool-label">役满池</div></div>
        <div class="mg-pool"><div class="mg-pool-num" id="gold-deck-left">0</div><div class="mg-pool-label">牌堆剩余</div></div>
      </div>
      <div class="mj-section">
        <div class="mj-label">本轮已翻开</div>
        <div id="gold-revealed" class="mg-card-row"></div>
      </div>
      <div id="gold-yakuman-tip" class="mg-yakuman-tip"></div>
      <div class="mj-section">
        <div class="mj-label">陷阱剩余张数</div>
        <div id="gold-mistakes" class="mg-mistakes"></div>
      </div>
      <div class="actions">
        <button id="gold-continue" class="btn btn-primary btn-sm">继续</button>
        <button id="gold-leave" class="btn btn-ghost btn-sm">下车</button>
        <span id="gold-decide-hint" class="hint"></span>
      </div>
    </div>

    <div id="gold-result" class="card fk-result hidden"></div>

    <div class="card fk-card">
      <div class="panel-title">探险记录</div>
      <div id="gold-log" class="log"></div>
    </div>

    <div class="actions">
      <button id="gold-back-lobby" class="btn btn-ghost btn-sm">返回大厅</button>
    </div>`;

  document.getElementById('gold-start').addEventListener('click', () => goldAct('start'));
  document.getElementById('gold-add-bot').addEventListener('click', () => goldAct('add_bot'));
  document.getElementById('gold-continue').addEventListener('click', () => goldAct('continue'));
  document.getElementById('gold-leave').addEventListener('click', () => goldAct('leave'));
  document.getElementById('gold-cancel').addEventListener('click', cancelGoldRoom);
  document.getElementById('gold-back-lobby').addEventListener('click', backToGoldLobby);
}

function renderGoldRoom(state) {
  goldState = state;
  document.getElementById('gold-code-show').textContent = state.code;
  document.getElementById('gold-round-show').textContent =
    state.phase === 'waiting' ? '' : ` · 第 ${state.round}/${state.rounds} 轮`;
  const waitCode = document.getElementById('gold-wait-code');
  if (waitCode) waitCode.textContent = state.code;

  const isWaiting = state.phase === 'waiting';
  const isExploring = state.phase === 'exploring';
  const isOver = state.phase === 'finished';
  const spectator = !state.is_player;

  fkToggle('gold-waiting', isWaiting);
  fkToggle('gold-explore', isExploring);
  fkToggle('gold-result', isOver);
  document.getElementById('gold-spectate-badge').classList.toggle('hidden', !spectator);

  if (isWaiting) {
    const host = state.my_index === 0;
    document.getElementById('gold-start').classList.toggle('hidden', !host);
    document.getElementById('gold-cancel').classList.toggle('hidden', !host);
    const addBot = document.getElementById('gold-add-bot');
    addBot.classList.toggle('hidden', !host);
    addBot.disabled = (state.players || []).length >= 5;
    document.getElementById('gold-wait-hint').textContent =
      host ? '房主可以添加机器人，或开始探险（至少 2 人）' : '等房主开始探险';
  }

  const wrap = document.getElementById('gold-players');
  wrap.innerHTML = '';
  (state.players || []).forEach((p, i) => {
    const div = document.createElement('div');
    const active = isExploring && !p.left;
    div.className = 'fk-player' + (active ? ' active' : '') + (i === state.my_index ? ' you' : '');
    let meta;
    if (isWaiting) meta = '等待中';
    else if (p.left) meta = '本轮已下车';
    else if (!p.decided) meta = '待决定';
    else meta = '已决定';
    div.innerHTML = `<div class="pname">${esc(p.name || '等待中')}${i === state.my_index ? '（你）' : ''}`
      + `${p.bot ? ' · 机器人' : ''}</div>`
      + `<div class="pmeta">${meta}</div>`
      + `<div class="ptotal">${p.score} 根</div>`;
    wrap.appendChild(div);
  });

  if (isExploring) renderGoldExplore(state);
  if (isOver) renderGoldResult(state);
  renderGoldLog(state);
}

function renderGoldExplore(state) {
  document.getElementById('gold-turn-score').textContent = state.turn_score;
  document.getElementById('gold-pot-gold').textContent = state.pot_gold;
  document.getElementById('gold-pot-yakuman').textContent = state.pot_yakuman;
  document.getElementById('gold-deck-left').textContent = state.deck_left;

  const revealed = document.getElementById('gold-revealed');
  revealed.innerHTML = '';
  if (!(state.revealed || []).length) {
    revealed.innerHTML = '<span class="hint">还没有翻牌喵</span>';
  } else {
    state.revealed.forEach((c) => {
      const extra = c.type === 'yakuman' ? ` +${c.value}`
        : c.type === 'mistake' ? ' 陷阱' : '';
      revealed.insertAdjacentHTML('beforeend',
        `<figure class="mg-card-item ${c.type}">${goldCardImg(c)}`
        + `<figcaption>${esc(c.label)}${extra}</figcaption></figure>`);
    });
  }

  const tip = document.getElementById('gold-yakuman-tip');
  tip.textContent = state.yakuman_card
    ? `本轮新增役满牌：${state.yakuman_card.label}（${state.yakuman_card.value} 根）`
    : '';

  const mistakes = document.getElementById('gold-mistakes');
  mistakes.innerHTML = '';
  (state.mistake_left || []).forEach((n, i) => {
    mistakes.insertAdjacentHTML('beforeend',
      `<span class="mg-mistake${n ? '' : ' gone'}">${esc(GOLD_MISTAKE_NAMES[i])} × ${n}</span>`);
  });

  const canDecide = !!state.can_decide;
  document.getElementById('gold-continue').disabled = !canDecide;
  document.getElementById('gold-leave').disabled = !canDecide;
  let hint;
  if (!state.is_player) hint = '观战中';
  else if (state.can_decide) hint = '继续翻牌，还是带着点棒下车？';
  else if (state.players[state.my_index].left) hint = '你本轮已经下车，等其他人结束';
  else hint = '等本轮其他人做决定……';
  document.getElementById('gold-decide-hint').textContent = hint;
}

function renderGoldResult(state) {
  const box = document.getElementById('gold-result');
  const ranking = (state.result && state.result.ranking) || [];
  let html = '<div class="panel-title">五轮结束 · 最终排名</div>';
  ranking.forEach((r, i) => {
    html += `<div class="line">${i + 1}. ${esc(r.name || '玩家')}：${r.score} 根</div>`;
  });
  html += rematchButton('gold', state.is_player);
  box.innerHTML = html;
  bindRematch(box, 'gold', rematchGold);
}

function renderGoldLog(state) {
  const box = document.getElementById('gold-log');
  box.innerHTML = '';
  (state.log || []).forEach((l) => {
    const d = document.createElement('div');
    d.textContent = l;
    box.appendChild(d);
  });
  box.scrollTop = box.scrollHeight;
}

document.getElementById('btn-gold').addEventListener('click', enterGold);
document.getElementById('btn-gold-back').addEventListener('click', () => {
  closeGamePanels();
  refresh();
});
document.getElementById('btn-gold-create').addEventListener('click', createGoldRoom);

// ==================== UCML / UEML 赛事计分 ====================

const ucmlState = { data: null, rankView: '', matchView: 'all', formSig: '' };

function ucmlEsc(text) {
  return String(text == null ? '' : text).replace(/[&<>"']/g, (m) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[m]));
}

function ucmlColor(item) {
  return `rgb(${item.r == null ? 120 : item.r},${item.g == null ? 120 : item.g},${item.b == null ? 120 : item.b})`;
}

function ucmlTint(item) {
  return `rgba(${item.r == null ? 120 : item.r},${item.g == null ? 120 : item.g},${item.b == null ? 120 : item.b},0.16)`;
}

function ucmlTeamChip(name, item) {
  return `<span class="ucml-chip"><i style="background:${ucmlColor(item)}"></i>${ucmlEsc(name)}</span>`;
}

function ucmlSetMsg(text, ok) {
  const el = document.getElementById('ucml-msg');
  el.textContent = text || '';
  el.classList.toggle('ok', !!ok);
}

function ucmlRankOptions() {
  const d = ucmlState.data;
  if (!d) return ['total'];
  const opts = ['total'];
  if (d.stage >= 1 || d.stage === 4) opts.push('1');
  if (d.stage >= 2 || d.stage === 4) opts.push('2');
  if (d.stage >= 3 || d.stage === 4) opts.push('3');
  return opts;
}

const UCML_RANK_LABELS = { total: '总成绩', 1: '常规赛', 2: '半决赛', 3: '决赛' };

async function loadUcml(season) {
  const query = season == null ? '' : `?season=${encodeURIComponent(season)}`;
  const { status, data } = await api(`/api/ucml/overview${query}`);
  if (status === 404 && season != null) {
    return loadUcml();
  }
  if (status !== 200 || !data.ok) {
    ucmlSetMsg((data && data.msg) || '读取计分数据失败喵', false);
    return;
  }
  ucmlState.data = data.data;
  const options = ucmlRankOptions();
  if (!options.includes(ucmlState.rankView)) {
    ucmlState.rankView = data.data.stage >= 1 ? String(Math.min(data.data.stage, 3)) : 'total';
  }
  renderUcml();
}

function ucmlApply(data, resetRank) {
  ucmlState.data = data;
  if (resetRank) {
    ucmlState.rankView = data.stage >= 1 ? String(Math.min(data.stage, 3)) : 'total';
  }
  const options = ucmlRankOptions();
  if (!options.includes(ucmlState.rankView)) ucmlState.rankView = 'total';
  renderUcml();
}

async function ucmlPost(path, body, onOk) {
  const { status, data } = await api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {}),
  });
  if (status !== 200 || !data.ok) {
    ucmlSetMsg((data && data.msg) || '操作失败喵', false);
    return;
  }
  ucmlSetMsg('', false);
  if (onOk) onOk(data);
}

function renderUcml() {
  const d = ucmlState.data;
  if (!d) return;
  document.getElementById('ucml-sub').textContent = d.archived
    ? `第 ${d.season} 赛季 · 历史归档 · ${d.teams.length} 支队伍 / ${d.players.length} 位选手 · 共 ${d.matches.length} 场`
    : `第 ${d.season} 赛季 · ${d.stage_name} · ${d.teams.length} 支队伍 / ${d.players.length} 位选手 · 已记录 ${d.matches.length} 场`;
  renderUcmlSeasonBar(d);
  renderUcmlAdminActions(d);
  renderUcmlScore(d);
  renderUcmlStandings(d);
  renderUcmlMatches(d);
  renderUcmlRoster(d);
}

function renderUcmlSeasonBar(d) {
  const bar = document.getElementById('ucml-season-bar');
  const archived = (d.seasons || []).slice().sort((a, b) => b - a);
  const items = [
    `<button class="seg-btn${d.archived ? '' : ' is-active'}" data-ucml-season="" type="button">第 ${d.current_season} 赛季</button>`,
  ];
  archived.forEach((n) => {
    items.push(`<button class="seg-btn${d.archived && d.season === n ? ' is-active' : ''}" data-ucml-season="${n}" type="button">第 ${n} 赛季 · 历史</button>`);
  });
  bar.innerHTML = items.join('');
  bar.querySelectorAll('[data-ucml-season]').forEach((btn) => {
    btn.addEventListener('click', () => {
      ucmlSetMsg('', false);
      loadUcml(btn.dataset.ucmlSeason ? Number(btn.dataset.ucmlSeason) : null);
    });
  });
}

function renderUcmlAdminActions(d) {
  const box = document.getElementById('ucml-admin-actions');
  if (d.archived) {
    box.innerHTML = '<span class="hint">历史赛季 · 只读</span>';
    return;
  }
  if (!d.is_admin) {
    box.innerHTML = '<span class="hint">计分与赛事管理仅限两位管理员</span>';
    return;
  }
  const buttons = [];
  if (d.stage < 4) {
    const labels = { 0: '开始常规赛', 1: '进入半决赛', 2: '进入决赛', 3: '结束赛季' };
    buttons.push(`<button class="btn btn-primary btn-sm" data-ucml="next" type="button">${labels[d.stage] || '下一阶段'}</button>`);
  } else {
    buttons.push('<button class="btn btn-primary btn-sm" data-ucml="newseason" type="button">开始新赛季</button>');
  }
  if (d.can_undo) {
    buttons.push('<button class="btn btn-ghost btn-sm" data-ucml="undo" type="button">撤回最近一场</button>');
  }
  box.innerHTML = buttons.join('');
  box.querySelectorAll('[data-ucml]').forEach((btn) => {
    btn.addEventListener('click', () => ucmlAdminAction(btn.dataset.ucml));
  });
}

async function ucmlAdminAction(kind) {
  const paths = { next: '/api/ucml/stage/next', undo: '/api/ucml/match/undo', newseason: '/api/ucml/season/new' };
  const names = { next: '推进阶段', undo: '撤回最近一场比赛', newseason: '开始新赛季' };
  const confirmText = {
    next: '推进阶段',
    undo: '撤回最近一场比赛',
    newseason: '开始新赛季（当前赛季会归档保存，之后仍可随时查看）',
  };
  if (!confirm(`确定要${confirmText[kind]}吗喵？`)) return;
  await ucmlPost(paths[kind], {}, (data) => {
    ucmlSetMsg(`${names[kind]}成功喵`, true);
    ucmlState.formSig = '';
    ucmlApply(data.data, kind !== 'undo');
  });
}

// ---------- 单场计分表单 ----------

function ucmlFormSignature(d) {
  const table = d.stage_tables[String(d.stage)] || { teams: [] };
  const teams = (table.teams || []).map((t) => t.name).join('|');
  const players = d.players.map((p) => `${p.name}@${p.team}`).join('|');
  return `${d.stage}#${teams}#${players}`;
}

function renderUcmlScore(d) {
  const card = document.getElementById('ucml-score-card');
  const show = d.is_admin && !d.archived && d.stage >= 1 && d.stage <= 3;
  card.classList.toggle('hidden', !show);
  if (!show) return;
  const sig = ucmlFormSignature(d);
  if (sig !== ucmlState.formSig) {
    ucmlState.formSig = sig;
    buildUcmlForm(d);
  }
  ucmlUpdateSum();
}

function buildUcmlForm(d) {
  const wrap = document.getElementById('ucml-rows');
  const table = d.stage_tables[String(d.stage)] || { teams: [] };
  const teams = (table.teams || []).map((t) => t.name);
  const teamOptions = teams.map((n) => `<option value="${ucmlEsc(n)}">${ucmlEsc(n)}</option>`).join('');

  wrap.innerHTML = '';
  for (let i = 0; i < 4; i += 1) {
    const row = document.createElement('div');
    row.className = 'ucml-row';
    row.innerHTML = `
      <span class="ucml-rank">${i + 1}</span>
      <select class="ucml-team-sel"><option value="">选择队伍</option>${teamOptions}</select>
      <select class="ucml-player-sel" disabled><option value="">选择选手</option></select>
      <input class="ucml-score" type="number" step="100" value="25000">
      <span class="ucml-pt">—</span>`;
    wrap.appendChild(row);

    const teamSel = row.querySelector('.ucml-team-sel');
    const playerSel = row.querySelector('.ucml-player-sel');
    teamSel.addEventListener('change', () => {
      const list = d.players.filter((p) => p.team === teamSel.value);
      playerSel.innerHTML = '<option value="">选择选手</option>' +
        list.map((p) => `<option value="${ucmlEsc(p.name)}">${ucmlEsc(p.name)}</option>`).join('');
      playerSel.disabled = !list.length;
      if (list.length === 1) playerSel.value = list[0].name;
      ucmlRefreshTeams();
      ucmlClearPreview();
      ucmlUpdateSum();
    });
    playerSel.addEventListener('change', () => {
      ucmlClearPreview();
      ucmlUpdateSum();
    });
    row.querySelector('.ucml-score').addEventListener('input', () => {
      ucmlClearPreview();
      ucmlUpdateSum();
    });
  }
}

function ucmlRefreshTeams() {
  const rows = Array.from(document.querySelectorAll('#ucml-rows .ucml-row'));
  const chosen = rows.map((row) => row.querySelector('.ucml-team-sel').value).filter(Boolean);
  rows.forEach((row) => {
    const sel = row.querySelector('.ucml-team-sel');
    Array.from(sel.options).forEach((opt) => {
      if (!opt.value) return;
      opt.disabled = chosen.includes(opt.value) && opt.value !== sel.value;
    });
  });
}

function ucmlCollect() {
  return Array.from(document.querySelectorAll('#ucml-rows .ucml-row')).map((row) => ({
    team: row.querySelector('.ucml-team-sel').value,
    player: row.querySelector('.ucml-player-sel').value,
    score: parseInt(row.querySelector('.ucml-score').value, 10),
  }));
}

function ucmlUpdateSum() {
  const items = ucmlCollect();
  const sum = items.reduce((acc, it) => acc + (Number.isFinite(it.score) ? it.score : 0), 0);
  document.getElementById('ucml-sum').textContent = sum;
  const hint = document.getElementById('ucml-sum-hint');
  if (sum === 100000) {
    hint.textContent = '✓ 正好';
    hint.className = 'hint ok';
  } else if (sum > 100000) {
    hint.textContent = `超出 ${sum - 100000}`;
    hint.className = 'hint';
  } else {
    hint.textContent = `还差 ${100000 - sum}`;
    hint.className = 'hint';
  }
}

function ucmlClearPreview() {
  document.querySelectorAll('#ucml-rows .ucml-row').forEach((row) => {
    const pt = row.querySelector('.ucml-pt');
    pt.textContent = '—';
    pt.className = 'ucml-pt';
    row.style.background = '';
  });
}

function ucmlFormIssue(items) {
  if (items.some((it) => !it.team)) return '请为 4 行都选择队伍';
  if (items.some((it) => !it.player)) return '请为 4 行都选择选手';
  if (new Set(items.map((it) => it.player)).size !== 4) return '同一场比赛不能重复出现同一选手';
  if (new Set(items.map((it) => it.team)).size !== 4) return '同一队伍不能有两名选手同时出场';
  const sum = items.reduce((acc, it) => acc + (Number.isFinite(it.score) ? it.score : 0), 0);
  if (sum !== 100000) return `点数总和需要 100000（当前 ${sum}）`;
  return '';
}

async function ucmlPreview() {
  const items = ucmlCollect();
  const issue = ucmlFormIssue(items);
  if (issue) {
    ucmlSetMsg(issue, false);
    return;
  }
  const { status, data } = await api('/api/ucml/match/preview', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ players: items.map((it) => it.player), scores: items.map((it) => it.score) }),
  });
  if (status !== 200 || !data.ok) {
    ucmlSetMsg((data && data.msg) || '预览失败喵', false);
    return;
  }
  const byName = {};
  data.entries.forEach((entry) => { byName[entry.player] = entry; });
  const rows = Array.from(document.querySelectorAll('#ucml-rows .ucml-row'));
  items.forEach((item, i) => {
    const entry = byName[item.player];
    if (!entry) return;
    const pt = rows[i].querySelector('.ucml-pt');
    pt.textContent = `${Number(entry.pt).toFixed(1)} pt`;
    pt.className = 'ucml-pt' + (entry.rank === 1 ? ' is-first' : '');
    rows[i].style.background = ucmlTint(entry);
  });
  ucmlSetMsg('预览完成，确认无误后点「记录比赛」', true);
}

async function ucmlSubmit() {
  const items = ucmlCollect();
  const issue = ucmlFormIssue(items);
  if (issue) {
    ucmlSetMsg(issue, false);
    return;
  }
  if (!confirm('确认记录这场比赛吗喵？')) return;
  const { status, data } = await api('/api/ucml/match/record', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ players: items.map((it) => it.player), scores: items.map((it) => it.score) }),
  });
  if (status !== 200 || !data.ok) {
    ucmlSetMsg((data && data.msg) || '记录失败喵', false);
    return;
  }
  ucmlSetMsg(`比赛记录成功，当前共 ${data.data.matches.length} 场喵`, true);
  ucmlState.formSig = '';
  ucmlApply(data.data, false);
}

// ---------- 排行榜 / 比赛记录 ----------

function ucmlTeamTable(rows, withInherit) {
  if (!rows.length) return '<p class="room-empty">当前阶段还没有队伍成绩喵</p>';
  const head = `<tr><th>名次</th><th>队伍</th><th>比赛</th><th>一位</th><th>二位</th><th>三位</th><th>四位</th>${withInherit ? '<th>继承pt</th>' : ''}<th>总pt</th></tr>`;
  const body = rows.map((row, i) => `
    <tr style="background:${ucmlTint(row)}">
      <td class="ucml-rank-cell">${i + 1}</td>
      <td>${ucmlTeamChip(row.name, row)}</td>
      <td>${row.match}</td>
      <td>${row.first}</td><td>${row.second}</td><td>${row.third}</td><td>${row.forth}</td>
      ${withInherit ? `<td>${Number(row.inherit || 0).toFixed(1)}</td>` : ''}
      <td class="ucml-pt-cell">${Number(row.score).toFixed(1)}</td>
    </tr>`).join('');
  return `<div class="ucml-table-wrap"><table class="ucml-table"><thead>${head}</thead><tbody>${body}</tbody></table></div>`;
}

function ucmlPlayerTable(rows) {
  if (!rows.length) return '<p class="room-empty">当前阶段还没有选手成绩喵</p>';
  const head = '<tr><th>名次</th><th>选手</th><th>队伍</th><th>比赛</th><th>一位</th><th>二位</th><th>三位</th><th>四位</th><th>总pt</th></tr>';
  const body = rows.map((row, i) => `
    <tr style="background:${ucmlTint(row)}">
      <td class="ucml-rank-cell">${i + 1}</td>
      <td class="ucml-player-cell">${ucmlEsc(row.name)}</td>
      <td>${ucmlTeamChip(row.team, row)}</td>
      <td>${row.match}</td>
      <td>${row.first}</td><td>${row.second}</td><td>${row.third}</td><td>${row.forth}</td>
      <td class="ucml-pt-cell">${Number(row.score).toFixed(1)}</td>
    </tr>`).join('');
  return `<div class="ucml-table-wrap"><table class="ucml-table"><thead>${head}</thead><tbody>${body}</tbody></table></div>`;
}

function renderUcmlStandings(d) {
  const seg = document.getElementById('ucml-rank-seg');
  const options = ucmlRankOptions();
  if (!options.includes(ucmlState.rankView)) ucmlState.rankView = options[0];
  seg.innerHTML = options.map((key) => (
    `<button class="seg-btn${key === ucmlState.rankView ? ' is-active' : ''}" data-rank="${key}" type="button">${UCML_RANK_LABELS[key]}</button>`
  )).join('');
  seg.querySelectorAll('[data-rank]').forEach((btn) => {
    btn.addEventListener('click', () => {
      ucmlState.rankView = btn.dataset.rank;
      renderUcmlStandings(d);
    });
  });

  const isTotal = ucmlState.rankView === 'total';
  const table = isTotal ? null : (d.stage_tables[ucmlState.rankView] || { teams: [], players: [] });
  const teams = isTotal ? d.total_teams : table.teams;
  const players = isTotal ? d.total_players : table.players;

  document.getElementById('ucml-rank-sub').textContent = isTotal
    ? `第 ${d.season} 赛季 · 全部阶段累计`
    : `第 ${d.season} 赛季 · ${UCML_RANK_LABELS[ucmlState.rankView]}（晋级的队伍含继承 pt）`;
  document.getElementById('ucml-standings').innerHTML =
    ucmlTeamTable(teams, !isTotal) + ucmlPlayerTable(players);
}

function renderUcmlMatches(d) {
  const seg = document.getElementById('ucml-match-seg');
  const options = [['all', '全部'], ['1', '常规赛'], ['2', '半决赛'], ['3', '决赛']];
  seg.innerHTML = options.map(([key, label]) => (
    `<button class="seg-btn${key === ucmlState.matchView ? ' is-active' : ''}" data-match="${key}" type="button">${label}</button>`
  )).join('');
  seg.querySelectorAll('[data-match]').forEach((btn) => {
    btn.addEventListener('click', () => {
      ucmlState.matchView = btn.dataset.match;
      renderUcmlMatches(d);
    });
  });

  const list = d.matches.filter((m) => ucmlState.matchView === 'all' || String(m.stage) === ucmlState.matchView);
  const box = document.getElementById('ucml-matches');
  if (!list.length) {
    box.innerHTML = '<p class="room-empty">还没有比赛记录喵</p>';
    return;
  }
  const head = '<tr><th>编号</th><th>阶段</th><th>一位</th><th>二位</th><th>三位</th><th>四位</th></tr>';
  const body = list.map((m) => {
    const cells = m.entries.map((entry) => `
      <td class="ucml-match-cell" style="background:${ucmlTint(entry)}">
        <div class="ucml-match-player">${ucmlEsc(entry.player)}</div>
        <div class="ucml-match-meta">${ucmlTeamChip(entry.team, entry)}<span class="ucml-match-pt">${Number(entry.pt).toFixed(1)}pt</span><span class="ucml-raw">${entry.raw == null ? '—' : entry.raw}</span></div>
      </td>`).join('');
    return `<tr><td class="ucml-rank-cell">${m.id}</td><td>${m.stage_name}</td>${cells}</tr>`;
  }).join('');
  box.innerHTML = `<div class="ucml-table-wrap"><table class="ucml-table ucml-match-table"><thead>${head}</thead><tbody>${body}</tbody></table></div>`;
}

// ---------- 队伍与选手 ----------

function ucmlHexToRgb(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || '').trim());
  if (!m) return null;
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function renderUcmlRoster(d) {
  const box = document.getElementById('ucml-roster');
  const canTeamEdit = d.is_admin && d.stage === 0;
  const canPlayerEdit = d.is_admin && d.stage < 4;
  document.getElementById('ucml-roster-sub').textContent = d.archived
    ? '历史赛季阵容（只读）'
    : (d.stage === 0
      ? '准备期可以增删队伍与选手，开赛后阵容锁定'
      : '开赛后仍可补选手，已有比赛记录的选手不能移除');

  const byTeam = {};
  d.players.forEach((p) => {
    if (!byTeam[p.team]) byTeam[p.team] = [];
    byTeam[p.team].push(p.name);
  });

  const rows = d.teams.map((t) => {
    const names = byTeam[t.name] || [];
    const chips = names.length
      ? names.map((n) => `<span class="ucml-name-chip">${ucmlEsc(n)}${canPlayerEdit ? `<button class="ucml-x" data-del-player="${ucmlEsc(n)}" type="button" title="移除选手">×</button>` : ''}</span>`).join('')
      : '<span class="ucml-empty">暂无选手</span>';
    const del = canTeamEdit
      ? `<button class="btn btn-ghost btn-sm" data-del-team="${ucmlEsc(t.name)}" type="button">删除</button>`
      : '';
    return `<div class="ucml-roster-row">
      <div class="ucml-roster-team">${ucmlTeamChip(t.name, t)}<span class="ucml-count">${names.length} 人</span></div>
      <div class="ucml-roster-players">${chips}</div>
      ${del}
    </div>`;
  }).join('');

  let forms = '';
  if (canTeamEdit) {
    forms += `<div class="create-row ucml-add-row">
      <label class="field inline"><span>新队伍</span><input id="ucml-team-name" type="text" maxlength="16" placeholder="队名（≤16 字）"></label>
      <label class="field inline"><span>颜色</span><input id="ucml-team-color" type="color" value="#4f8cff"></label>
      <button class="btn btn-primary btn-sm" id="btn-ucml-add-team" type="button">添加队伍</button>
    </div>`;
  }
  if (canPlayerEdit && d.teams.length) {
    const rosterTeams = (d.stage >= 1 && d.stage <= 3)
      ? ((d.stage_tables[String(d.stage)] || { teams: d.teams }).teams || [])
      : d.teams;
    const opts = rosterTeams.map((t) => `<option value="${ucmlEsc(t.name)}">${ucmlEsc(t.name)}</option>`).join('');
    forms += `<div class="create-row ucml-add-row">
      <label class="field inline"><span>新选手</span><input id="ucml-player-name" type="text" maxlength="16" placeholder="选手名（≤16 字）"></label>
      <label class="field inline"><span>队伍</span><select id="ucml-player-team">${opts}</select></label>
      <button class="btn btn-primary btn-sm" id="btn-ucml-add-player" type="button">添加选手</button>
    </div>`;
  }

  box.innerHTML = (rows || '<p class="room-empty">还没有队伍喵</p>') + forms;

  box.querySelectorAll('[data-del-team]').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (!confirm(`确定删除队伍「${btn.dataset.delTeam}」及其全部选手吗喵？`)) return;
      ucmlPost('/api/ucml/team/delete', { name: btn.dataset.delTeam }, (data) => {
        ucmlSetMsg('队伍已删除喵', true);
        ucmlState.formSig = '';
        ucmlApply(data.data, false);
      });
    });
  });
  box.querySelectorAll('[data-del-player]').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (!confirm(`确定移除选手「${btn.dataset.delPlayer}」吗喵？`)) return;
      ucmlPost('/api/ucml/player/delete', { name: btn.dataset.delPlayer }, (data) => {
        ucmlSetMsg('选手已移除喵', true);
        ucmlState.formSig = '';
        ucmlApply(data.data, false);
      });
    });
  });

  const addTeam = document.getElementById('btn-ucml-add-team');
  if (addTeam) {
    addTeam.addEventListener('click', () => {
      const name = document.getElementById('ucml-team-name').value.trim();
      const color = ucmlHexToRgb(document.getElementById('ucml-team-color').value);
      if (!name) { ucmlSetMsg('请填写队名喵', false); return; }
      if (!color) { ucmlSetMsg('颜色格式不正确喵', false); return; }
      ucmlPost('/api/ucml/team/add', { name: name, color: color }, (data) => {
        ucmlSetMsg(`已添加队伍「${name}」喵`, true);
        ucmlApply(data.data, false);
      });
    });
  }

  const addPlayer = document.getElementById('btn-ucml-add-player');
  if (addPlayer) {
    addPlayer.addEventListener('click', () => {
      const name = document.getElementById('ucml-player-name').value.trim();
      const team = document.getElementById('ucml-player-team').value;
      if (!name) { ucmlSetMsg('请填写选手名喵', false); return; }
      ucmlPost('/api/ucml/player/add', { name: name, team: team }, (data) => {
        ucmlSetMsg(`已添加选手「${name}」喵`, true);
        ucmlState.formSig = '';
        ucmlApply(data.data, false);
      });
    });
  }
}

document.getElementById('btn-ucml-fill').addEventListener('click', () => {
  document.querySelectorAll('#ucml-rows .ucml-score').forEach((input) => { input.value = 25000; });
  ucmlClearPreview();
  ucmlUpdateSum();
});
document.getElementById('btn-ucml-preview').addEventListener('click', ucmlPreview);
document.getElementById('btn-ucml-submit').addEventListener('click', ucmlSubmit);

// ==================== 再来一局（沿用原配置与原班人马） ====================

function rematchButton(game, visible) {
  return visible
    ? `<button class="btn btn-primary btn-sm rematch-btn" data-game="${game}" type="button">再来一局</button>`
    : '';
}

function bindRematch(container, game, handler) {
  const btn = container.querySelector(`.rematch-btn[data-game="${game}"]`);
  if (btn) btn.addEventListener('click', handler);
}

async function rematchGame(endpoint, code, toast, enter) {
  if (!code) return;
  const { status, data } = await api(endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: code }),
  });
  if (status === 200 && data.ok) enter(data.code);
  else toast(data.msg || '再来一局失败喵');
}

function rematchFk() { return rematchGame('/api/farkle/rematch', fkCode, fkMsg, enterRoom); }
function rematchYz() { return rematchGame('/api/yahtzee/rematch', yzCode, yzMsg, enterYzRoom); }
function rematchMj() { return rematchGame('/api/mahjong17/rematch', mjCode, mjMsg, enterMjRoom); }
function rematchGold() { return rematchGame('/api/mahjong_gold/rematch', goldCode, goldMsg, enterGoldRoom); }

// ==================== 房间发言（对局双方 + 观众） ====================

const chatSigs = { fk: '', yz: '', mj: '', gold: '' };

function clearChatDom(prefix) {
  const list = document.getElementById(prefix + '-chat-list');
  if (list) list.innerHTML = '';
}

function setupFloatChat(prefix) {
  const card = document.getElementById(prefix + '-chat');
  if (!card || card.dataset.floatReady) return;
  card.dataset.floatReady = '1';
  const head = card.querySelector('.panel-head');
  if (!head) return;
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'btn btn-ghost btn-sm chat-collapse';
  btn.textContent = '收起';
  head.appendChild(btn);
  btn.addEventListener('click', (event) => {
    event.stopPropagation();
    const collapsed = card.classList.toggle('collapsed');
    btn.textContent = collapsed ? '展开' : '收起';
  });

  let drag = null;
  head.addEventListener('pointerdown', (event) => {
    if (event.target.closest('button')) return;
    const rect = card.getBoundingClientRect();
    drag = { x: event.clientX, y: event.clientY, left: rect.left, top: rect.top, w: rect.width };
    head.setPointerCapture(event.pointerId);
    event.preventDefault();
  });
  head.addEventListener('pointermove', (event) => {
    if (!drag) return;
    const w = Math.min(drag.w, window.innerWidth - 16);
    const nx = Math.min(Math.max(8, drag.left + event.clientX - drag.x),
                        window.innerWidth - w - 8);
    const ny = Math.min(Math.max(8, drag.top + event.clientY - drag.y),
                        window.innerHeight - 56);
    card.style.left = nx + 'px';
    card.style.top = ny + 'px';
    card.style.right = 'auto';
    card.style.bottom = 'auto';
  });
  const stopDrag = () => { drag = null; };
  head.addEventListener('pointerup', stopDrag);
  head.addEventListener('pointercancel', stopDrag);
}

function showChat(prefix) {
  chatSigs[prefix] = '';
  clearChatDom(prefix);   // 换房间时先清掉上一间的残留消息
  const card = document.getElementById(prefix + '-chat');
  if (card) {
    setupFloatChat(prefix);
    card.classList.remove('hidden');
  }
}

function hideChat(prefix) {
  chatSigs[prefix] = '';
  clearChatDom(prefix);
  const card = document.getElementById(prefix + '-chat');
  if (card) card.classList.add('hidden');
}

function chatTime(ts) {
  const d = new Date((ts || 0) * 1000);
  const pad = (n) => String(n).padStart(2, '0');
  return pad(d.getHours()) + ':' + pad(d.getMinutes());
}

function renderChat(prefix, chat) {
  const list = document.getElementById(prefix + '-chat-list');
  if (!list) return;
  const items = chat || [];
  const sig = items.map((m) => m.time + ':' + m.name + ':' + m.text).join('|');
  if (sig === chatSigs[prefix]) return;
  chatSigs[prefix] = sig;
  list.innerHTML = '';
  if (!items.length) {
    const p = document.createElement('p');
    p.className = 'room-empty';
    p.textContent = '还没有人发言喵';
    list.appendChild(p);
    return;
  }
  items.forEach((m) => {
    const row = document.createElement('div');
    row.className = 'chat-row';
    const name = document.createElement('span');
    name.className = 'chat-name';
    name.textContent = m.name || '玩家';
    const text = document.createElement('span');
    text.className = 'chat-text';
    text.textContent = m.text || '';
    const time = document.createElement('span');
    time.className = 'chat-time';
    time.textContent = chatTime(m.time);
    row.appendChild(name);
    row.appendChild(text);
    row.appendChild(time);
    list.appendChild(row);
  });
  list.scrollTop = list.scrollHeight;
}

function wireChat(prefix, endpoint, getCode, toast) {
  const form = document.getElementById(prefix + '-chat-form');
  const input = document.getElementById(prefix + '-chat-input');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const text = input.value.trim();
    const code = getCode();
    if (!text || !code) return;
    const { status, data } = await api(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code: code, text: text }),
    });
    if (status !== 200 || !data.ok) { toast(data.msg || '发言失败喵'); return; }
    input.value = '';
    renderChat(prefix, data.room && data.room.chat);
  });
}

wireChat('fk', '/api/farkle/say', () => fkCode, fkMsg);
wireChat('yz', '/api/yahtzee/say', () => yzCode, yzMsg);
wireChat('mj', '/api/mahjong17/say', () => mjCode, mjMsg);
wireChat('gold', '/api/mahjong_gold/say', () => goldCode, goldMsg);

// ==================== Can't Stop 网页版（在线房间） ====================

const csPanel = document.getElementById('cantstop-panel');
const csLobby = document.getElementById('cs-lobby');
const csRoom = document.getElementById('cs-room');
const csRooms = document.getElementById('cs-rooms');
const csLobbyMsg = document.getElementById('cs-lobby-msg');
const csToast = document.getElementById('cs-toast');

const CS_RULES = [
  '每回合掷 4 颗骰子，两两相加可得到 3 种配对，每种配对是两个列号和。',
  '选一种配对落子：两列都能走时必须两列一起前进；只有另一列已被占下或临时标记不够时，才能只走剩下的一列。两个和相同时只前进一格。',
  '本回合最多同时使用 3 枚临时标记：走到新列会占用一枚，已有标记的列只向前移动。',
  '落子后可以继续掷，也可以随时「收手」，把本回合的临时进度落定为永久进度。',
  '所有配对都走不了任何一列（列已被占下或临时标记不够）时爆掉，本回合临时进度全部作废并换人。',
  '某列走到顶格即被该玩家占下，其他人不能再走这一列；先占满 3 列者获胜。',
];
const csRuleItems = CS_RULES.map((text) => `<li>${text}</li>`).join('');

document.getElementById('cs-lobby-rules').innerHTML = csRuleItems;

const CS_STAGE_HINTS = {
  idle: '掷 4 颗骰子，再把骰子两两配对落子',
  rolled: '选择一种落子（能走两列时必须两列都走）',
  continue: '可以继续掷，也可以收手把临时进度落定',
};

let csCode = null;
let csState = null;
let csSig = null;
let csLobbyTimer = null;
let csRoomTimer = null;
let csToastTimer = null;
// 操作在途时递增，用来丢弃比操作更早发出的轮询响应，避免画面先跳新状态又闪回旧状态
let csBarrier = 0;
let csBusy = false;

function csMsg(text, ok) {
  csToast.textContent = text || '';
  csToast.classList.toggle('ok', !!ok);
  clearTimeout(csToastTimer);
  if (text) csToastTimer = setTimeout(() => { csToast.textContent = ''; }, 4000);
}

async function enterCantStop() {
  loginPanel.classList.add('hidden');
  homePanel.classList.add('hidden');
  pwdPanel.classList.add('hidden');
  csPanel.classList.remove('hidden');
  csLobby.classList.remove('hidden');
  csRoom.classList.add('hidden');
  csCode = null;
  csLobbyMsg.textContent = '';
  const { status, data } = await api('/api/cantstop/mine');
  if (status === 401) { csPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 200 && data.ok && data.code) { enterCsRoom(data.code); return; }
  await refreshCsRooms();
  clearInterval(csRoomTimer);
  csRoomTimer = null;
  csLobbyTimer = setInterval(refreshCsRooms, 2500);
}

function backToCsLobby() {
  clearInterval(csRoomTimer);
  csRoomTimer = null;
  csCode = null;
  csState = null;
  csSig = null;
  csRoom.classList.add('hidden');
  csLobby.classList.remove('hidden');
  refreshCsRooms();
  clearInterval(csLobbyTimer);
  csLobbyTimer = setInterval(refreshCsRooms, 2500);
}

async function refreshCsRooms() {
  const { status, data } = await api('/api/cantstop/rooms');
  if (status === 401) { clearInterval(csLobbyTimer); csPanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  csRooms.innerHTML = '';
  if (!data.rooms.length) {
    const p = document.createElement('p');
    p.className = 'room-empty';
    p.textContent = '还没有房间，创建一个等对手来吧';
    csRooms.appendChild(p);
    return;
  }
  data.rooms.forEach((r) => {
    const row = document.createElement('div');
    row.className = 'room-row';
    const ongoing = r.phase !== 'waiting';
    const meta = document.createElement('div');
    meta.className = 'room-meta';
    meta.textContent = (ongoing ? '对局中 · ' : '') + `${r.count}/${r.max} 人` + ` · 房间号 ${r.code}`;
    const host = document.createElement('div');
    host.className = 'room-host';
    host.textContent = ongoing ? (r.players || []).join(' vs ') : r.host;
    const btn = document.createElement('button');
    btn.className = 'btn btn-primary btn-sm';
    btn.textContent = ongoing ? '观战' : '加入';
    btn.addEventListener('click', () => (ongoing ? enterCsRoom(r.code) : joinCsRoom(r.code)));
    row.appendChild(host);
    row.appendChild(meta);
    row.appendChild(btn);
    csRooms.appendChild(row);
  });
}

async function createCsRoom() {
  csLobbyMsg.textContent = '';
  const { status, data } = await api('/api/cantstop/create', { method: 'POST' });
  if (status === 200 && data.ok) enterCsRoom(data.code);
  else csLobbyMsg.textContent = data.msg || '创建失败喵';
}

async function joinCsRoom(code) {
  csLobbyMsg.textContent = '';
  const { status, data } = await api('/api/cantstop/join', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: code }),
  });
  if (status === 200 && data.ok) enterCsRoom(data.code);
  else csLobbyMsg.textContent = data.msg || '加入失败喵';
}

async function cancelCsRoom() {
  if (!csCode) return;
  const { status, data } = await api('/api/cantstop/cancel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: csCode }),
  });
  if (status === 200 && data.ok) backToCsLobby();
  else csMsg(data.msg || '取消失败喵');
}

async function csAct(action, extra) {
  if (!csCode || csBusy) return false;
  csBusy = true;
  csBarrier++;
  const body = Object.assign({ code: csCode, action: action }, extra || {});
  try {
    const { status, data } = await api('/api/cantstop/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (status === 200 && data.ok) {
      if (!data.room) { backToCsLobby(); csMsg('房间已解散喵'); return true; }
      csSig = csSignature(data.room);
      renderCsRoom(data.room);
      return true;
    }
    csMsg(data.msg || '操作失败喵');
    return false;
  } finally {
    csBusy = false;
  }
}

function csSignature(r) {
  return JSON.stringify([
    r.phase, r.turn, r.stage, r.dice, r.moves, r.active,
    r.players.map((p) => [p.claimed, p.progress, p.left, p.given_up]),
    r.winner, r.log.length,
    (r.rematch_votes || []).join(','), r.next_code,
  ]);
}

async function enterCsRoom(code) {
  clearInterval(csLobbyTimer);
  csLobbyTimer = null;
  csCode = code;
  csState = null;
  csSig = null;
  csBarrier++;
  csBusy = false;
  csLobby.classList.add('hidden');
  csRoom.classList.remove('hidden');
  buildCsRoomDom();
  await pollCsRoom();
  clearInterval(csRoomTimer);
  csRoomTimer = setInterval(pollCsRoom, 1200);
}

async function pollCsRoom() {
  const code = csCode;
  if (!code) return;
  const barrier = csBarrier;
  const { status, data } = await api('/api/cantstop/state?code=' + encodeURIComponent(code));
  if (code !== csCode) return;   // 已离开或换了房间，丢弃旧响应
  if (barrier !== csBarrier) return;   // 请求发出后有操作完成，这份状态已过期
  if (status === 401) { clearInterval(csRoomTimer); csPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 404) { csMsg('房间已结束喵'); backToCsLobby(); return; }
  if (status !== 200 || !data.ok) return;
  if (data.room.next_code) { enterCsRoom(data.room.next_code); return; }
  const s = csSignature(data.room);
  if (s !== csSig) {
    csSig = s;
    renderCsRoom(data.room);
  }
}

function buildCsRoomDom() {
  csRoom.innerHTML = `
    <div class="card fk-head">
      <div class="fk-head-top">
        <div class="fk-title">Can't Stop · <span id="cs-status"></span></div>
        <div class="fk-head-right">
          <div class="fk-code">房间号 <b id="cs-code-show"></b></div>
          <div id="cs-spectate-badge" class="fk-spectate hidden">观战中</div>
        </div>
      </div>
      <div id="cs-players" class="fk-players"></div>
    </div>

    <div id="cs-waiting" class="card fk-card hidden">
      <div class="fk-info">等待玩家加入……现在是 <b id="cs-count"></b> 人（2~4 人即可开始），把房间号 <b id="cs-wait-code"></b> 发给朋友吧</div>
      <div class="actions">
        <button id="cs-start" class="btn btn-primary btn-sm">开始对局</button>
        <button id="cs-cancel" class="btn btn-ghost btn-sm">解散房间</button>
      </div>
    </div>

    <div id="cs-play" class="card fk-card hidden">
      <div class="panel-head">
        <div>
          <div id="cs-turn" class="panel-title"></div>
          <div id="cs-hint" class="panel-sub"></div>
        </div>
        <div id="cs-dice" class="dice-row cs-dice"></div>
      </div>
      <div id="cs-pairs" class="cs-pairs"></div>
      <div class="create-row cs-actions">
        <button id="btn-cs-roll" class="btn btn-primary btn-sm" type="button">掷骰子</button>
        <button id="btn-cs-stop" class="btn btn-ghost btn-sm" type="button">收手落定</button>
      </div>
    </div>

    <details class="card mg-rules cs-rules">
      <summary>游戏规则</summary>
      <ol class="mg-rule-list">${csRuleItems}</ol>
    </details>

    <div id="cs-board-card" class="card hidden">
      <div class="panel-head">
        <div>
          <div class="panel-title">棋盘</div>
          <div class="panel-sub">亮边圆点是本回合的临时标记，实心圆点是已落定的进度</div>
        </div>
      </div>
      <div id="cs-board" class="cs-board"></div>
      <div id="cs-legend" class="cs-legend"></div>
    </div>

    <div id="cs-result" class="card fk-result hidden"></div>

    <div class="card fk-card">
      <div class="panel-title">对局记录</div>
      <div id="cs-log" class="log"></div>
    </div>

    <div class="actions">
      <button id="cs-giveup" class="btn btn-ghost btn-sm">放弃本局</button>
      <button id="cs-leave" class="btn btn-ghost btn-sm">离开房间</button>
      <button id="cs-back-lobby" class="btn btn-ghost btn-sm">返回大厅</button>
    </div>`;

  document.getElementById('cs-start').addEventListener('click', () => csAct('start'));
  document.getElementById('cs-cancel').addEventListener('click', cancelCsRoom);
  document.getElementById('cs-leave').addEventListener('click', leaveCsRoom);
  document.getElementById('cs-giveup').addEventListener('click', () => {
    if (window.confirm('确定放弃本局吗？放弃后不再轮到你行动，已占下的列仍然保留喵')) {
      csAct('giveup');
    }
  });
  document.getElementById('cs-back-lobby').addEventListener('click', backToCsLobby);
  document.getElementById('btn-cs-roll').addEventListener('click', () => csAct('roll'));
  document.getElementById('btn-cs-stop').addEventListener('click', () => csAct('stop'));
}

async function leaveCsRoom() {
  if (!csCode) { backToCsLobby(); return; }
  if (!window.confirm('确定离开房间吗？对局中离开将直接退出这一局喵')) return;
  if (await csAct('leave')) backToCsLobby();
}

function renderCsRoom(state) {
  csState = state;
  document.getElementById('cs-status').textContent = state.phase === 'waiting'
    ? '等待开始' : (state.phase === 'finished' ? '对局结束' : '对局中');
  document.getElementById('cs-code-show').textContent = state.code;
  document.getElementById('cs-wait-code').textContent = state.code;

  const isWaiting = state.phase === 'waiting';
  const isPlay = state.phase === 'playing';
  const isOver = state.phase === 'finished';
  fkToggle('cs-waiting', isWaiting);
  fkToggle('cs-play', isPlay);
  fkToggle('cs-board-card', isPlay || isOver);
  fkToggle('cs-result', isOver);

  const spectator = !state.is_player;
  const me = state.my_index >= 0 ? state.players[state.my_index] : null;
  document.getElementById('cs-spectate-badge').classList.toggle('hidden', !spectator);
  document.getElementById('cs-leave').classList.toggle('hidden', spectator);
  document.getElementById('cs-giveup').classList.toggle('hidden',
    !isPlay || spectator || (me && me.given_up));
  if (isWaiting) {
    document.getElementById('cs-count').textContent = state.players.length;
    document.getElementById('cs-start').classList.toggle('hidden', spectator || state.my_index !== 0);
    document.getElementById('cs-cancel').classList.toggle('hidden', spectator || state.my_index !== 0);
  }

  renderCsPlayers(state);
  if (isPlay) renderCsPlay(state);
  renderCsBoard(state);
  if (isOver) renderCsResult(state);
  renderCsLog(state);
}

function renderCsPlayers(state) {
  const wrap = document.getElementById('cs-players');
  wrap.innerHTML = '';
  state.players.forEach((p, i) => {
    const div = document.createElement('div');
    div.className = 'fk-player'
      + (i === state.turn && state.phase === 'playing' ? ' active' : '')
      + (i === state.my_index ? ' you' : '');
    div.innerHTML = `<div class="pname">${esc(p.name)}${i === state.my_index ? '（你）' : ''}`
      + `${p.left ? '（已离开）' : (p.given_up ? '（已放弃）' : '')}</div>`
      + `<div class="ptotal">${p.columns}/${state.win_columns} 列</div>`;
    wrap.appendChild(div);
  });
}

function renderCsPlay(state) {
  const p = state.players[state.turn] || {};
  const me = state.my_index >= 0 ? state.players[state.my_index] : null;
  const turnEl = document.getElementById('cs-turn');
  if (me && me.given_up) {
    turnEl.textContent = '你已放弃本局，等待其他玩家结束';
    turnEl.classList.add('waiting');
    document.getElementById('cs-hint').textContent = '';
  } else {
    turnEl.textContent = state.is_turn ? '轮到你行动' : `${p.name} 正在行动……`;
    turnEl.classList.toggle('waiting', !state.is_turn);
    document.getElementById('cs-hint').textContent = CS_STAGE_HINTS[state.stage] || '';
  }

  const diceEl = document.getElementById('cs-dice');
  diceEl.innerHTML = '';
  state.dice.forEach((value) => {
    diceEl.appendChild(dieEl({ value, fill: '#fff', outline: '#b9b2a6' }, { small: true }));
  });

  const pairsEl = document.getElementById('cs-pairs');
  pairsEl.innerHTML = '';
  if (state.stage === 'rolled') {
    state.moves.forEach((sums) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-ghost btn-sm cs-pair';
      btn.textContent = sums.length === 2 ? `${sums[0]} + ${sums[1]}` : `只走 ${sums[0]}`;
      btn.disabled = !state.is_turn;
      btn.addEventListener('click', () => csAct('move', { sums: sums }));
      pairsEl.appendChild(btn);
    });
  }

  const rollBtn = document.getElementById('btn-cs-roll');
  rollBtn.textContent = state.stage === 'continue' ? '继续掷' : '掷骰子';
  rollBtn.disabled = !(state.is_turn && (state.stage === 'idle' || state.stage === 'continue'));
  const stopBtn = document.getElementById('btn-cs-stop');
  stopBtn.disabled = !(state.is_turn && state.stage === 'continue'
    && Object.keys(state.active || {}).length > 0);
}

function csOwnerIndex(state, total) {
  return state.players.findIndex((p) => p.claimed.includes(total));
}

function renderCsBoard(state) {
  const heights = state.heights || {};
  const board = document.getElementById('cs-board');
  board.innerHTML = state.sums.map((total) => {
    const height = heights[total] || heights[String(total)] || 1;
    const owner = csOwnerIndex(state, total);
    const cells = [];
    for (let pos = height; pos >= 1; pos--) {
      const dots = state.players.map((p, i) => {
        const temp = i === state.turn && state.phase === 'playing'
          && Number(state.active[total]) === pos;
        const perm = Number(p.progress[total]) === pos;
        if (!temp && !perm) return '';
        return `<span class="cs-dot cs-p${i}${temp ? ' cs-temp' : ''}"></span>`;
      }).join('');
      cells.push(`<div class="cs-cell">${dots}</div>`);
    }
    const claim = owner >= 0 ? ` title="${esc(state.players[owner].name)} 已占下"` : '';
    return `<div class="cs-col${owner >= 0 ? ' cs-claimed' : ''}"${claim}>`
      + `<div class="cs-cells">${cells.join('')}</div>`
      + `<div class="cs-col-num${owner >= 0 ? ' cs-p' + owner : ''}">${total}</div>`
      + '</div>';
  }).join('');

  const legend = document.getElementById('cs-legend');
  legend.innerHTML = state.players.map((p, i) => {
    const active = i === state.turn && state.phase === 'playing';
    return `<span class="cs-chip${active ? ' cs-active' : ''}">`
      + `<span class="cs-dot cs-p${i}"></span>${esc(p.name)}`
      + ` · ${p.columns}/${state.win_columns} 列`
      + `${p.left ? ' · 已离开' : (p.given_up ? ' · 已放弃' : '')}</span>`;
  }).join('');
}

function renderCsResult(state) {
  const lines = state.result_lines || [];
  const box = document.getElementById('cs-result');
  const need = state.rematch_need || 0;
  const voted = (state.rematch_votes || []).length;
  let btn = '';
  if (state.is_player && state.i_voted) {
    btn = `<button class="btn btn-primary btn-sm" type="button" disabled>已同意，等待其他玩家（${voted}/${need}）</button>`;
  } else if (state.is_player) {
    btn = `<button class="btn btn-primary btn-sm cs-rematch" type="button">再来一局（${voted}/${need}）</button>`;
  }
  box.innerHTML =
    '<div class="panel-title">对局结束</div>'
    + lines.map((l) => `<div class="line">${esc(l)}</div>`).join('')
    + btn;
  const b = box.querySelector('.cs-rematch');
  if (b) b.addEventListener('click', rematchCs);
}

async function rematchCs() {
  if (!csCode) return;
  const { status, data } = await api('/api/cantstop/rematch', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: csCode }),
  });
  if (status === 200 && data.ok) {
    if (data.code) enterCsRoom(data.code);
    else pollCsRoom();       // 已记录同意，刷新进度后等待其他人
    return;
  }
  csMsg(data.msg || '再来一局失败喵');
}

function renderCsLog(state) {
  const box = document.getElementById('cs-log');
  box.innerHTML = '';
  state.log.forEach((l) => {
    const d = document.createElement('div');
    d.textContent = l;
    box.appendChild(d);
  });
  box.scrollTop = box.scrollHeight;
}

document.getElementById('btn-cantstop').addEventListener('click', enterCantStop);
document.getElementById('btn-cs-back').addEventListener('click', () => {
  closeGamePanels();
  refresh();
});
document.getElementById('btn-cs-create').addEventListener('click', createCsRoom);

// ==================== 海战棋网页版（在线房间） ====================

const bsPanel = document.getElementById('battleship-panel');
const bsLobby = document.getElementById('bs-lobby');
const bsRoom = document.getElementById('bs-room');
const bsRooms = document.getElementById('bs-rooms');
const bsLobbyMsg = document.getElementById('bs-lobby-msg');
const bsToast = document.getElementById('bs-toast');

const BS_RULES = [
  '棋盘 10×10：列 A~J、行 1~10；双方各有 5 艘舰船——航母 5 格、战列舰 4 格、巡洋舰 3 格、潜艇 3 格、驱逐舰 2 格。',
  '布阵：先选一艘船、选横或竖，再点棋盘落子；船身不能重叠，也不能相邻（横竖斜挨着都不行，中间至少空一格），摆满 5 艘后点「布阵完成」。',
  '双方都确认布阵后开局，先手随机；每次开一炮，打中（含击沉）可以继续开炮，打空才换手。',
  '命中标红、未中标灰点；一艘船的所有格子都被命中即被击沉，并公开船名；击沉后它周围 8 格会自动探明为未中（船不会相邻，周围一定是水）。',
  '先把对手 5 艘舰船全部击沉的一方获胜；对手离开或认输则直接判胜。',
  '支持人机对战：电脑喵会自己布阵，开炮时先围着已命中的船补刀，没线索就按格点均匀搜索。',
];

const BS_COLS = 'ABCDEFGHIJ';
const BS_SIZE = 10;

let bsCode = null;
let bsState = null;
let bsSig = null;
let bsLobbyTimer = null;
let bsRoomTimer = null;
let bsToastTimer = null;
let bsBarrier = 0;
let bsBusy = false;
let bsSelShip = 0;      // 布阵时选中的舰船下标
let bsOrient = 'h';     // 布阵方向：h 横 / v 竖

document.getElementById('bs-lobby-rules').innerHTML =
  BS_RULES.map((text) => `<li>${text}</li>`).join('');

function bsMsg(text, ok) {
  bsToast.textContent = text || '';
  bsToast.classList.toggle('ok', !!ok);
  clearTimeout(bsToastTimer);
  if (text) bsToastTimer = setTimeout(() => { bsToast.textContent = ''; }, 4000);
}

async function enterBattleship() {
  loginPanel.classList.add('hidden');
  homePanel.classList.add('hidden');
  pwdPanel.classList.add('hidden');
  bsPanel.classList.remove('hidden');
  bsLobby.classList.remove('hidden');
  bsRoom.classList.add('hidden');
  bsCode = null;
  bsLobbyMsg.textContent = '';
  const { status, data } = await api('/api/battleship/mine');
  if (status === 401) { bsPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 200 && data.ok && data.code) { enterBsRoom(data.code); return; }
  await refreshBsRooms();
  clearInterval(bsRoomTimer);
  bsRoomTimer = null;
  bsLobbyTimer = setInterval(refreshBsRooms, 2500);
}

function backToBsLobby() {
  clearInterval(bsRoomTimer);
  bsRoomTimer = null;
  bsCode = null;
  bsState = null;
  bsSig = null;
  bsRoom.classList.add('hidden');
  bsLobby.classList.remove('hidden');
  refreshBsRooms();
  clearInterval(bsLobbyTimer);
  bsLobbyTimer = setInterval(refreshBsRooms, 2500);
}

async function refreshBsRooms() {
  const { status, data } = await api('/api/battleship/rooms');
  if (status === 401) { clearInterval(bsLobbyTimer); bsPanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  bsRooms.innerHTML = '';
  if (!data.rooms.length) {
    const p = document.createElement('p');
    p.className = 'room-empty';
    p.textContent = '还没有房间，创建一个等对手来吧';
    bsRooms.appendChild(p);
    return;
  }
  data.rooms.forEach((r) => {
    const row = document.createElement('div');
    row.className = 'room-row';
    const ongoing = r.phase !== 'waiting';
    const meta = document.createElement('div');
    meta.className = 'room-meta';
    meta.textContent = (r.pve ? '人机 · ' : '') + (ongoing ? '对局中 · ' : '')
      + `${r.count}/${r.max} 人` + ` · 房间号 ${r.code}`;
    const host = document.createElement('div');
    host.className = 'room-host';
    host.textContent = ongoing ? (r.players || []).join(' vs ') : r.host;
    const btn = document.createElement('button');
    btn.className = 'btn btn-primary btn-sm';
    // 已满的房间（含人机房）只能观战，点「入座」只会被人满挡回来
    const watchOnly = ongoing || r.count >= r.max;
    btn.textContent = watchOnly ? '观战' : '入座';
    btn.addEventListener('click', () => (watchOnly ? enterBsRoom(r.code) : joinBsRoom(r.code)));
    row.appendChild(host);
    row.appendChild(meta);
    row.appendChild(btn);
    bsRooms.appendChild(row);
  });
}

async function createBsRoom(pve) {
  bsLobbyMsg.textContent = '';
  const { status, data } = await api(pve ? '/api/battleship/bot' : '/api/battleship/create',
    { method: 'POST' });
  if (status === 200 && data.ok) enterBsRoom(data.code);
  else bsLobbyMsg.textContent = data.msg || '创建失败喵';
}

async function joinBsRoom(code) {
  bsLobbyMsg.textContent = '';
  const { status, data } = await api('/api/battleship/join', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: code }),
  });
  if (status === 200 && data.ok) enterBsRoom(data.code);
  else bsLobbyMsg.textContent = data.msg || '加入失败喵';
}

async function cancelBsRoom() {
  if (!bsCode) return;
  const { status, data } = await api('/api/battleship/cancel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: bsCode }),
  });
  if (status === 200 && data.ok) backToBsLobby();
  else bsMsg(data.msg || '取消失败喵');
}

async function bsAct(action, extra) {
  if (!bsCode || bsBusy) return false;
  bsBusy = true;
  bsBarrier++;
  const body = Object.assign({ code: bsCode, action: action }, extra || {});
  try {
    const { status, data } = await api('/api/battleship/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (status === 200 && data.ok) {
      if (!data.room) { backToBsLobby(); bsMsg('房间已解散喵'); return true; }
      bsSig = bsSignature(data.room);
      renderBsRoom(data.room);
      return true;
    }
    bsMsg(data.msg || '操作失败喵');
    return false;
  } finally {
    bsBusy = false;
  }
}

function bsSignature(r) {
  return JSON.stringify([
    r.phase, r.turn, r.players, r.my_board, r.enemy_board, r.spectate,
    r.reveal, r.last, r.result_lines, r.log.length,
    (r.rematch_votes || []).join(','), r.next_code,
  ]);
}

async function enterBsRoom(code) {
  clearInterval(bsLobbyTimer);
  bsLobbyTimer = null;
  bsCode = code;
  bsState = null;
  bsSig = null;
  bsBarrier++;
  bsBusy = false;
  bsSelShip = 0;
  bsOrient = 'h';
  bsLobby.classList.add('hidden');
  bsRoom.classList.remove('hidden');
  buildBsRoomDom();
  await pollBsRoom();
  clearInterval(bsRoomTimer);
  bsRoomTimer = setInterval(pollBsRoom, 1200);
}

async function pollBsRoom() {
  const code = bsCode;
  if (!code) return;
  const barrier = bsBarrier;
  const { status, data } = await api('/api/battleship/state?code=' + encodeURIComponent(code));
  if (code !== bsCode) return;      // 已离开或换了房间，丢弃旧响应
  if (barrier !== bsBarrier) return;   // 请求发出后有操作完成，这份状态已过期
  if (status === 401) { clearInterval(bsRoomTimer); bsPanel.classList.add('hidden'); showLogin(); return; }
  if (status === 404) { bsMsg('房间已结束喵'); backToBsLobby(); return; }
  if (status !== 200 || !data.ok) return;
  if (data.room.next_code) { enterBsRoom(data.room.next_code); return; }
  const s = bsSignature(data.room);
  if (s !== bsSig) {
    bsSig = s;
    renderBsRoom(data.room);
  }
}

function buildBsRoomDom() {
  bsRoom.innerHTML = `
    <div class="card fk-head">
      <div class="fk-head-top">
        <div class="fk-title">海战棋 · <span id="bs-status"></span></div>
        <div class="fk-head-right">
          <div class="fk-code">房间号 <b id="bs-code-show"></b></div>
          <div id="bs-spectate-badge" class="fk-spectate hidden">观战中</div>
        </div>
      </div>
      <div id="bs-players" class="fk-players"></div>
    </div>

    <div id="bs-waiting" class="card fk-card hidden">
      <div class="fk-info"><span id="bs-wait-info">等待另一位玩家入座</span>，现在是 <b id="bs-count"></b> 人（2 人开战），把房间号 <b id="bs-wait-code"></b> 发给朋友吧</div>
      <div class="actions">
        <button id="bs-start" class="btn btn-primary btn-sm" type="button">开始对局</button>
        <button id="bs-cancel" class="btn btn-ghost btn-sm" type="button">解散房间</button>
      </div>
    </div>

    <div id="bs-place" class="card fk-card hidden">
      <div class="panel-head">
        <div>
          <div id="bs-place-title" class="panel-title"></div>
          <div id="bs-place-hint" class="panel-sub"></div>
        </div>
        <div class="create-row bs-place-actions">
          <button id="bs-orient" class="btn btn-ghost btn-sm" type="button">方向：横</button>
          <button id="bs-random" class="btn btn-ghost btn-sm" type="button">随机布阵</button>
          <button id="bs-clear" class="btn btn-ghost btn-sm" type="button">清空</button>
        </div>
      </div>
      <div id="bs-fleet" class="bs-fleet"></div>
      <div class="bs-board-title">我方海域（点格子摆放选中的船）</div>
      <div id="bs-my-board-place" class="bs-board-wrap"></div>
      <div class="actions">
        <button id="bs-ready" class="btn btn-primary btn-sm" type="button">布阵完成</button>
        <button id="bs-unready" class="btn btn-ghost btn-sm hidden" type="button">取消确认</button>
      </div>
    </div>

    <div id="bs-battle" class="card fk-card hidden">
      <div class="panel-head">
        <div>
          <div id="bs-turn" class="panel-title"></div>
          <div id="bs-battle-hint" class="panel-sub"></div>
        </div>
      </div>
      <div class="bs-two-boards">
        <div class="bs-board-col">
          <div id="bs-my-title" class="bs-board-title">我方海域（你的船）</div>
          <div id="bs-my-board" class="bs-board-wrap"></div>
        </div>
        <div class="bs-board-col">
          <div id="bs-enemy-title" class="bs-board-title">敌方海域（点格子开炮）</div>
          <div id="bs-enemy-board" class="bs-board-wrap"></div>
        </div>
      </div>
    </div>

    <div id="bs-result" class="card fk-result hidden"></div>

    <div class="card fk-card">
      <div class="panel-title">对局记录</div>
      <div id="bs-log" class="log"></div>
    </div>

    <div class="actions">
      <button id="bs-giveup" class="btn btn-ghost btn-sm" type="button">认输</button>
      <button id="bs-leave" class="btn btn-ghost btn-sm" type="button">离开房间</button>
      <button id="bs-back-lobby" class="btn btn-ghost btn-sm" type="button">返回大厅</button>
    </div>`;

  document.getElementById('bs-start').addEventListener('click', () => bsAct('start'));
  document.getElementById('bs-cancel').addEventListener('click', cancelBsRoom);
  document.getElementById('bs-leave').addEventListener('click', leaveBsRoom);
  document.getElementById('bs-giveup').addEventListener('click', () => {
    if (window.confirm('确定认输吗？本局会直接判对手获胜喵')) bsAct('giveup');
  });
  document.getElementById('bs-back-lobby').addEventListener('click', backToBsLobby);
  document.getElementById('bs-orient').addEventListener('click', () => {
    bsOrient = bsOrient === 'h' ? 'v' : 'h';
    renderBsPlace(bsState);
  });
  document.getElementById('bs-random').addEventListener('click', () => bsAct('random'));
  document.getElementById('bs-clear').addEventListener('click', () => bsAct('clear'));
  document.getElementById('bs-ready').addEventListener('click', () => bsAct('ready'));
  document.getElementById('bs-unready').addEventListener('click', () => bsAct('unready'));
}

async function leaveBsRoom() {
  if (!bsCode) { backToBsLobby(); return; }
  if (!window.confirm('确定离开房间吗？对局中离开会直接判对手获胜喵')) return;
  if (await bsAct('leave')) backToBsLobby();
}

function renderBsRoom(state) {
  bsState = state;
  document.getElementById('bs-status').textContent = state.phase === 'waiting'
    ? '等待开始' : (state.phase === 'placing' ? '布阵中'
      : (state.phase === 'finished' ? '对局结束' : '对战中'));
  document.getElementById('bs-code-show').textContent = state.code;
  document.getElementById('bs-wait-code').textContent = state.code;

  const isWaiting = state.phase === 'waiting';
  const isPlacing = state.phase === 'placing';
  const isPlay = state.phase === 'playing';
  const isOver = state.phase === 'finished';
  fkToggle('bs-waiting', isWaiting);
  fkToggle('bs-result', isOver);

  const spectator = !state.is_player;
  document.getElementById('bs-spectate-badge').classList.toggle('hidden', !spectator);
  document.getElementById('bs-leave').classList.toggle('hidden', spectator);
  document.getElementById('bs-giveup').classList.toggle('hidden',
    !isPlay || spectator || (state.players[state.my_index] && state.players[state.my_index].given_up));
  // 观战看不到自己的布阵板，改成看两块已挨炮的海域
  fkToggle('bs-place', isPlacing && !spectator);
  fkToggle('bs-battle', isPlay || isOver || (isPlacing && spectator));
  if (isWaiting) {
    document.getElementById('bs-count').textContent = state.players.length;
    document.getElementById('bs-wait-info').textContent = state.players.some((p) => p.bot)
      ? '人机对战，电脑喵已就座' : '等待另一位玩家入座';
    document.getElementById('bs-start').classList.toggle('hidden', spectator || state.my_index !== 0);
    document.getElementById('bs-cancel').classList.toggle('hidden', spectator || state.my_index !== 0);
  }

  renderBsPlayers(state);
  if (isPlacing && !spectator) renderBsPlace(state);
  if (isPlay || isOver || (isPlacing && spectator)) renderBsBattle(state);
  if (isOver) renderBsResult(state);
  renderBsLog(state);
}

function renderBsPlayers(state) {
  const wrap = document.getElementById('bs-players');
  wrap.innerHTML = '';
  state.players.forEach((p, i) => {
    const div = document.createElement('div');
    div.className = 'fk-player'
      + (i === state.turn && state.phase === 'playing' ? ' active' : '')
      + (i === state.my_index ? ' you' : '');
    const stateText = p.left ? '（已离开）' : (p.given_up ? '（已认输）' : (p.ready ? '（已布阵）' : ''));
    div.innerHTML = `<div class="pname">${esc(p.name)}${p.bot ? '（电脑）' : ''}${i === state.my_index ? '（你）' : ''}`
      + `${stateText}</div>`
      + `<div class="ptotal">${p.ships_left}/${state.fleet.length} 艘</div>`;
    wrap.appendChild(div);
  });
}

function renderBsFleet(state) {
  const wrap = document.getElementById('bs-fleet');
  const ships = (state.my_board && state.my_board.ships) || [];
  wrap.innerHTML = '';
  ships.forEach((s, i) => {
    const chip = document.createElement('div');
    chip.className = 'bs-chip' + (i === bsSelShip ? ' sel' : '') + (s.cells.length ? ' placed' : '');
    const main = document.createElement('button');
    main.type = 'button';
    main.className = 'bs-chip-main';
    main.textContent = `${s.name} · ${s.size}格`;
    main.addEventListener('click', () => {
      // 已摆好的船再点一次 = 选中它并重新落子（换位置）
      bsSelShip = i;
      renderBsPlace(bsState);
    });
    chip.appendChild(main);
    if (s.cells.length) {
      const off = document.createElement('button');
      off.type = 'button';
      off.className = 'bs-chip-off';
      off.textContent = '取下';
      off.addEventListener('click', () => bsAct('unplace', { index: i }));
      chip.appendChild(off);
    }
    wrap.appendChild(chip);
  });
}

function renderBsPlace(state) {
  if (!state || !state.my_board) return;
  const ships = state.my_board.ships || [];
  const placed = ships.filter((s) => s.cells.length).length;
  const me = state.players[state.my_index] || {};
  const ready = !!me.ready;
  document.getElementById('bs-place-title').textContent = ready
    ? '已确认布阵，等待对手' : '布阵：选船 → 选方向 → 点棋盘';
  document.getElementById('bs-place-hint').textContent =
    `已摆 ${placed}/${state.fleet.length} 艘；船不能重叠，也不能相邻（斜着挨着也不行）`;

  renderBsFleet(state);
  const host = document.getElementById('bs-my-board-place');
  host.innerHTML = bsBoardHtml({ ships: ships, shots: {}, clickable: !ready });
  if (!ready) {
    host.querySelectorAll('.bs-cell').forEach((el) => {
      el.addEventListener('click', () => bsPlaceShip(el.dataset.cell));
    });
  }
  document.getElementById('bs-ready').classList.toggle('hidden', ready);
  document.getElementById('bs-unready').classList.toggle('hidden', !ready);
  document.getElementById('bs-random').disabled = ready;
  document.getElementById('bs-clear').disabled = ready;
  document.getElementById('bs-orient').disabled = ready;
  document.getElementById('bs-orient').textContent = '方向：' + (bsOrient === 'h' ? '横' : '竖');
}

async function bsPlaceShip(cell) {
  if (await bsAct('place', { index: bsSelShip, cell: cell, orient: bsOrient })) {
    const ships = (bsState && bsState.my_board && bsState.my_board.ships) || [];
    const next = ships.findIndex((s) => !s.cells.length);
    if (next >= 0) bsSelShip = next;
    renderBsPlace(bsState);
  }
}

function bsFire(cell) {
  bsAct('fire', { cell: cell });
}

function bsBoardHtml(opt) {
  const shipMap = {};
  (opt.ships || []).forEach((s) => {
    (s.cells || []).forEach((c) => { shipMap[c] = s; });
  });
  const shots = opt.shots || {};
  const cells = [];
  cells.push('<div class="bs-corner"></div>');
  for (let c = 0; c < BS_SIZE; c++) cells.push(`<div class="bs-head">${BS_COLS[c]}</div>`);
  for (let r = 1; r <= BS_SIZE; r++) {
    cells.push(`<div class="bs-head">${r}</div>`);
    for (let c = 0; c < BS_SIZE; c++) {
      const key = BS_COLS[c] + r;
      const ship = shipMap[key];
      const shot = shots[key];
      const cls = ['bs-cell', (c + r) % 2 ? 'bs-odd' : ''];
      if (ship) cls.push('bs-ship');
      if (ship && ship.sunk) cls.push('bs-destroyed');
      if (shot === 'hit') cls.push('bs-hit');
      if (shot === 'miss') cls.push('bs-miss');
      if (opt.clickable && !shot) cls.push('bs-open');
      const mark = shot === 'hit' ? '✕' : (shot === 'miss' ? '·' : '');
      cells.push(`<div class="${cls.filter(Boolean).join(' ')}" data-cell="${key}">${mark}</div>`);
    }
  }
  return `<div class="bs-grid">${cells.join('')}</div>`;
}

function renderBsBattle(state) {
  const spectator = !state.is_player;
  const over = state.phase === 'finished';
  const turnName = state.players[state.turn] ? state.players[state.turn].name : '';
  const turnEl = document.getElementById('bs-turn');
  if (over) {
    turnEl.textContent = '对局结束';
    turnEl.classList.remove('waiting');
  } else if (state.phase === 'placing') {
    turnEl.textContent = '布阵中';
    turnEl.classList.add('waiting');
  } else if (spectator) {
    turnEl.textContent = `${turnName} 正在开炮……`;
    turnEl.classList.add('waiting');
  } else if (state.is_turn) {
    turnEl.textContent = '轮到你开炮';
    turnEl.classList.remove('waiting');
  } else {
    turnEl.textContent = `${turnName} 正在开炮……`;
    turnEl.classList.add('waiting');
  }
  document.getElementById('bs-battle-hint').textContent = over
    ? '双方舰船位置已公开'
    : (state.phase === 'placing' ? '双方正在布阵，看不到舰船位置'
      : (spectator ? '观战中：看不到双方的舰船位置，只能看到已打出的炮'
        : '点击「敌方海域」的格子开炮；打中继续、打空换手'));

  const reveal = state.reveal || null;
  const myTitle = document.getElementById('bs-my-title');
  const enemyTitle = document.getElementById('bs-enemy-title');
  const myHost = document.getElementById('bs-my-board');
  const enemyHost = document.getElementById('bs-enemy-board');

  if (spectator) {
    const spec = state.spectate || [];
    const boards = reveal && reveal.length >= 2 ? reveal : [];
    myTitle.textContent = (spec[0] ? spec[0].name : '玩家一') + ' 的海域';
    enemyTitle.textContent = (spec[1] ? spec[1].name : '玩家二') + ' 的海域';
    myHost.innerHTML = bsBoardHtml({
      ships: boards[0] ? boards[0].ships : [],
      shots: spec[0] ? spec[0].shots : {},
    });
    enemyHost.innerHTML = bsBoardHtml({
      ships: boards[1] ? boards[1].ships : [],
      shots: spec[1] ? spec[1].shots : {},
    });
    return;
  }

  const mine = state.my_board || { ships: [], shots: {} };
  const enemy = state.enemy_board || { shots: {} };
  const oppIdx = 1 - state.my_index;
  const myShips = reveal ? ((reveal[state.my_index] || {}).ships || []) : (mine.ships || []);
  const enemyShips = reveal ? ((reveal[oppIdx] || {}).ships || []) : [];
  myTitle.textContent = '我方海域（你的船）';
  enemyTitle.textContent = over ? '敌方海域（已公开）' : '敌方海域（点格子开炮）';
  myHost.innerHTML = bsBoardHtml({ ships: myShips, shots: mine.shots || {} });
  enemyHost.innerHTML = bsBoardHtml({
    ships: enemyShips,
    shots: enemy.shots || {},
    clickable: !over && state.is_turn,
  });
  if (!over && state.is_turn) {
    enemyHost.querySelectorAll('.bs-cell').forEach((el) => {
      el.addEventListener('click', () => bsFire(el.dataset.cell));
    });
  }
}

function renderBsResult(state) {
  const lines = state.result_lines || [];
  const box = document.getElementById('bs-result');
  const need = state.rematch_need || 0;
  const voted = (state.rematch_votes || []).length;
  let btn = '';
  if (state.is_player && state.i_voted) {
    btn = `<button class="btn btn-primary btn-sm" type="button" disabled>已同意，等待对手（${voted}/${need}）</button>`;
  } else if (state.is_player) {
    btn = `<button class="btn btn-primary btn-sm bs-rematch" type="button">再来一局（${voted}/${need}）</button>`;
  }
  box.innerHTML =
    '<div class="panel-title">对局结束</div>'
    + lines.map((l) => `<div class="line">${esc(l)}</div>`).join('')
    + btn;
  const b = box.querySelector('.bs-rematch');
  if (b) b.addEventListener('click', rematchBs);
}

async function rematchBs() {
  if (!bsCode) return;
  const { status, data } = await api('/api/battleship/rematch', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: bsCode }),
  });
  if (status === 200 && data.ok) {
    if (data.code) enterBsRoom(data.code);
    else pollBsRoom();       // 已记录同意，刷新进度后等待对手
    return;
  }
  bsMsg(data.msg || '再来一局失败喵');
}

function renderBsLog(state) {
  const box = document.getElementById('bs-log');
  box.innerHTML = '';
  state.log.forEach((l) => {
    const d = document.createElement('div');
    d.textContent = l;
    box.appendChild(d);
  });
  box.scrollTop = box.scrollHeight;
}

document.getElementById('btn-battleship').addEventListener('click', enterBattleship);
document.getElementById('btn-bs-back').addEventListener('click', () => {
  closeGamePanels();
  refresh();
});
document.getElementById('btn-bs-create').addEventListener('click', () => createBsRoom(false));
document.getElementById('btn-bs-bot').addEventListener('click', () => createBsRoom(true));

// ==================== 顶部导航（喵喵远征队 / 小游戏 / 个人 / 管理） ====================

const mainNav = document.getElementById('main-nav');
const TAB_NAMES = ['expedition', 'games', 'cardgame', 'stock', 'feedback',
  'tournament', 'ucml', 'profile', 'admin'];
let currentTab = 'expedition';

function showTabNav() {
  mainNav.classList.remove('hidden');
}

function closeGamePanels() {
  [fkLobbyTimer, yzLobbyTimer, mjLobbyTimer, goldLobbyTimer,
    fkRoomTimer, yzRoomTimer, mjRoomTimer, goldRoomTimer,
    csLobbyTimer, csRoomTimer, bsLobbyTimer, bsRoomTimer]
    .forEach((t) => clearInterval(t));
  fkLobbyTimer = null;
  yzLobbyTimer = null;
  mjLobbyTimer = null;
  goldLobbyTimer = null;
  fkRoomTimer = null;
  yzRoomTimer = null;
  mjRoomTimer = null;
  goldRoomTimer = null;
  csLobbyTimer = null;
  csRoomTimer = null;
  bsLobbyTimer = null;
  bsRoomTimer = null;
  fkPanel.classList.add('hidden');
  yzPanel.classList.add('hidden');
  mjPanel.classList.add('hidden');
  goldPanel.classList.add('hidden');
  csPanel.classList.add('hidden');
  bsPanel.classList.add('hidden');
  hideChat('fk');
  hideChat('yz');
  hideChat('mj');
  hideChat('gold');
  homePanel.classList.remove('hidden');
}

function switchTab(name) {
  closeGamePanels();
  currentTab = name;
  mainNav.querySelectorAll('.nav-tab').forEach((b) => {
    b.classList.toggle('is-active', b.dataset.tab === name);
  });
  TAB_NAMES.forEach((k) => {
    document.getElementById('tab-' + k).classList.toggle('hidden', k !== name);
  });
  if (name === 'tournament') startTournamentPolling();
  else stopTournamentPolling();
  if (name === 'expedition') switchSub(currentSub);
  if (name === 'stock') loadStock();
  if (name === 'cardgame' && window.CardGame) CardGame.show();
  if (name === 'feedback') loadFeedback();
  if (name === 'ucml') loadUcml();
  if (name === 'profile') loadProfile();
}

mainNav.addEventListener('click', (event) => {
  const btn = event.target.closest('.nav-tab');
  if (btn) switchTab(btn.dataset.tab);
});

// ==================== 喵喵远征队 · 子页（远征 / 远征队 / 图鉴 / 绘图） ====================

const subtabsEl = document.querySelector('.subtabs');
const SUB_NAMES = ['expedition', 'team', 'pedia', 'relic', 'art'];
let currentSub = 'expedition';

function switchSub(name) {
  currentSub = name;
  subtabsEl.querySelectorAll('.subtab').forEach((b) => {
    b.classList.toggle('is-active', b.dataset.sub === name);
  });
  SUB_NAMES.forEach((k) => {
    document.getElementById('sub-' + k).classList.toggle('hidden', k !== name);
  });
  if (name === 'expedition') loadExpedition();
  if (name === 'team') loadTeam();
  if (name === 'pedia') loadPedia();
  if (name === 'relic') loadRelic();
  if (name === 'art') loadArt();
}

subtabsEl.addEventListener('click', (event) => {
  const btn = event.target.closest('.subtab');
  if (btn) switchSub(btn.dataset.sub);
});

function afterShowHome() {
  showTabNav();
  switchTab(currentTab);
}

function portraitUrl(name) {
  return name ? '/catexp/cats/thumb/' + encodeURIComponent(name) + '.webp' : '';
}
function portraitFallback(name) {
  return name ? '/catexp/cats/' + encodeURIComponent(name) + '.png' : '';
}

function originUrl(name) {
  return name ? '/catexp/origins/thumb/' + encodeURIComponent(name) + '.webp' : '';
}
function originFallback(name) {
  return name ? '/catexp/origins/' + encodeURIComponent(name) + '.png' : '';
}

function artUrl(name, dir) {
  return name ? '/catexp/' + dir + '/large/' + encodeURIComponent(name) + '.webp' : '';
}
function artFallback(name, dir) {
  return name ? '/catexp/' + dir + '/' + encodeURIComponent(name) + '.png' : '';
}

function attrImg(cls, url, alt, fallback) {
  if (!url) return '';
  const fb = fallback ? ` onerror="this.onerror=null;this.src='${esc(fallback)}'"` : '';
  return `<img class="${cls}" src="${url}" alt="${esc(alt)}" loading="lazy"${fb}>`;
}

// ---------- 远征 ----------

const expTitle = document.getElementById('exp-title');
const expSub = document.getElementById('exp-sub');
const expStory = document.getElementById('exp-story');
const expBoss = document.getElementById('exp-boss');
const expHpText = document.getElementById('exp-hp-text');
const expHpFill = document.getElementById('exp-hp-fill');
const expMeta = document.getElementById('exp-meta');
const expRewards = document.getElementById('exp-rewards');
const expRank = document.getElementById('exp-rank');
const expMsgEl = document.getElementById('exp-msg');
const btnExpRun = document.getElementById('btn-exp-run');

function expSetMsg(text) {
  expMsgEl.textContent = text || '';
}

function rewardText(r) {
  return `🐟${r.fish} 💎${r.eye}`;
}

async function loadExpedition() {
  expSetMsg('');
  const { status, data } = await api('/api/expedition/state');
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) { expSetMsg(data.msg || '读取远征状态失败喵'); return; }
  renderExpedition(data.state);
  loadSummonPools();
  loadInsurance();
}

function renderExpedition(s) {
  expTitle.textContent = `${s.act_name} · 第 ${s.stage} 关`;
  expSub.textContent = `地形：${s.terrain}`;
  expBoss.textContent = `Boss：${s.boss_name}`;

  const story = s.boss_text || s.story_text;
  expStory.classList.toggle('hidden', !story);
  expStory.textContent = story || '';

  if (s.hidden) {
    expHpText.textContent = '血量：???';
    expHpFill.style.width = '100%';
    expHpFill.classList.add('unknown');
  } else {
    expHpText.textContent = `血量：${s.boss_hp} / ${s.boss_max}（${s.percent}%）`;
    expHpFill.style.width = `${Math.max(0, Math.min(100, s.percent))}%`;
    expHpFill.classList.remove('unknown');
  }

  expMeta.textContent = s.ran_today ? '你今天已经远征过了，明天再来喵' : '你还没远征，点右上角「远征」出手';

  const rw = s.rewards;
  expRewards.innerHTML = `
    <div class="exp-rw-row"><span class="exp-rw-tag">通关奖励（全员）</span>${rewardText(rw.clear)}</div>
    <div class="exp-rw-row"><span class="exp-rw-tag">最暴力 / 最平和 / 最幸运 / 最后刀</span>${rewardText(rw.knife)}</div>`;

  if (!s.mult_count) {
    expRank.innerHTML = '<p class="room-empty">还没有人出手喵</p>';
  } else {
    const knifeRow = (r, tag) => `
      <div class="rank-row">
        <span class="rank-no">${tag}</span>
        ${avatarHtml(r)}
        <span class="rank-name">${esc(r.name)}</span>
        <span class="rank-val">×${Number(r.mult).toFixed(4)}</span>
        <span class="rank-reward">${esc(r.date)}</span>
      </div>`;
    expRank.innerHTML = '<div class="rank-head">最暴力刀</div>'
      + s.mult_high.map((r) => knifeRow(r, '🗡️')).join('')
      + '<div class="rank-head">最平和刀</div>'
      + s.mult_low.map((r) => knifeRow(r, '🌿')).join('');
  }

  btnExpRun.disabled = !!s.ran_today;
  btnExpRun.textContent = s.ran_today ? '今日已远征' : '远征';
  renderWallet(s);
}

btnExpRun.addEventListener('click', async () => {
  btnExpRun.disabled = true;
  expSetMsg('远征中…');
  const { status, data } = await api('/api/expedition/run', { method: 'POST' });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    expSetMsg(data.msg || '远征失败喵');
    btnExpRun.disabled = false;
    return;
  }
  expSetMsg('');
  document.getElementById('exp-result-card').classList.remove('hidden');
  document.getElementById('exp-result').textContent = (data.lines || []).join('\n');
  if (data.state) renderExpedition(data.state);
  refresh();   // 鱼干/猫眼石可能变化，顺带刷新顶部属性
});

// ---------- 签到 / 抽卡 ----------

const walletSub = document.getElementById('wallet-sub');
const btnSignin = document.getElementById('btn-signin');
const summonCount = document.getElementById('summon-count');
const summonPool = document.getElementById('summon-pool');
const btnSummon = document.getElementById('btn-summon');
const summonHint = document.getElementById('summon-hint');
const summonMsg = document.getElementById('summon-msg');
const summonResult = document.getElementById('summon-result');

let summonCost = 100;

function setSummonMsg(text, ok) {
  summonMsg.textContent = text || '';
  summonMsg.className = ok ? 'msg ok' : 'msg';
}

function updateSummonHint() {
  const n = Math.max(1, Number(summonCount.value) || 1);
  summonHint.textContent = `单抽 ${summonCost} 鱼干，本次需 ${n * summonCost} 鱼干`;
}

function renderWallet(s) {
  summonCost = s.summon_cost;
  walletSub.textContent = `鱼干 ${s.fish} | 猫眼石 ${s.eye_stones} | 今日签到：${s.signin_done ? '已签' : '未签'}`;
  btnSignin.disabled = !!s.signin_done;
  btnSignin.textContent = s.signin_done ? '今日已签' : '签到';
  updateSummonHint();
  renderInsurance(s.insurance);
}

async function loadSummonPools() {
  if (summonPool.dataset.filled === '1') return;
  const idx = await fetchCatIndex();
  if (!idx) return;
  summonPool.innerHTML = '<option value="全">全部卡池</option>'
    + idx.pools.filter((p) => p.key !== 'default')
      .map((p) => `<option value="${esc(p.key)}">${esc(p.name)}（${p.count} 张）</option>`).join('');
  summonPool.dataset.filled = '1';
}

summonCount.addEventListener('input', updateSummonHint);

btnSignin.addEventListener('click', async () => {
  btnSignin.disabled = true;
  setSummonMsg('签到中…', false);
  const { status, data } = await api('/api/cat/signin', { method: 'POST' });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    setSummonMsg(data.msg || '签到失败喵', false);
    btnSignin.disabled = false;
    return;
  }
  setSummonMsg((data.lines || []).join('　'), true);
  refresh();
});

btnSummon.addEventListener('click', async () => {
  const n = Math.max(1, Number(summonCount.value) || 1);
  btnSummon.disabled = true;
  setSummonMsg('抽卡中…', false);
  summonResult.innerHTML = '';
  const { status, data } = await api('/api/cat/summon', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ count: n, pool: summonPool.value }),
  });
  btnSummon.disabled = false;
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    setSummonMsg(data.msg || '抽卡失败喵', false);
    return;
  }
  const head = `共 ${data.drawn.length} 只，消耗 ${data.cost} 鱼干`;
  const eventText = insuranceEventText(data.insurance_event);
  const payoutDrawn = (data.insurance_event && data.insurance_event.payout
    && data.insurance_event.payout.drawn) || [];
  const fullHead = data.lucky ? `✨ 欧气爆发！一抽变十连！${head}` : head;
  setSummonMsg(eventText ? `${fullHead}　${eventText}` : fullHead, true);
  renderSummonResult(data.drawn.concat(payoutDrawn));
  renderInsurance(data.insurance);
  refresh();
});

function insuranceEventText(event) {
  if (!event) return '';
  if (event.status === 'paid') return `🛡 保险赔付：${event.payout ? event.payout.text : ''}`;
  if (event.status === 'failed') {
    return `🛡 保单失效：第 ${event.order} 抽出现${rarityName(event.rarity)}「${event.name}」`;
  }
  if (event.status === 'skipped') return '🛡 欧气十连不消耗保单进度';
  if (event.status === 'active') return `🛡 保单进度 ${event.used}/${event.window}`;
  return '';
}

function renderSummonResult(drawn) {
  summonResult.innerHTML = drawn.map((r) => {
    let desc;
    if (r.refunded) desc = `已满星，返还 ${r.refund_amt} 鱼干`;
    else if (r.is_new) desc = '<span class="summon-new">新喵喵 · 已进队</span>';
    else {
      desc = `升到 ★${r.star}`;
      if (r.job_up) desc += `，转职为 ${esc(r.job)}`;
    }
    return `<div class="summon-row r-${r.rarity}">
      ${attrImg('summon-icon', portraitUrl(r.portrait), r.name, portraitFallback(r.portrait))}
      <div class="summon-info">
        <div class="summon-name">${esc(r.name)}
          <span class="summon-rarity">${esc(rarityName(r.rarity))}</span></div>
        <div class="summon-desc">${desc}</div>
      </div>
      <div class="summon-star">★${r.star}</div>
    </div>`;
  }).join('');
}

// ---------- 喵保险 ----------

const insStatus = document.getElementById('ins-status');
const insTiers = document.getElementById('ins-tiers');
const insMsg = document.getElementById('ins-msg');
let insTiersFilled = false;

function renderInsurance(ins) {
  if (!ins) {
    insStatus.textContent = '未购买 · 十抽全普通即赔付';
    return;
  }
  insStatus.textContent = `${ins.tier_name} 生效中 · 进度 ${ins.used}/${ins.window} · ${ins.payout_text}`;
}

async function loadInsurance() {
  const { status, data } = await api('/api/cat/insurance');
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  renderInsurance(data.insurance);
  if (insTiersFilled) return;
  insTiers.innerHTML = data.tiers.map((t) => {
    const cost = t.cost_fish ? `${t.cost_fish} 鱼干` : `${t.cost_eye} 猫眼石`;
    return `<button class="ins-btn" data-tier="${esc(t.key)}" type="button">
      <span class="ins-btn-name">${esc(t.name)}</span>
      <span class="ins-btn-cost">${esc(cost)}</span>
      <span class="ins-btn-pay">${esc(t.payout_text)}</span>
    </button>`;
  }).join('');
  insTiers.querySelectorAll('.ins-btn').forEach((btn) => {
    btn.addEventListener('click', () => buyInsurance(btn.dataset.tier));
  });
  insTiersFilled = true;
}

async function buyInsurance(tier) {
  insMsg.textContent = '购买中…';
  insMsg.className = 'msg';
  const { status, data } = await api('/api/cat/insurance/buy', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ tier }),
  });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    insMsg.textContent = data.msg || '购买失败喵';
    return;
  }
  insMsg.textContent = `购买成功：${data.insurance.tier_name} 生效中`;
  insMsg.className = 'msg ok';
  renderInsurance(data.insurance);
  refresh();
}

// ---------- 远征队 ----------

const teamStats = document.getElementById('team-stats');
const teamCats = document.getElementById('team-cats');

async function loadTeam() {
  const { status, data } = await api('/api/cat/collection');
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  const t = data.team;
  const info = t.info;
  const rows = [
    ['喵喵', info.cats], ['满星', info.max_star], ['基础战力', info.base_power],
    ['鱼干', info.fish], ['猫眼石', info.eye_stones],
    ['累计签到', info.signin_total],
    ['连续签到', info.signin_streak], ['累计抽喵', info.summon_count],
    ['远征次数', info.expedition_total], ['远征总伤害', info.expedition_damage],
  ];
  teamStats.innerHTML = rows.map(([label, val]) => `
    <div class="stat"><div class="stat-num">${val}</div><div class="stat-label">${label}</div></div>`).join('');

  if (!t.cats.length) {
    teamCats.innerHTML = '<p class="room-empty">还没有喵喵，去群里发「抽喵喵」抽几只吧</p>';
    return;
  }
  teamCats.innerHTML = t.cats.map((c) => {
    const photo = attrImg('cat-icon', portraitUrl(c.portrait), c.name, portraitFallback(c.portrait));
    return `<div class="cat-cell owned r-${c.rarity}" data-id="${esc(c.id)}">
      ${photo}
      <div class="cat-name">${esc(c.name)}</div>
      <div class="cat-tags"><span class="cat-star">★${c.star}</span>
        <span class="cat-job">${esc(c.job || '—')}</span></div>
      <div class="cat-sub">${esc(c.country_name)} · 战力 ${c.power}</div>
    </div>`;
  }).join('');
  bindCatCells(teamCats);
}

// ---------- 图鉴 ----------

let catIndexCache = null;
let pediaMode = 'country';

async function fetchCatIndex() {
  if (catIndexCache) return catIndexCache;
  const { status, data } = await api('/api/cat/index');
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return null; }
  if (status !== 200 || !data.ok) return null;
  catIndexCache = data.index;
  return catIndexCache;
}

const pediaBody = document.getElementById('pedia-body');
const pediaSub = document.getElementById('pedia-sub');
const pediaModes = document.getElementById('pedia-modes');

async function loadPedia() {
  const idx = await fetchCatIndex();
  if (!idx) return;
  pediaSub.textContent = `已收集 ${idx.owned_count} / ${idx.total_count}`;
  renderPedia();
}

pediaModes.addEventListener('click', (event) => {
  const btn = event.target.closest('.seg-btn');
  if (!btn || btn.dataset.mode === pediaMode) return;
  pediaMode = btn.dataset.mode;
  pediaModes.querySelectorAll('.seg-btn').forEach((b) => {
    b.classList.toggle('is-active', b.dataset.mode === pediaMode);
  });
  renderPedia();
});

function catCellHtml(cat) {
  const owned = cat.star > 0;
  if (!owned) {
    return `<div class="cat-cell unknown"><div class="cat-unknown">?</div>
      <div class="cat-name dim">？？？</div></div>`;
  }
  const photo = attrImg('cat-icon', portraitUrl(cat.portrait), cat.name, portraitFallback(cat.portrait));
  return `<div class="cat-cell owned r-${cat.rarity}" data-id="${esc(cat.id)}">
    ${photo}
    <div class="cat-name">${esc(cat.name)}</div>
    <div class="cat-tags"><span class="cat-star">★${cat.star}</span>
      <span class="cat-job">${esc(cat.job || '—')}</span></div>
    <div class="cat-sub">${esc(cat.trait)}</div>
  </div>`;
}

function bindCatCells(root) {
  root.querySelectorAll('.cat-cell.owned').forEach((el) => {
    el.addEventListener('click', () => openCatDetail(el.dataset.id));
  });
}

function renderPedia() {
  const idx = catIndexCache;
  if (!idx) return;
  const byId = {};
  idx.cats.forEach((c) => { byId[c.id] = c; });
  let html = '';

  if (pediaMode === 'country') {
    Object.keys(idx.countries).sort().forEach((code) => {
      const cats = idx.cats.filter((c) => c.country === code);
      if (!cats.length) return;
      const got = cats.filter((c) => c.star > 0).length;
      const name = idx.countries[code];
      html += `<div class="pedia-group">
        <div class="pedia-head">
          ${attrImg('pedia-flag', originUrl(name), name, originFallback(name))}
          <span class="pedia-title">${esc(name)}</span>
          <span class="pedia-progress">${got}/${cats.length}</span>
        </div>
        <div class="cat-grid">${cats.map(catCellHtml).join('')}</div>
      </div>`;
    });
  } else {
    idx.pools.forEach((p) => {
      const cats = p.ids.map((id) => byId[id]).filter(Boolean);
      const got = cats.filter((c) => c.star > 0).length;
      html += `<div class="pedia-group">
        <div class="pedia-head">
          <span class="pedia-title">${esc(p.name)}</span>
          <span class="pedia-progress">${got}/${cats.length}</span>
        </div>
        <div class="cat-grid">${cats.map(catCellHtml).join('')}</div>
      </div>`;
    });
  }
  pediaBody.innerHTML = html;
  bindCatCells(pediaBody);
}

// ---------- 绘图 ----------

const artCountry = document.getElementById('art-country');
const artMsg = document.getElementById('art-msg');
const artBookWrap = document.getElementById('art-book-wrap');
const artBook = document.getElementById('art-book');

async function loadArt() {
  const artMap = document.getElementById('art-map');
  artMap.onerror = () => { artMap.onerror = null; artMap.src = artFallback('地图', 'data'); };
  artMap.src = artUrl('地图', 'data');
  document.getElementById('art-acts').innerHTML = ['act1_story', 'act1_boss', 'act1_clear'].map((n) => {
    const label = { act1_story: '第一幕 · 剧情', act1_boss: '第一幕 · Boss', act1_clear: '第一幕 · 通关' }[n];
    return `<figure class="art-fig">
      <img class="art-img" src="${artUrl(n, 'expedition')}" alt="${esc(label)}" loading="lazy"
           onerror="this.onerror=null;this.src='${esc(artFallback(n, 'expedition'))}'">
      <figcaption>${esc(label)}</figcaption>
    </figure>`;
  }).join('');

  const idx = await fetchCatIndex();
  if (!idx || artCountry.options.length) return;
  Object.keys(idx.countries).sort().forEach((code) => {
    const opt = document.createElement('option');
    opt.value = code;
    opt.textContent = `${code} ${idx.countries[code]}`;
    artCountry.appendChild(opt);
  });
}

document.getElementById('btn-art-book').addEventListener('click', () => {
  const code = artCountry.value;
  if (!code) { artMsg.textContent = '先选一个国家喵'; return; }
  artMsg.textContent = '生成中…';
  artBookWrap.classList.remove('hidden');
  artBook.onload = () => { artMsg.textContent = ''; };
  artBook.onerror = () => { artMsg.textContent = '图鉴生成失败喵'; };
  artBook.src = `/api/cat/book?code=${encodeURIComponent(code)}&t=${Date.now()}`;
});

// ==================== 喵喵远征队 · 遗物研究 ====================

const relicCountriesEl = document.getElementById('relic-countries');
const relicMsgEl = document.getElementById('relic-msg');
const relicRankBody = document.getElementById('relic-rank-body');
let relicData = null;
let relicPick = null;

async function loadRelic() {
  relicMsgEl.textContent = '';
  relicMsgEl.classList.remove('ok');
  const { status, data } = await api('/api/relic/overview');
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    relicCountriesEl.innerHTML = `<p class="room-empty">${esc(data.msg || '加载失败喵')}</p>`;
    return;
  }
  relicData = data;
  if (!relicPick) {
    // 默认选中第一个国家的当前研究项目
    const country = data.countries.find((c) => c.projects.some((p) => p.status === 'current'));
    if (country) {
      const cur = country.projects.find((p) => p.status === 'current');
      relicPick = { code: country.code, tier: cur.tier - 1 };
    }
  }
  renderRelic();
  if (relicPick) loadRelicRank(relicPick.code, relicPick.tier);
}

function renderRelic() {
  if (!relicData) return;
  const data = relicData;
  const used = data.used_today;
  const total = data.total || {};
  const luck = total.rate == null ? '—' : `${total.rate > 0 ? '+' : ''}${total.rate}%`;
  document.getElementById('relic-status').textContent =
    `全服共享进度 · 今日研究机会${used ? '已用完' : '可用'}`
    + ` · 鱼干 ${data.fish} · 猫眼石 ${data.eye_stones}`
    + ` · 全体实际 ${total.actual ?? 0} / 期望 ${total.expected ?? 0}（${luck}）`;
  relicCountriesEl.innerHTML = data.countries.map((c) => {
    const cur = c.projects.find((p) => p.status === 'current');
    const doneAll = c.unlocked >= c.total;
    const bar = cur ? `
      <div class="exp-hp">
        <div class="exp-hp-label">
          <span>第${cur.tier}件 进度</span>
          <span>${cur.progress}/${cur.need} · 斩杀线 ${cur.kill_line}</span>
        </div>
        <div class="exp-hp-bar">
          <div class="exp-hp-fill" style="width:${Math.min(100, cur.progress / cur.need * 100).toFixed(1)}%"></div>
        </div>
      </div>` : '';
    const btn = doneAll
      ? '<span class="hint">已全部解锁</span>'
      : `<button class="btn btn-primary btn-sm" data-relic-run="${esc(c.code)}" type="button"${used ? ' disabled' : ''}>研究</button>`;
    const picks = c.projects.map((p) => {
      const active = relicPick && relicPick.code === c.code && relicPick.tier === p.tier - 1;
      let label;
      if (p.status === 'done') label = `✅ ${esc(p.name)}`;
      else if (p.status === 'current') label = `⏳ 第${p.tier}件·研究中`;
      else label = `🔒 第${p.tier}件`;
      return `<button class="relic-project${active ? ' is-active' : ''}"`
        + ` data-relic-code="${esc(c.code)}" data-relic-tier="${p.tier - 1}" type="button">`
        + `${label}<span class="relic-rec">${p.people}人/${p.records}次</span></button>`;
    }).join('');
    const rar = Object.keys(c.rarity_counts).length
      ? Object.entries(c.rarity_counts)
        .map(([r, n]) => `${esc(data.rarity_names[r] || r)}×${n}`).join(' ')
      : '无该国喵喵';
    return `<div class="relic-country">
      <div class="relic-country-head">
        <b>${esc(c.name)}</b>
        <span class="relic-meta">研究力 ${c.total_score}（${data.base_score}+${c.score}，${rar}）`
        + ` · 成功率 ${(c.chance * 100).toFixed(2)}%`
        + ` · 尤里卡 ${(c.eureka * 100).toFixed(2)}%</span>
        ${btn}
      </div>
      ${bar}
      <div class="relic-projects">${picks}</div>
    </div>`;
  }).join('');
}

async function loadRelicRank(code, tier) {
  relicPick = { code, tier };
  renderRelic();
  const { status, data } = await api(
    `/api/relic/rank?code=${encodeURIComponent(code)}&tier=${tier}`);
  const titleEl = document.getElementById('relic-rank-title');
  const subEl = document.getElementById('relic-rank-sub');
  if (status !== 200 || !data.ok) {
    titleEl.textContent = '研究排行';
    subEl.textContent = '';
    relicRankBody.innerHTML = `<p class="msg">${esc(data.msg || '加载失败喵')}</p>`;
    return;
  }
  titleEl.textContent = `研究排行 · ${data.country} · ${data.title}`;
  subEl.textContent = data.status === 'current'
    ? `进度 ${data.progress}/${data.need}｜斩杀线 ${data.kill_line}｜${data.players} 人 / ${data.records} 次`
    : `已完成｜${data.players} 人 / ${data.records} 次`;
  if (!data.rows.length) {
    relicRankBody.innerHTML = '<p class="room-empty">这个项目还没有研究记录喵～</p>';
    return;
  }
  const progressRows = data.rows.map((r, i) => `
    <div class="rank-row">
      <span class="rank-no">${i + 1}</span>
      ${avatarHtml(r)}
      <span class="rank-name">${esc(r.name)}</span>
      <span class="rank-val">${r.rate == null ? '—' : `${r.rate > 0 ? '+' : ''}${r.rate}%`}</span>
      <span class="rank-reward">期望 ${r.expected}｜实际 ${r.actual}｜${r.count}次</span>
    </div>`).join('');
  const total = data.total || {};
  const totalRate = total.rate == null ? '—'
    : `${total.rate > 0 ? '+' : ''}${total.rate}%`;
  const totalLine = `<div class="relic-total">全体 ${total.players ?? 0} 人 / `
    + `${total.count ?? 0} 次｜实际 ${total.actual ?? 0}｜期望 ${total.expected ?? 0}`
    + `｜偏差 <b>${totalRate}</b></div>`;
  relicRankBody.innerHTML = `
    ${totalLine}
    <div class="rank-list">${progressRows}</div>`;
}

async function runRelicResearch(code) {
  relicMsgEl.classList.remove('ok');
  relicMsgEl.textContent = '研究中…';
  const { status, data } = await api('/api/relic/research', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code }),
  });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    relicMsgEl.textContent = data.msg || '研究失败喵';
    return;
  }
  relicMsgEl.classList.add('ok');
  relicMsgEl.style.whiteSpace = 'pre-line';
  relicMsgEl.textContent = (data.lines || []).join('\n');
  relicData = data.state;
  renderRelic();
  if (relicPick) loadRelicRank(relicPick.code, relicPick.tier);
}

relicCountriesEl.addEventListener('click', (event) => {
  const pick = event.target.closest('[data-relic-code]');
  if (pick) {
    loadRelicRank(pick.dataset.relicCode, Number(pick.dataset.relicTier));
    return;
  }
  const run = event.target.closest('[data-relic-run]');
  if (run) runRelicResearch(run.dataset.relicRun);
});

// ---------- 喵喵详情弹层 ----------

const catModal = document.getElementById('cat-modal');
const catModalBody = document.getElementById('cat-modal-body');

function closeCatModal() {
  catModal.classList.add('hidden');
  catModalBody.innerHTML = '';
}

document.getElementById('cat-modal-close').addEventListener('click', closeCatModal);
document.getElementById('cat-modal-mask').addEventListener('click', closeCatModal);

async function openCatDetail(id) {
  const { status, data } = await api('/api/cat/detail?id=' + encodeURIComponent(id));
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  const c = data.cat;
  const poolName = poolNameOf(c.pool);
  const photo = attrImg('detail-icon', portraitUrl(c.portrait), c.name, portraitFallback(c.portrait));
  catModalBody.innerHTML = `
    <div class="detail-top">
      ${photo}
      <div class="detail-head">
        <div class="detail-name r-${c.rarity}">${esc(c.name)}
          <span class="detail-star">${c.owned ? '★' + c.star : '未解锁'}</span></div>
        <div class="detail-line">${esc(c.id)} · ${esc(c.country_name)}${poolName ? ' · ' + esc(poolName) : ''}</div>
      </div>
      ${attrImg('detail-flag', originUrl(c.country_name), c.country_name, originFallback(c.country_name))}
    </div>
    <div class="detail-rows">
      <div><span>职业</span>${esc(c.job || '—')}</div>
      <div><span>稀有度</span>${esc(rarityName(c.rarity))}</div>
      <div><span>适性</span>${esc(c.trait)}</div>
      <div><span>成长路线</span>${esc((c.job_path || []).join(' → ') || '—')}</div>
    </div>
    <p class="detail-intro">${esc(c.intro || '')}</p>
    ${c.owned ? `<div class="detail-card-wrap"><div class="detail-card-label">队员卡片（绘图）</div>
      <img id="detail-card-img" class="art-img" alt="${esc(c.name)}" loading="lazy"></div>` : ''}`;
  catModal.classList.remove('hidden');

  const img = document.getElementById('detail-card-img');
  if (img) img.src = `/api/cat/card?id=${encodeURIComponent(c.id)}`;
}

function poolNameOf(key) {
  if (!catIndexCache || !key) return '';
  const p = catIndexCache.pools.find((x) => x.key === key);
  return p ? p.name : '';
}

function rarityName(r) {
  return { normal: '普通', rare: '稀有', epic: '史诗', legend: '传说', hidden: '隐秘' }[r] || r;
}

// ---------- 每周挑战 · 快艇骰子 ----------

const weeklyRanks = document.getElementById('weekly-ranks');
const weeklySub = document.getElementById('weekly-sub');

async function loadWeekly() {
  const { status, data } = await api('/api/yahtzee/weekly');
  if (status === 401) { yzPanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  weeklySub.textContent = `本周（${data.week}）排行依据：${data.basis}；满 ${data.max_games} 局才算数领奖，同分并列领同一档（取高不取低）`;
  if (!data.ranks.length && !(data.rest || []).length) {
    weeklyRanks.innerHTML = '<p class="room-empty">本周还没有人完成对局喵，去开一局吧</p>';
    return;
  }
  const rows = data.ranks.map((r) => `
    <div class="rank-row">
      <span class="rank-no">${r.rank}</span>
      ${avatarHtml(r)}
      <span class="rank-name">${esc(r.name)}</span>
      <span class="rank-val">平均 ${r.score} 分（${r.played}/${data.max_games} 局）</span>
      <span class="rank-reward">奖励 ${r.reward} 鱼干</span>
    </div>`).join('');
  const restRows = (data.rest || []).map((r) => `
    <div class="rank-row">
      <span class="rank-no">—</span>
      ${avatarHtml(r)}
      <span class="rank-name">${esc(r.name)}</span>
      <span class="rank-val">平均 ${r.score} 分（${r.played}/${data.max_games} 局）</span>
      <span class="rank-reward">不满 ${data.max_games} 局，不领奖</span>
    </div>`).join('');
  const restBlock = restRows
    ? `<p class="hint">本周不满 ${data.max_games} 局（不参与领奖）</p>${restRows}`
    : '';
  weeklyRanks.innerHTML = (rows || `<p class="room-empty">本周还没有人打满 ${data.max_games} 局喵</p>`) + restBlock;
}

document.getElementById('btn-weekly-refresh').addEventListener('click', loadWeekly);

// ---------- 个人页面 ----------

const profileInfo = document.getElementById('profile-info');
const nickInput = document.getElementById('nick-input');
const nickMsg = document.getElementById('nick-msg');
const avatarFile = document.getElementById('avatar-file');
const avatarPreview = document.getElementById('profile-avatar-preview');
const avatarMsg = document.getElementById('avatar-msg');
const btnAvatarPick = document.getElementById('btn-avatar-pick');
const btnAvatarUpload = document.getElementById('btn-avatar-upload');

let profileAvatar = '';      // 已保存的头像地址
let avatarDataUrl = '';      // 选好但还没上传的图片

function renderProfileAvatar() {
  // 优先展示刚选中的预览，其次才是已保存的头像
  avatarPreview.innerHTML = avatarHtml(
    { name: nickInput.value || '喵', avatar: avatarDataUrl || profileAvatar }, 'avatar-xl');
}

async function loadProfile() {
  const { status, data } = await api('/api/me');
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) return;
  const p = data.player;
  const rows = [
    ['QQ', p.qq], ['昵称', p.nick || '（未设置）'], ['身份', p.is_admin ? '管理员' : '普通玩家'],
    ['鱼干', p.fish], ['猫眼石', p.eye_stones], ['喵喵', p.cats],
    ['抽喵次数', p.summon_count], ['累计签到', p.signin_total],
  ];
  profileInfo.innerHTML = rows.map(([label, val]) => `
    <div class="stat"><div class="stat-num">${esc(val)}</div><div class="stat-label">${label}</div></div>`).join('');
  nickInput.value = p.nick || '';
  profileAvatar = p.avatar || '';
  avatarDataUrl = '';
  avatarMsg.textContent = '';
  avatarMsg.classList.remove('ok');
  btnAvatarUpload.disabled = true;
  renderProfileAvatar();
}

btnAvatarPick.addEventListener('click', () => {
  avatarFile.value = '';
  avatarFile.click();
});

avatarFile.addEventListener('change', () => {
  const file = avatarFile.files && avatarFile.files[0];
  if (!file) return;
  avatarMsg.classList.remove('ok');
  if (!/^image\//.test(file.type)) {
    avatarMsg.textContent = '只能选择图片文件喵';
    return;
  }
  if (file.size > 4 * 1024 * 1024) {
    avatarMsg.textContent = '图片太大喵（最多 4MB）';
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    avatarDataUrl = String(reader.result || '');
    btnAvatarUpload.disabled = !avatarDataUrl;
    avatarMsg.textContent = '预览已更新，点「上传头像」保存喵';
    renderProfileAvatar();
  };
  reader.onerror = () => {
    avatarMsg.textContent = '读取图片失败喵，请重新选择';
  };
  reader.readAsDataURL(file);
});

btnAvatarUpload.addEventListener('click', async () => {
  if (!avatarDataUrl) return;
  btnAvatarUpload.disabled = true;
  avatarMsg.classList.remove('ok');
  avatarMsg.textContent = '上传中…';
  const { status, data } = await api('/api/profile/avatar', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ data: avatarDataUrl }),
  });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    avatarMsg.textContent = data.msg || '上传失败喵';
    btnAvatarUpload.disabled = false;
    return;
  }
  profileAvatar = data.avatar || '';
  avatarDataUrl = '';
  avatarMsg.textContent = data.msg || '头像已更新喵';
  avatarMsg.classList.add('ok');
  renderProfileAvatar();
  // 顶部玩家卡同步换成新头像
  document.getElementById('player-avatar-wrap').innerHTML =
    avatarHtml({ name: nickInput.value, avatar: profileAvatar }, 'avatar-lg');
});

document.getElementById('nick-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const nick = nickInput.value.trim();
  nickMsg.textContent = '';
  nickMsg.classList.remove('ok');
  const { status, data } = await api('/api/profile/rename', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ nick }),
  });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    nickMsg.textContent = data.msg || '改名失败喵';
    return;
  }
  nickMsg.textContent = data.msg || '改名成功喵';
  nickMsg.classList.add('ok');
  await refresh();   // 顶部玩家昵称与个人信息一起刷新
});

// ---------- 赠送 ----------

const giftMsg = document.getElementById('gift-msg');
const giftTarget = document.getElementById('gift-target');
const giftAmount = document.getElementById('gift-amount');
const giftKind = document.getElementById('gift-kind');

document.getElementById('gift-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  giftMsg.textContent = '';
  giftMsg.classList.remove('ok');
  const target = giftTarget.value.trim();
  const amount = giftAmount.value.trim();
  if (!target || !amount) {
    giftMsg.textContent = '对方 QQ 和数量都要填喵';
    return;
  }
  const { status, data } = await api('/api/gift', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ target, amount, kind: giftKind.value }),
  });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    giftMsg.textContent = data.msg || '赠送失败喵';
    return;
  }
  giftMsg.textContent = `${data.msg}（对方余额：${data.target_balance}）`;
  giftMsg.classList.add('ok');
  giftAmount.value = '';
  await refresh();       // 顶部余额与个人信息一起刷新
  await loadProfile();
});

// ---------- 管理员页面（仅管理员可见） ----------

document.getElementById('admin-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const qq = document.getElementById('admin-qq').value.trim();
  const nick = document.getElementById('admin-nick').value.trim();
  const msg = document.getElementById('admin-msg');
  msg.textContent = '';
  msg.classList.remove('ok');
  const { status, data } = await api('/api/admin/create_user', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ qq, nick }),
  });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    msg.textContent = data.msg || '创建失败喵';
    return;
  }
  msg.textContent = data.msg || '创建成功喵';
  msg.classList.add('ok');
  event.target.reset();
});

// ==================== 锦标赛 ====================

const tourList = document.getElementById('tour-list');
const tourMsgEl = document.getElementById('tour-msg');
const tourCreateBox = document.getElementById('tour-create');
const tourCreateMsg = document.getElementById('tour-create-msg');
const tourProjectsBox = document.getElementById('tour-projects');

let tourTimer = null;
let tourMsgTimer = null;
let tourProjectsBuilt = false;

function tourMsg(text, ok) {
  tourMsgEl.textContent = text || '';
  tourMsgEl.classList.toggle('ok', !!ok);
  clearTimeout(tourMsgTimer);
  if (text) tourMsgTimer = setTimeout(() => { tourMsgEl.textContent = ''; }, 4000);
}

function tourStatusText(s) {
  return { waiting: '报名中', playing: '进行中', done: '已结束' }[s] || s;
}

function buildTourProjects(data) {
  if (tourProjectsBuilt) return;
  tourProjectsBuilt = true;
  tourProjectsBox.innerHTML = data.projects.map((p) => (
    `<label class="chk"><input type="checkbox" value="${esc(p.key)}" checked> ${esc(p.name)}</label>`
  )).join('');
}

function renderTourRounds(t) {
  if (!t.rounds || !t.rounds.length) return '';
  const cols = t.rounds.map((rnd) => {
    const matches = rnd.matches.map((m) => {
      const aWin = m.winner_idx === 0 ? 'is-win' : '';
      const bWin = m.winner_idx === 1 ? 'is-win' : '';
      const sub = m.winner
        ? `胜者 ${esc(m.winner)}`
        : (m.active ? '进行中' : '待定');
      return `
        <div class="tour-match${m.active ? ' is-active' : ''}">
          <div class="tour-match-names">
            <span class="${aWin}">${esc(m.names[0])}</span>
            <span class="tour-vs">vs</span>
            <span class="${bWin}">${esc(m.names[1])}</span>
          </div>
          <div class="tour-match-sub">${esc(m.project)}${m.games > 1 ? ` · 已打 ${m.games} 局` : ''} · ${sub}</div>
          ${m.error ? `<div class="tour-match-error">${esc(m.error)}</div>` : ''}
        </div>`;
    }).join('');
    return `
      <div class="tour-round">
        <div class="tour-round-name">${esc(rnd.name)}</div>
        ${matches}
      </div>`;
  }).join('');
  return `<div class="tour-rounds">${cols}</div>`;
}

function renderTourCard(t, data) {
  const rewards = [];
  if (t.champion_fish) rewards.push(`冠军 ${t.champion_fish} 鱼干`);
  if (t.champion_stone) rewards.push(`冠军 ${t.champion_stone} 猫眼石`);
  const rewardText = rewards.length ? rewards.join(' + ') + '（其余名次对半递减）' : '无奖励';
  const poolText = t.pool.map((p) => p.name).join('、');
  const names = t.players.map((p) => esc(p.name)).join('、') || '还没有人报名';

  let acts = '';
  if (t.status === 'waiting') {
    if (t.joined) {
      acts += `<button class="btn btn-ghost btn-sm" data-tour-act="leave" data-code="${t.code}">退出报名</button>`;
    } else if (t.can_join) {
      acts += `<button class="btn btn-primary btn-sm" data-tour-act="join" data-code="${t.code}">报名</button>`;
    } else if (!t.full) {
      acts += '<span class="hint">你已在另一场锦标赛中</span>';
    }
    if (t.full) {
      acts += `<button class="btn btn-primary btn-sm" data-tour-act="start" data-code="${t.code}">开始比赛</button>`;
    }
    if (t.is_owner || data.is_admin) {
      acts += `<button class="btn btn-ghost btn-sm" data-tour-act="cancel" data-code="${t.code}">取消</button>`;
    }
  } else if (t.status === 'playing' && data.is_admin) {
    acts += `<button class="btn btn-ghost btn-sm" data-tour-act="force_end" data-code="${t.code}">强制结束</button>`;
  }

  let mine = '';
  if (t.my_match) {
    const m = t.my_match;
    const label = `${esc(m.project)} · ${esc(m.names[0])} vs ${esc(m.names[1])}`;
    mine = m.room
      ? `<div class="tour-mine">你的对局：${label}
          <button class="btn btn-primary btn-sm" data-tour-act="enter" data-key="${esc(m.key)}" data-room="${esc(m.room)}">进入对局</button>
        </div>`
      : `<div class="tour-mine">你的对局：${label} —— 正在开局${m.error ? `（${esc(m.error)}）` : '…'}</div>`;
  }

  const doneBlock = t.status === 'done'
    ? `<div class="tour-champion">🏆 冠军：${esc(t.champion || '—')}</div>
       ${t.reward_lines.length ? `<pre class="tour-reward-lines">${t.reward_lines.map(esc).join('\n')}</pre>` : ''}`
    : '';

  return `
    <div class="card tour-card">
      <div class="panel-head">
        <div>
          <div class="panel-title">${t.size} 人锦标赛 · ${tourStatusText(t.status)}
            <span class="tour-code">${esc(t.code)}</span></div>
          <div class="panel-sub">项目：${esc(poolText)}｜${esc(rewardText)}</div>
        </div>
        <div class="tour-actions">${acts}</div>
      </div>
      <div class="tour-players">报名 ${t.players.length}/${t.size}：${names}</div>
      ${mine}
      ${doneBlock}
      ${renderTourRounds(t)}
    </div>`;
}

function renderTournament(data) {
  tourCreateBox.classList.toggle('hidden', !data.is_admin);
  document.getElementById('tour-reward-hint').textContent = data.reward_admin
    ? '可以设置冠军鱼干 / 猫眼石奖励，其余名次按对半递减'
    : '当前账号不能设置奖励（带奖励的锦标赛仅指定管理员可以开放）';
  const fishInput = document.getElementById('tour-fish');
  const stoneInput = document.getElementById('tour-stone');
  fishInput.disabled = !data.reward_admin;
  stoneInput.disabled = !data.reward_admin;
  if (!data.reward_admin) { fishInput.value = '0'; stoneInput.value = '0'; }
  buildTourProjects(data);

  if (!data.list.length) {
    tourList.innerHTML = '<div class="card"><p class="room-empty">还没有锦标赛喵，等管理员开一场吧</p></div>';
    return;
  }
  tourList.innerHTML = data.list.map((t) => renderTourCard(t, data)).join('');
}

function updateTournamentNotice(data) {
  const btn = mainNav.querySelector('.nav-tab[data-tab="tournament"]');
  if (!btn) return;
  const mine = (data.list || []).find((t) => t.my_match && t.my_match.room);
  btn.classList.toggle('has-notice', !!mine);
}

async function loadTournament() {
  const { status, data } = await api('/api/tournament/state');
  if (status === 401) {
    stopTournamentPolling();
    homePanel.classList.add('hidden');
    showLogin();
    return;
  }
  if (status !== 200 || !data.ok) return;
  renderTournament(data);
  updateTournamentNotice(data);
}

function startTournamentPolling() {
  loadTournament();
  clearInterval(tourTimer);
  tourTimer = setInterval(loadTournament, 2000);
}

function stopTournamentPolling() {
  if (tourTimer) {
    clearInterval(tourTimer);
    tourTimer = null;
  }
}

async function tournamentAct(act, code) {
  if (!code) return;
  const { status, data } = await api('/api/tournament/' + act, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: code }),
  });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) { tourMsg(data.msg || '操作失败喵'); return; }
  await loadTournament();
}

async function createTournament() {
  tourCreateMsg.textContent = '';
  tourCreateMsg.classList.remove('ok');
  const projects = Array.from(tourProjectsBox.querySelectorAll('input:checked'))
    .map((i) => i.value);
  if (!projects.length) {
    tourCreateMsg.textContent = '至少选一个比赛项目喵';
    return;
  }
  const body = {
    size: document.getElementById('tour-size').value,
    projects: projects,
    champion_fish: document.getElementById('tour-fish').value || 0,
    champion_stone: document.getElementById('tour-stone').value || 0,
  };
  const { status, data } = await api('/api/tournament/create', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    tourCreateMsg.textContent = data.msg || '创建失败喵';
    return;
  }
  tourCreateMsg.textContent = '创建成功喵，把编号发给对手报名吧';
  tourCreateMsg.classList.add('ok');
  await loadTournament();
}

async function enterTournamentMatch(key, room) {
  if (!room) return;
  currentTab = 'tournament';
  stopTournamentPolling();
  loginPanel.classList.add('hidden');
  pwdPanel.classList.add('hidden');
  homePanel.classList.add('hidden');
  if (key === 'yahtzee') {
    yzPanel.classList.remove('hidden');
    await enterYzRoom(room);
  } else if (key === 'farkle') {
    fkPanel.classList.remove('hidden');
    await enterRoom(room);
  } else if (key === 'mahjong17') {
    mjPanel.classList.remove('hidden');
    await enterMjRoom(room);
  } else if (key === 'mahjong_gold') {
    goldPanel.classList.remove('hidden');
    await enterGoldRoom(room);
  } else {
    tourMsg('未知的比赛项目喵');
  }
}

document.getElementById('btn-tour-refresh').addEventListener('click', () => loadTournament());
document.getElementById('btn-tour-create').addEventListener('click', createTournament);

tourList.addEventListener('click', async (event) => {
  const btn = event.target.closest('button[data-tour-act]');
  if (!btn) return;
  const act = btn.dataset.tourAct;
  if (act === 'enter') {
    enterTournamentMatch(btn.dataset.key, btn.dataset.room);
    return;
  }
  await tournamentAct(act, btn.dataset.code);
});

// 不在锦标赛页时也低频检查一下自己有没有待进的对局，给导航加红点
setInterval(async () => {
  if (isGuest || tourTimer || homePanel.classList.contains('hidden')) return;
  const { status, data } = await api('/api/tournament/state');
  if (status === 200 && data.ok) updateTournamentNotice(data);
}, 6000);

// ==================== 喵股市 ====================

const stockStatusEl = document.getElementById('stock-status');
const stockWalletEl = document.getElementById('stock-wallet');
const stockEraNameEl = document.getElementById('stock-era-name');
const stockEraSubEl = document.getElementById('stock-era-sub');
const stockEraCycleEl = document.getElementById('stock-era-cycle');
const stockEraPathsEl = document.getElementById('stock-era-paths');
const stockEraCountriesEl = document.getElementById('stock-era-countries');
const stockEraMapWrapEl = document.getElementById('stock-era-map-wrap');
const stockEraMapEl = document.getElementById('stock-era-map');

// 世界地图会随亡国、商战重绘：停留在股票页时每分钟检查一次新图
setInterval(async () => {
  if (currentTab !== 'stock' || !stockEraMapEl) return;
  try {
    const r = await fetch('/api/stock/map');
    const d = await r.json();
    if (d.ok && d.map && !stockEraMapEl.src.includes(d.map)) {
      stockEraMapEl.src = d.map;
    }
  } catch (e) { /* 网络抖动时下次再试 */ }
}, 60000);
const stockRulesEl = document.getElementById('stock-rules');
const stockExchangeEl = document.getElementById('stock-exchange-hint');
const stockMsgEl = document.getElementById('stock-msg');
const stockStoneEl = document.getElementById('stock-stone-amount');
const stockWorldEl = document.getElementById('stock-world');
const stockMarketBodyEl = document.getElementById('stock-market-body');
const stockMarketSubEl = document.getElementById('stock-market-sub');
const stockBondBodyEl = document.getElementById('stock-bond-body');
const stockBondSubEl = document.getElementById('stock-bond-sub');
const stockHoldingsEl = document.getElementById('stock-holdings');
const stockHoldSubEl = document.getElementById('stock-hold-sub');
const stockHoldLimitEl = document.getElementById('stock-hold-limit');
const stockHistoryEl = document.getElementById('stock-history');
const stockRankSubEl = document.getElementById('stock-rank-sub');
const stockRankBestEl = document.getElementById('stock-rank-best');
const stockRankWorstEl = document.getElementById('stock-rank-worst');
const stockNewsEl = document.getElementById('stock-news');
const stockAdminCardEl = document.getElementById('stock-admin-card');
const stockAdminSubEl = document.getElementById('stock-admin-sub');
const stockNewsRangeUpEl = document.getElementById('stock-news-range-up');
const stockNewsRangeDownEl = document.getElementById('stock-news-range-down');
const stockNewsRangeSaveEl = document.getElementById('stock-news-range-save');
const stockNewsRangeResetEl = document.getElementById('stock-news-range-reset');
let stockLastData = null;
const stockModalEl = document.getElementById('stock-modal');
const stockModalBodyEl = document.getElementById('stock-modal-body');
const stockModalTitleEl = document.getElementById('stock-modal-title');

function stockMoney(n) {
  return Number(n || 0).toLocaleString('zh-CN');
}

function stockPnlCell(n) {
  const v = Number(n || 0);
  return `<td class="${v >= 0 ? 'stock-up' : 'stock-down'}">${v >= 0 ? '+' : ''}${stockMoney(v)}</td>`;
}

function stockPctCell(pct) {
  const v = Number(pct || 0);
  return `<td class="${v >= 0 ? 'stock-up' : 'stock-down'}">${v >= 0 ? '▲' : '▼'}${Math.abs(v).toFixed(1)}%</td>`;
}

const stockWarsEl = document.getElementById('stock-wars');
const stockWarSubEl = document.getElementById('stock-war-sub');
const stockWarCodeEl = document.getElementById('stock-war-code');
const stockWarMyCodeEl = document.getElementById('stock-war-my-code');

function stockWarLeft(seconds) {
  const left = Math.max(0, Math.round(Number(seconds || 0)));
  return `${Math.floor(left / 3600)} 小时 ${Math.floor(left % 3600 / 60)} 分`;
}

function stockWarPanel(w) {
  const regions = (w.countries || []).map((r) => {
    const acts = w.my_side ? `
      <div class="stock-war-acts">
        <button class="btn btn-ghost btn-sm stock-war-act" type="button"
                data-code="${esc(w.my_side === 'a' ? w.a.code : w.b.code)}"
                data-country="${esc(r.code)}" data-kind="squeeze">挤压</button>
        <button class="btn btn-primary btn-sm stock-war-act" type="button"
                data-code="${esc(w.my_side === 'a' ? w.a.code : w.b.code)}"
                data-country="${esc(r.code)}" data-kind="boost">宣传</button>
      </div>` : '';
    return `
      <div class="stock-war-region">
        <div class="stock-war-region-head">
          <span>${esc(r.name)}</span>
          <span class="stock-war-nums">${Number(r.a).toFixed(1)} : ${Number(r.b).toFixed(1)}</span>
        </div>
        <div class="stock-war-bar">
          <div class="stock-war-bar-a" style="width:${Math.max(0, Math.min(100, Number(r.a_pct || 0)))}%"></div>
          <div class="stock-war-bar-b" style="width:${Math.max(0, Math.min(100, Number(r.b_pct || 0)))}%"></div>
        </div>
        <div class="stock-war-pcts">
          <span class="stock-war-up">${esc(w.a.name)} ${Number(r.a_pct || 0).toFixed(0)}%</span>
          <span class="stock-war-down">${esc(w.b.name)} ${Number(r.b_pct || 0).toFixed(0)}%</span>
        </div>
        ${acts}
      </div>`;
  }).join('');
  const mine = w.my_side
    ? `<div class="stock-war-mine">你是 ${esc(w.my_side === 'a' ? w.a.name : w.b.name)} 一方，可以在各地区开展活动（每次 100 猫薄荷）</div>`
    : '';
  return `
    <div class="stock-war">
      <div class="stock-war-head">
        <span class="stock-war-title">${esc(w.a.name)} vs ${esc(w.b.name)}</span>
        <span class="stock-war-left">剩余 ${stockWarLeft(w.left_seconds)}</span>
      </div>
      <div class="stock-war-meta">
        总支持度 ${Number(w.total.a).toFixed(1)} : ${Number(w.total.b).toFixed(1)}
        ｜活动投入 ${stockMoney(w.cost_a)} : ${stockMoney(w.cost_b)}
        ｜到期时任意一方在所有地区过 65% 即吞并对手
      </div>
      ${mine}
      <div class="stock-war-regions">${regions}</div>
    </div>`;
}

function renderStockWars(data) {
  if (!stockWarsEl) return;
  const wars = data.wars || [];
  if (stockWarSubEl) {
    stockWarSubEl.textContent = wars.length
      ? `正在进行 ${wars.length} 场商战｜股东可花 100 猫薄荷在当地开展活动`
      : '持股一千股以上且为最大股东，可对同业公司开战';
  }
  stockWarsEl.innerHTML = wars.length
    ? wars.map(stockWarPanel).join('')
    : '<p class="room-empty">当前没有正在进行的商战喵</p>';
}

function renderStockAdmin(admin) {
  // 只有掌管者的响应里才带 admin 字段，玩家看不到这张卡片
  if (!admin) {
    stockAdminCardEl.classList.add('hidden');
    return;
  }
  stockAdminCardEl.classList.remove('hidden');
  const up = Math.round(Number(admin.up || 0) * 100);
  const down = Math.round(Number(admin.down || 0) * 100);
  stockAdminSubEl.textContent = `新闻单条影响上限 上涨 +${up}% ｜ 下跌 -${down}%`;
  if (document.activeElement !== stockNewsRangeUpEl) stockNewsRangeUpEl.value = up;
  if (document.activeElement !== stockNewsRangeDownEl) stockNewsRangeDownEl.value = down;
}

async function stockSetNewsRange(up, down) {
  const { status, data } = await api('/api/stock/news_range', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ up, down }),
  });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  stockMsgEl.textContent = data.msg || '设置失败喵';
  stockMsgEl.classList.toggle('ok', !!data.ok);
  if (data.ok) renderStockAdmin({ up: data.up, down: data.down });
}

function renderStock(data) {
  stockLastData = data;
  renderStockAdmin(data.admin);
  const r = data.rules || {};
  const p = data.portfolio || {};
  const companies = data.companies || [];
  const bonds = data.bonds || [];
  const holdings = p.holdings || [];

  stockStatusEl.textContent =
    `${data.status_line}｜在市 ${companies.length} 家｜上涨 ${data.up} · 下跌 ${data.down}`;
  stockRulesEl.textContent =
    `开市 ${data.open_hour}:00~${data.close_hour}:00｜1 猫眼石 = ${r.stone_to_catnip} 猫薄荷｜`
    + `${r.catnip_to_stone} 猫薄荷 = 1 猫眼石｜`
    + (Number(r.buy_fee || 0) > 0
      ? `手续费 ${Math.round(r.buy_fee * 100)}%｜` : '买卖不收手续费｜')
    + `持股满 ${Number(r.dividend_days || 1) + 1} 天每日分红（前一日涨幅 `
    + `${Math.round(Number(r.dividend_rate || 0.2) * 100)}%）｜`
    + `买入杠杆 ${r.buy_leverage_min || 2}~${r.buy_leverage_max || 5}x（杠杆无分红）｜`
    + `做空保证金 ${Math.round(Number(r.short_margin || 0.2) * 100)}%｜`
    + `退市清算 ${Math.round(Number(r.delist_rate || 0.85) * 100)}%｜`
    + `灭国/时代更替 ${Math.round(Number(r.era_legacy_rate || 0.75) * 100)}%｜`
    + `当天买入的股份要到第二天才能卖｜开盘 8 点不出新闻，20 点发收盘盘点｜休市可挂单到次日开盘`;
  stockExchangeEl.textContent =
    `充值 1 猫眼石 → ${r.stone_to_catnip} 猫薄荷，提现 ${r.catnip_to_stone} 猫薄荷 → 1 猫眼石；`
    + `当前猫薄荷约可提现 ${stockMoney(p.catnip_to_stone_est)} 猫眼石`;

  const profit = Number(p.profit || 0);
  const dayPnl = Number(p.day_pnl || 0);
  stockWalletEl.innerHTML = [
    ['猫薄荷', stockMoney(p.catnip)],
    ['猫眼石', stockMoney(p.stone)],
    ['总资产', stockMoney(Math.round(p.total_assets || 0))],
    ['持仓市值', stockMoney(Math.round(p.total_value || 0))],
    [`总收益（${Number(p.profit_pct || 0) >= 0 ? '+' : ''}${Number(p.profit_pct || 0).toFixed(1)}%）`,
     `${profit >= 0 ? '+' : ''}${stockMoney(profit)}`, profit],
    ['今日盈亏', `${dayPnl >= 0 ? '+' : ''}${stockMoney(dayPnl)}`, dayPnl],
    ['累计分红', stockMoney(p.dividend_income || 0)],
  ].map(([label, val, tone]) => `
    <div class="stat"><div class="stat-num${typeof tone === 'number' ? (tone >= 0 ? ' stock-up' : ' stock-down') : ''}">${esc(val)}</div><div class="stat-label">${esc(label)}</div></div>`).join('');

  const era = data.era || {};
  if (stockEraNameEl) {
    stockEraNameEl.textContent = era.name
      ? `第 ${Number(era.index || 0) + 1}/${Number(era.total || 12)} 时代 · ${era.name}`
      : '时代';
    stockEraSubEl.textContent = era.theme || '';
    stockEraCycleEl.textContent = era.ends
      ? `纪元 ${Number(era.cycle || 0) + 1}｜本时代约至 ${era.ends}` : '';
    const paths = era.paths || [];
    stockEraPathsEl.innerHTML = paths.map((p) => `
      <div class="era-path">
        <div class="era-path-head"><span>${esc(p.name)}</span><span class="era-path-kind">${esc(p.kind || '')} · ${Number(p.chance || 0)}%</span></div>
        <div class="era-path-bar"><span style="width:${Math.max(2, Math.min(100, Number(p.progress || 0)))}%"></span></div>
        <div class="era-path-desc">${esc(p.desc || '')}</div>
      </div>`).join('');
    const countries = data.countries || [];
    const alive = countries.filter((c) => c.alive);
    const fallen = countries.filter((c) => !c.alive);
    stockEraCountriesEl.innerHTML = `
      <span class="era-country-label">列国君主</span>
      ${alive.map((c) => `<button class="era-country era-country-btn" type="button" data-country="${esc(c.code)}">${esc(c.name)} · ${esc(c.monarch)}（${esc(c.style)}）</button>`).join('')}
      ${fallen.length ? `<span class="era-country era-country-fallen">已亡：${fallen.map((c) => esc(c.name)).join('、')}</span>` : ''}`;
    if (stockEraMapWrapEl && stockEraMapEl) {
      if (era.map) {
        // 图片地址自带 mtime 版本号，亡国/商战重绘后会自动换成新图
        stockEraMapEl.src = era.map;
        stockEraMapWrapEl.classList.remove('hidden');
      } else {
        stockEraMapWrapEl.classList.add('hidden');
      }
    }
  }

  stockMarketBodyEl.innerHTML = companies.map((c) => `
    <tr>
      <td><button class="stock-detail-btn" type="button" data-code="${esc(c.code)}" title="查看最近走势">${esc(c.code)}</button></td>
      <td>${esc(c.name)}${c.war ? '<span class="stock-war-tag">商战中</span>' : ''}${c.policy ? `<div class="stock-policy">方针：${esc(c.policy)}</div>` : ''}</td>
      <td>${esc(c.country_name)}</td>
      <td>${esc((c.sectors && c.sectors.length ? c.sectors : [c.sector]).join('、'))}</td>
      <td>${Number(c.price).toFixed(1)}</td>
      ${stockPctCell(c.pct)}
      <td class="stock-holders">${(c.holders || []).length
        ? c.holders.map((h, i) => `<div>${h.rank || i + 1}. ${esc(h.nick)} <span class="stock-holder-shares">${stockMoney(h.shares)} 股</span></div>`).join('')
        : '<span class="stock-empty-cell">暂无股东</span>'}</td>
      <td>
        <div class="stock-trade">
          <input class="stock-trade-shares" type="number" min="1" step="1" placeholder="股数" data-code="${esc(c.code)}">
          <button class="btn btn-primary btn-sm stock-buy" type="button" data-code="${esc(c.code)}">买</button>
          <button class="btn btn-ghost btn-sm stock-sell" type="button" data-code="${esc(c.code)}">卖</button>
          <button class="btn btn-ghost btn-sm stock-short-open" type="button" data-code="${esc(c.code)}">做空</button>
        </div>
        <div class="stock-trade-max">
          <button class="stock-max-buy" type="button" data-code="${esc(c.code)}">最大买入</button>
          <button class="stock-max-sell" type="button" data-code="${esc(c.code)}">最大卖出</button>
        </div>
      </td>
    </tr>`).join('');
  if (!companies.length) {
    stockMarketBodyEl.innerHTML = '<tr><td colspan="8" class="room-empty">暂无行情喵</td></tr>';
  }
  stockMarketSubEl.textContent = `${data.status_line}｜行情每个整点更新`;

  stockBondBodyEl.innerHTML = bonds.map((b) => `
    <tr>
      <td>${esc(b.country_name)}${b.policy ? `<div class="stock-policy">国策诉求：${esc(b.policy)}</div>` : ''}</td>
      <td><button class="stock-detail-btn stock-bond-detail-btn" type="button" data-country="${esc(b.country)}" title="查看国债走势与国策">${esc(b.code)}</button></td>
      <td>${Number(b.price).toFixed(2)}</td>
      ${stockPctCell(b.pct)}
      <td>${stockMoney(b.my_shares || 0)}</td>
      <td class="stock-holders">${(b.holders || []).length
        ? b.holders.map((h, i) => `<div>${h.rank || i + 1}. ${esc(h.nick)} <span class="stock-holder-shares">${stockMoney(h.shares)} 张</span></div>`).join('')
        : '<span class="stock-empty-cell">暂无持有人</span>'}</td>
      <td>
        <div class="stock-trade">
          <input class="stock-bond-shares" type="number" min="100" step="1" placeholder="张数" data-code="${esc(b.code)}">
          <button class="btn btn-primary btn-sm stock-bond-buy" type="button" data-code="${esc(b.code)}">买</button>
          <button class="btn btn-ghost btn-sm stock-bond-sell" type="button" data-code="${esc(b.code)}">卖</button>
        </div>
        <div class="stock-trade-max">
          <button class="stock-bond-max-buy" type="button" data-code="${esc(b.code)}">最大买入</button>
          <button class="stock-bond-max-sell" type="button" data-code="${esc(b.code)}">最大卖出</button>
        </div>
      </td>
    </tr>`).join('');
  if (!bonds.length) {
    stockBondBodyEl.innerHTML = '<tr><td colspan="7" class="room-empty">暂无国债喵</td></tr>';
  }
  stockBondSubEl.textContent =
    `共 ${bonds.length} 国国债｜波动很小｜持有 ≥${stockMoney(r.bond_influence_shares || 10000)} 张可提交国策`;

  const world = data.world || {};
  const relLines = (world.relations || []).map(
    (r) => `${esc(r.a_name)} ↔ ${esc(r.b_name)}：${esc(r.state)}`).join('；');
  stockWorldEl.innerHTML = world.arc
    ? `主线：${esc(world.arc)}${relLines ? `<br>国家关系：${relLines}` : ''}`
    : '世界局势暂时平静，等待下一次风吹草动。';
  renderStockWars(data);

  stockHoldSubEl.textContent =
    `总资产 ${stockMoney(Math.round(p.total_assets || 0))}｜累计收益 `
    + `${Number(p.profit || 0) >= 0 ? '+' : ''}${stockMoney(Math.round(p.profit || 0))}｜今日 `
    + `${Number(p.day_pnl || 0) >= 0 ? '+' : ''}${stockMoney(Math.round(p.day_pnl || 0))}`;

  const majorMax = p.major_companies_max || 2;
  const smallMax = p.small_holding_max || 100;
  const majorCount = p.major_count || 0;
  stockHoldLimitEl.textContent =
    `重点持股 ${majorCount}/${majorMax} 家（单只超过 ${smallMax} 股算重点）`
    + (majorCount >= majorMax
      ? `；名额已满，其他公司单只最多只能持有 ${smallMax} 股喵。`
      : `；其余公司单只最多 ${smallMax} 股。`);

  if (!holdings.length) {
    stockHoldingsEl.innerHTML = '<p class="room-empty">当前空仓喵，先去大盘挑一只吧</p>';
  } else {
    const rows = holdings.map((h) => {
      const lots = (h.lots || []).map((l) => {
        const pnl = Number(l.pnl || 0);
        return `<div class="stock-lot">
          <span class="stock-lot-time">${esc(l.time || '—')}</span>
          <span>${l.shares} 股</span>
          ${Number(l.leverage || 1) > 1
            ? `<span class="stock-major-tag">${Number(l.leverage)}x</span>` : ''}
          <span>成本 ${Number(l.cost).toFixed(1)}</span>
          <span class="${pnl >= 0 ? 'stock-up' : 'stock-down'}">${pnl >= 0 ? '+' : ''}${stockMoney(pnl)}</span>
          <span class="stock-lot-state">${l.sellable ? '可卖' : '锁定'}</span>
        </div>`;
      }).join('');
      return `
      <tr>
        <td><button class="stock-detail-btn" type="button" data-code="${esc(h.code)}" title="查看K线与买卖记录">${esc(h.code)}</button></td>
        <td>${esc(h.name)}${h.major ? ' <span class="stock-major-tag">重点</span>' : ''}${h.has_debt ? ` <span class="stock-major-tag">${Number(h.leverage || 1)}x</span>` : ''}</td>
        <td>${h.shares}</td>
        <td>${h.sellable}</td>
        <td>${h.locked}</td>
        <td>${Number(h.avg_cost).toFixed(1)}</td>
        <td>${h.price ? Number(h.price).toFixed(1) : '—'}</td>
        <td>${stockMoney(Math.round(h.value))}</td>
        ${stockPnlCell(h.pnl)}
        <td class="stock-hold-actions">
          ${Number(h.sellable) > 0
            ? `<button class="btn btn-ghost btn-sm stock-hold-sell" type="button" data-code="${esc(h.code)}">卖出</button>`
            : '<span class="stock-empty-cell">锁定中</span>'}
          <button class="btn btn-ghost btn-sm stock-hold-short" type="button" data-code="${esc(h.code)}">做空</button>
        </td>
      </tr>
      ${lots ? `<tr class="stock-lot-row"><td colspan="10"><div class="stock-lots">${lots}</div></td></tr>` : ''}`;
    }).join('');
    stockHoldingsEl.innerHTML = `
      <div class="stock-table-wrap">
        <table class="stock-table">
          <thead>
            <tr>
              <th>代码</th><th>名称</th><th>持有</th><th>可卖</th><th>锁定</th>
              <th>成本</th><th>现价</th><th>市值</th><th>浮动</th><th>操作</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;
  }

  const shorts = p.shorts || [];
  if (shorts.length) {
    const shortRows = shorts.map((s) => `
      <tr>
        <td><button class="stock-detail-btn" type="button" data-code="${esc(s.code)}" title="查看K线与买卖记录">${esc(s.code)}</button>
          <div class="hint">${esc(s.opened || '—')}</div></td>
        <td>${esc(s.name)}</td>
        <td>${s.shares}</td>
        <td>${Number(s.entry).toFixed(1)}</td>
        <td>${Number(s.price).toFixed(1)}</td>
        <td>${stockPnlCell(s.pnl)}</td>
        <td>${s.coverable
          ? `<div class="stock-cover-row">
              <input class="stock-cover-shares" type="number" min="1" step="1" max="${s.shares}" placeholder="${s.shares}">
              <button class="btn btn-ghost btn-sm stock-cover-btn" type="button" data-code="${esc(s.code)}" data-id="${s.id}">平空</button>
            </div>`
          : '次日可平'}</td>
      </tr>`).join('');
    stockHoldingsEl.innerHTML += `
      <div class="section-title" style="margin-top:12px;">空头仓位（不设期限，开仓次日可平空）</div>
      <div class="stock-table-wrap">
        <table class="stock-table">
          <thead>
            <tr><th>代码</th><th>名称</th><th>做空股数</th><th>入场价</th><th>现价</th><th>浮动</th><th>操作</th></tr>
          </thead>
          <tbody>${shortRows}</tbody>
        </table>
      </div>`;
  }

  const pending = p.pending || [];
  if (pending.length) {
    stockHoldingsEl.innerHTML += `
      <div class="section-title" style="margin-top:12px;">待开盘挂单（次日开盘按开盘价成交）</div>
      <div class="stock-table-wrap">
        <table class="stock-table">
          <thead>
            <tr><th>方向</th><th>代码</th><th>名称</th><th>股数</th><th>挂单时间</th></tr>
          </thead>
          <tbody>${pending.map((o) => `
            <tr>
              <td>${o.kind === 'buy' ? '买入' : o.kind === 'cover' ? '平空' : '卖出'}</td>
              <td>${esc(o.code)}</td>
              <td>${esc(o.name)}</td>
              <td>${o.shares ? o.shares : '全部'}</td>
              <td>${esc(o.time || '—')}</td>
            </tr>`).join('')}</tbody>
        </table>
      </div>`;
  }

  const history = p.history || [];
  if (!history.length) {
    stockHistoryEl.innerHTML = '<p class="room-empty">最近 30 天还没有交易记录喵</p>';
  } else {
    const kindLabel = { buy: '买入', sell: '卖出', short: '做空', cover: '平空', dividend: '分红' };
    stockHistoryEl.innerHTML = `
      <div class="stock-table-wrap">
        <table class="stock-table">
          <thead>
            <tr><th>时间</th><th>方向</th><th>代码</th><th>名称</th><th>股数</th><th>成交价</th><th>盈亏</th></tr>
          </thead>
          <tbody>${history.map((h) => `
            <tr>
              <td>${esc(h.time || '—')}</td>
              <td>${kindLabel[h.kind] || esc(h.kind)}</td>
              <td>${esc(h.code)}</td>
              <td>${esc(h.name)}</td>
              <td>${h.shares}</td>
              <td>${Number(h.price || 0).toFixed(1)}</td>
              ${h.pnl == null ? '<td>—</td>' : stockPnlCell(h.pnl)}
            </tr>`).join('')}</tbody>
        </table>
      </div>`;
  }

  const ranking = data.ranking || [];
  stockRankSubEl.textContent = `共 ${ranking.length} 位股东｜按累计盈亏排序`;
  const rankRow = (r, i) => `
    <div class="rank-row">
      <span class="rank-no">${i}</span>
      ${avatarHtml({ name: r.nick, avatar: r.avatar })}
      <span class="rank-name">${esc(r.nick)}</span>
      <span class="rank-val ${r.profit >= 0 ? 'stock-up' : 'stock-down'}">
        ${r.profit >= 0 ? '+' : ''}${stockMoney(r.profit)}（${r.pct >= 0 ? '+' : ''}${Number(r.pct).toFixed(1)}%）
      </span>
      <span class="rank-reward">资产 ${stockMoney(r.assets)}</span>
    </div>`;
  const bestRank = ranking.slice(0, 5);
  const worstRank = ranking.filter((r) => r.profit < 0).slice(-5).reverse();
  stockRankBestEl.innerHTML = bestRank.length
    ? bestRank.map((r, i) => rankRow(r, i + 1)).join('')
    : '<p class="room-empty">还没有人入场喵</p>';
  stockRankWorstEl.innerHTML = worstRank.length
    ? worstRank.map((r, i) => rankRow(r, i + 1)).join('')
    : '<p class="room-empty">暂时全员盈利，没人亏钱喵</p>';

  stockNewsEl.innerHTML = (data.news || []).length
    ? data.news.map((n) => `
      <div class="stock-news-item">
        <div class="stock-news-title">${esc(n.time)} ${esc(n.title)}</div>
        ${n.detail ? `<div class="stock-news-detail">${esc(n.detail)}</div>` : ''}
      </div>`).join('')
    : '<p class="room-empty">还没有新闻喵～ 开市后每个整点更新世界快报</p>';
}

async function loadStock() {
  const { status, data } = await api('/api/stock/overview');
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    stockMsgEl.textContent = data.msg || '加载失败喵';
    return;
  }
  stockMsgEl.textContent = '';
  stockMsgEl.classList.remove('ok');
  renderStock(data);
}

function stockLeverage() {
  const el = document.getElementById('stock-leverage');
  const value = el ? Number(el.value || 1) : 1;
  return Number.isFinite(value) && value >= 2 && value <= 5 ? value : 1;
}

async function stockAction(path, body, actionName) {
  stockMsgEl.textContent = '';
  stockMsgEl.classList.remove('ok');
  const { status, data } = await api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return false; }
  if (status !== 200 || !data.ok) {
    stockMsgEl.textContent = data.msg || `${actionName}失败喵`;
    return false;
  }
  const msg = data.msg || `${actionName}完成喵`;
  stockMsgEl.textContent = msg;
  stockMsgEl.classList.toggle('ok', /成交|成功/.test(msg));
  if (data.overview) renderStock(data.overview);
  await refresh();  // 兑换会改动鱼干，同步顶部余额
  return true;
}

document.getElementById('btn-stock-refresh').addEventListener('click', () => loadStock());
stockNewsRangeSaveEl.addEventListener('click', () => {
  const read = (el) => {
    const v = String(el.value || '').trim();
    return v === '' ? null : v;
  };
  stockSetNewsRange(read(stockNewsRangeUpEl), read(stockNewsRangeDownEl));
});
stockNewsRangeResetEl.addEventListener('click', () => stockSetNewsRange('默认', '默认'));

stockHoldingsEl.addEventListener('click', (e) => {
  const detailBtn = e.target.closest('.stock-detail-btn');
  if (detailBtn) {
    openStockDetail(detailBtn.dataset.code || '');
    return;
  }
  const coverBtn = e.target.closest('.stock-cover-btn');
  if (coverBtn) {
    const cell = coverBtn.closest('td');
    const input = cell ? cell.querySelector('.stock-cover-shares') : null;
    const shares = input && input.value ? Number(input.value) : null;
    stockAction('/api/stock/cover', {
      code: coverBtn.dataset.code || '',
      id: coverBtn.dataset.id || '',
      shares,
    }, '平空');
    return;
  }
  const shortBtn = e.target.closest('.stock-hold-short');
  if (shortBtn) {
    openStockDetail(shortBtn.dataset.code || '');
    return;
  }
  const sellBtn = e.target.closest('.stock-hold-sell');
  if (!sellBtn) return;
  const code = sellBtn.dataset.code || '';
  const holding = (((stockLastData || {}).portfolio || {}).holdings || [])
    .find((h) => h.code === code);
  if (!holding || !Number(holding.sellable)) return;
  if (!window.confirm(`卖出 ${holding.name} 的 ${holding.sellable} 股？`)) return;
  stockAction('/api/stock/sell', { code, shares: holding.sellable }, '卖出');
});

if (stockWarsEl) {
  stockWarsEl.addEventListener('click', async (e) => {
    const btn = e.target.closest('.stock-war-act');
    if (!btn) return;
    const actionName = btn.dataset.kind === 'squeeze' ? '挤压对手' : '宣传自己';
    const ok = await stockAction('/api/stock/war/activity', {
      code: btn.dataset.code || '',
      country: btn.dataset.country || '',
      kind: btn.dataset.kind || '',
    }, actionName);
    // 商战卡在页面底部，把结果也贴在卡片标题旁，免得只看到没反应
    if (stockWarSubEl && stockMsgEl.textContent) {
      stockWarSubEl.textContent = stockMsgEl.textContent;
      stockWarSubEl.style.color = ok ? '' : 'var(--danger)';
    }
  });
}

const stockWarStartBtn = document.getElementById('btn-stock-war-start');
if (stockWarStartBtn) {
  stockWarStartBtn.addEventListener('click', () => {
    const myCode = (stockWarMyCodeEl && stockWarMyCodeEl.value || '').trim();
    if (!myCode) {
      stockMsgEl.textContent = '先填上你这边出战的公司代码喵';
      return;
    }
    const code = (stockWarCodeEl && stockWarCodeEl.value || '').trim();
    if (!code) {
      stockMsgEl.textContent = '先填上对手公司的代码喵';
      return;
    }
    stockAction('/api/stock/war/start', { code, my_code: myCode }, '发动商战');
  });
}

function closeStockModal() {
  stockModalEl.classList.add('hidden');
  stockModalBodyEl.innerHTML = '';
}

document.getElementById('stock-modal-close').addEventListener('click', closeStockModal);
document.getElementById('stock-modal-mask').addEventListener('click', closeStockModal);

function stockTrendChart(history) {
  const pts = (history || []).map((h) => ({ t: String(h.t || ''), p: Number(h.p || 0) }));
  if (!pts.length) return '<p class="room-empty">还没有历史行情喵，等下一个整点再看看</p>';
  const W = 640, H = 220, L = 46, R = 14, T = 14, B = 28;
  const raw = pts.map((x) => x.p);
  let lo = Math.min(...raw);
  let hi = Math.max(...raw);
  if (hi - lo < 0.05) { hi += 0.5; lo -= 0.5; }
  const pad = (hi - lo) * 0.1;
  lo -= pad;
  hi += pad;
  const plotW = W - L - R;
  const plotH = H - T - B;
  const px = (i) => (pts.length === 1 ? L + plotW / 2 : L + (i / (pts.length - 1)) * plotW);
  const py = (p) => T + ((hi - p) / (hi - lo)) * plotH;
  const color = pts[pts.length - 1].p >= pts[0].p ? '#d3564d' : '#4fbf7a';
  const line = pts.map((pt, i) => `${i ? 'L' : 'M'}${px(i).toFixed(1)},${py(pt.p).toFixed(1)}`).join('');
  const grid = [0, 0.5, 1].map((f) => {
    const v = hi - f * (hi - lo);
    const yy = T + f * plotH;
    return `<line x1="${L}" y1="${yy}" x2="${W - R}" y2="${yy}" stroke="#3a3128" stroke-width="1" stroke-dasharray="3 4"/>`
      + `<text x="${L - 8}" y="${yy + 4}" text-anchor="end" fill="#a89b8a" font-size="11">${v.toFixed(1)}</text>`;
  }).join('');
  const firstLabel = pts[0].t ? `<text x="${L}" y="${H - 8}" fill="#a89b8a" font-size="11">${esc(pts[0].t)}</text>` : '';
  const lastLabel = pts[pts.length - 1].t
    ? `<text x="${W - R}" y="${H - 8}" text-anchor="end" fill="#a89b8a" font-size="11">${esc(pts[pts.length - 1].t)}</text>`
    : '';
  const dot = `<circle cx="${px(pts.length - 1).toFixed(1)}" cy="${py(pts[pts.length - 1].p).toFixed(1)}" r="3.5" fill="${color}"/>`;
  return `<svg class="stock-chart" viewBox="0 0 ${W} ${H}" role="img">
    ${grid}
    <path d="${line}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    ${dot}${firstLabel}${lastLabel}
  </svg>`;
}

function openStockDetail(code) {
  const c = ((stockLastData || {}).companies || []).find((x) => x.code === code);
  const mine = (((stockLastData || {}).portfolio || {}).holdings || [])
    .find((h) => h.code === code);
  const myShort = (((stockLastData || {}).portfolio || {}).shorts || [])
    .find((s) => s.code === code);
  if (!c) {
    // 已退市但仍挂在持仓里的股票：没有行情，只展示持仓与买卖记录
    stockModalEl.dataset.bondCountry = '';
    stockModalTitleEl.textContent = code;
    stockModalBodyEl.innerHTML = `
      <div class="stock-detail-meta"><span>已退市</span><span>行情不可用</span></div>
      ${mine ? `<div class="stock-detail-holders">
        <div class="section-title">我的持股</div>
        <div class="stock-detail-holder"><span>${stockMoney(mine.shares)} 股（锁定中）</span>
          <span>成本 ${Number(mine.avg_cost || 0).toFixed(1)}</span></div>
        ${(mine.lots || []).map((l) => `<div class="hint">${esc(l.time || '—')} ${stockMoney(l.shares)} 股｜成本 ${Number(l.cost).toFixed(1)}</div>`).join('')}
      </div>` : ''}
      ${myShort ? `<div class="stock-detail-holders">
        <div class="section-title">我的空头</div>
        <div class="stock-detail-holder"><span>做空 ${stockMoney(myShort.shares)} 股</span>
          <span>入场 ${Number(myShort.entry || 0).toFixed(1)} → 现价 ${Number(myShort.price || 0).toFixed(1)}</span></div>
        <div class="hint">保证金 ${stockMoney(Math.round(myShort.margin || 0))}｜浮动 ${Number(myShort.pnl || 0) >= 0 ? '+' : ''}${stockMoney(myShort.pnl || 0)}</div>
      </div>` : ''}
      ${!mine && !myShort ? '<p class="room-empty">你在这只股票上没有持仓喵</p>' : ''}
      <div class="stock-detail-holders">
        <div class="section-title">我的买卖记录</div>
        ${((mine && mine.trades) || []).length
          ? [...(mine.trades || [])].reverse().map((t) => `<div class="stock-detail-holder">
              <span>${esc(t.time || '—')} ${t.side === 'buy' ? '买入' : '卖出'} ${stockMoney(t.shares)} 股</span>
              <span>成交价 ${Number(t.price || 0).toFixed(1)}</span></div>`).join('')
          : '<p class="room-empty">暂无买卖记录</p>'}
      </div>`;
    stockModalEl.classList.remove('hidden');
    return;
  }
  const holders = c.all_holders || c.holders || [];
  const hist = c.history || [];
  const pct = Number(c.pct || 0);
  stockModalTitleEl.textContent = `${c.name}（${c.code}）`;
  stockModalBodyEl.innerHTML = `
    <div class="stock-detail-meta">
      <span>${esc(c.country_name)} · ${esc((c.sectors && c.sectors.length ? c.sectors : [c.sector]).join('、'))}</span>
      <span>现价 ${Number(c.price).toFixed(1)}</span>
      <span class="${pct >= 0 ? 'stock-up' : 'stock-down'}">${pct >= 0 ? '▲' : '▼'}${Math.abs(pct).toFixed(1)}%</span>
    </div>
    ${c.intro ? `<p class="stock-detail-policy">来历：${esc(c.intro)}</p>` : ''}
    ${c.policy ? `<p class="stock-detail-policy">当前方针：${esc(c.policy)}</p>` : ''}
    <div class="stock-short-box">
      <div class="section-title">买卖</div>
      <div class="stock-trade">
        <input class="stock-trade-shares stock-detail-shares" type="number" min="1" step="1" placeholder="股数" data-code="${esc(c.code)}">
        <button class="btn btn-primary btn-sm stock-detail-buy" type="button" data-code="${esc(c.code)}">买入</button>
        <button class="btn btn-ghost btn-sm stock-detail-sell" type="button" data-code="${esc(c.code)}">卖出</button>
      </div>
    </div>
    ${(c.board || []).length ? `
    <div class="stock-detail-holders">
      <div class="section-title">常驻董事</div>
      ${c.board.map((b, i) => `<div class="stock-detail-holder">
        <span>${i + 1}. ${esc(b.name)} <span class="era-path-kind">${esc(b.tag || '')}</span></span>
        <span>${stockMoney(b.shares)} 股</span></div>
        ${b.persona ? `<div class="hint">${esc(b.persona)}</div>` : ''}`).join('')}
    </div>` : ''}
    <div class="stock-detail-holders">
      <div class="section-title">我的持股</div>
      ${mine
        ? `<div class="stock-detail-holder"><span>${stockMoney(mine.shares)} 股（可卖 ${stockMoney(mine.sellable)}｜锁定 ${stockMoney(mine.locked)}）</span>
            <span>成本 ${Number(mine.avg_cost).toFixed(1)} → 现价 ${Number(mine.price || 0).toFixed(1)}</span></div>
          <div class="hint">市值 ${stockMoney(Math.round(mine.value))}｜浮动 ${mine.pnl >= 0 ? '+' : ''}${stockMoney(mine.pnl)}</div>`
        : '<p class="room-empty">你还没有买入这只股票喵</p>'}
    </div>
    ${stockTrendChart(hist)}
    <p class="hint">最近 ${hist.length} 个整点的收盘价走势，每个整点更新</p>
    <div class="stock-detail-holders">
      <div class="section-title">我的买卖记录</div>
      ${((mine && mine.trades) || []).length
        ? [...(mine.trades || [])].reverse().map((t) => `<div class="stock-detail-holder">
            <span>${esc(t.time || '—')} ${t.side === 'buy' ? '买入' : '卖出'} ${stockMoney(t.shares)} 股</span>
            <span>成交价 ${Number(t.price || 0).toFixed(1)}</span></div>`).join('')
        : '<p class="room-empty">暂无买卖记录（记录从本次更新后开始）</p>'}
    </div>
    <div class="stock-detail-holders">
      <div class="section-title">全部股东 · ${holders.length} 人</div>
      ${holders.length
        ? holders.map((h, i) => `<div class="stock-detail-holder${h.is_me ? ' stock-holder-me' : ''}"><span>${h.rank || i + 1}. ${esc(h.nick)}${h.is_me ? ' <span class="era-path-kind">你</span>' : ''}</span><span>${stockMoney(h.shares)} 股</span></div>`).join('')
        : '<p class="room-empty">暂无股东喵</p>'}
    </div>
    <div class="stock-detail-meeting">
      ${c.meeting_status
        ? `<button class="btn btn-primary btn-sm stock-meeting-open" type="button" data-code="${esc(c.code)}" data-mode="enter">进入股东大会</button>`
        : c.can_start_meeting
          ? `<button class="btn btn-primary btn-sm stock-meeting-open" type="button" data-code="${esc(c.code)}" data-mode="start">召集股东大会</button>`
          : `<p class="hint">要成为持股最多、且股份足够多的那位股东，才能敲钟召集董事会喵。</p>`}
    </div>
    <div class="stock-short-box">
      <div class="section-title">押它下跌（做空）</div>
      <p class="hint">先付一成保证金，不收手续费，不设固定期限；开仓当天不能平，要到第二天才能平空。</p>
      <div class="stock-short-row">
        <input id="stock-short-shares" class="stock-short-shares" type="number" min="1" step="1" placeholder="股数" data-code="${esc(c.code)}">
        <button class="btn btn-primary btn-sm stock-short-btn" type="button" data-code="${esc(c.code)}">开空</button>
      </div>
    </div>
    <div class="stock-short-box">
      <div class="section-title">改换经营方向</div>
      <p class="hint">持有 ≥${stockMoney((((stockLastData || {}).rules || {}).policy_min_shares) || 1000)} 股且为最大股东，可在开市时段操作；方向用两到四个字，多个方向用空格隔开。</p>
      <div class="stock-short-row">
        <input id="stock-sector-input" class="stock-sector-input" maxlength="20" placeholder="例：物流 航运">
        <button class="btn btn-primary btn-sm stock-sector-replace" type="button" data-code="${esc(c.code)}">改营</button>
        <button class="btn btn-ghost btn-sm stock-sector-expand" type="button" data-code="${esc(c.code)}">拓展</button>
      </div>
    </div>`;
  stockModalEl.classList.remove('hidden');
}

function openStockCountry(code) {
  const info = ((stockLastData || {}).countries || []).find((x) => x.code === code);
  if (!info) return;
  stockModalEl.dataset.bondCountry = '';
  stockModalTitleEl.textContent = info.name || code;
  const listed = ((stockLastData || {}).companies || []).filter((c) => c.country === code);
  stockModalBodyEl.innerHTML = `
    <div class="stock-detail-meta">
      <span>${info.alive ? '存国' : '已亡'}</span>
      <span>${esc(info.system || '集权')}</span>
      <span>${esc(info.style || '')}</span>
    </div>
    ${info.alive ? `
      <div class="stock-detail-holders">
        <div class="section-title">君主</div>
        <div class="stock-detail-holder"><span>${esc(info.monarch || '未知')}</span><span>${esc(info.style || '性情难测')}</span></div>
        ${info.persona ? `<div class="hint">${esc(info.persona)}</div>` : ''}
      </div>
      <div class="stock-detail-holders">
        <div class="section-title">起源</div>
        <p class="hint">${esc(info.origin || '记载散佚')}</p>
      </div>
      <div class="stock-detail-holders">
        <div class="section-title">在册企业 ${listed.length} 家</div>
        ${listed.length ? listed.map((c) => `<div class="stock-detail-holder"><span>${esc(c.code)} ${esc(c.name)}</span><span>${esc((c.sectors || [c.sector]).join('、'))}</span></div>`).join('') : '<p class="room-empty">暂无企业喵</p>'}
      </div>`
    : `<div class="stock-detail-holders">
        <div class="section-title">国祚已绝</div>
        <p class="hint">${esc(info.fall_reason || '王庭倾覆，国号从地图上抹去')}</p>
      </div>`}`;
  stockModalEl.classList.remove('hidden');
}

function openStockBondDetail(country) {
  const b = ((stockLastData || {}).bonds || []).find((x) => x.country === country);
  if (!b) return;
  const rules = (stockLastData || {}).rules || {};
  const influence = Number(rules.bond_influence_shares || 10000);
  const held = Number(b.my_shares || 0);
  const canPolicy = held >= influence;
  const holders = b.holders || [];
  const pct = Number(b.pct || 0);
  stockModalEl.dataset.bondCountry = country;
  stockModalTitleEl.textContent = `${b.name}（${b.code}）`;
  stockModalBodyEl.innerHTML = `
    <div class="stock-detail-meta">
      <span>${esc(b.country_name)}</span>
      <span>现价 ${Number(b.price).toFixed(2)}</span>
      <span class="${pct >= 0 ? 'stock-up' : 'stock-down'}">${pct >= 0 ? '▲' : '▼'}${Math.abs(pct).toFixed(1)}%</span>
      <span>我的持有 ${stockMoney(held)} 张</span>
    </div>
    ${b.policy ? `<p class="stock-detail-policy">当前国策诉求：${esc(b.policy)}</p>` : ''}
    ${stockTrendChart(b.history)}
    <p class="hint">最近 ${(b.history || []).length} 个整点的国债价格走势，波动远小于股票</p>
    <div class="stock-detail-holders">
      <div class="section-title">前三大持有人</div>
      ${holders.length
        ? holders.map((h, i) => `<div class="stock-detail-holder"><span>${h.rank || i + 1}. ${esc(h.nick)}</span><span>${stockMoney(h.shares)} 张</span></div>`).join('')
        : '<p class="room-empty">暂无持有人喵</p>'}
    </div>
    <div class="stock-bond-policy-box">
      <div class="section-title">影响国家发展方针</div>
      <p class="hint">${canPolicy
        ? `已达门槛（持有 ${stockMoney(held)} 张），可以提交诉求；AI 会一定程度参考，不保证完全照办。`
        : `还需持有 ${stockMoney(Math.max(0, influence - held))} 张才能提交（门槛 ${stockMoney(influence)} 张）。`}</p>
      <div class="stock-bond-policy-row">
        <input id="stock-bond-policy-input" maxlength="100" placeholder="例：优先发展矿脉与军备，加强与邻国贸易"
          ${canPolicy ? '' : 'disabled'}>
        <button class="btn btn-primary btn-sm stock-bond-policy-btn" type="button" ${canPolicy ? '' : 'disabled'}>提交诉求</button>
      </div>
    </div>`;
  stockModalEl.classList.remove('hidden');
}

function fillMaxBondShares(btn) {
  const code = btn.dataset.code || '';
  const data = stockLastData || {};
  const p = data.portfolio || {};
  const rules = data.rules || {};
  const row = btn.closest('tr');
  const input = row && row.querySelector('.stock-bond-shares');
  if (!input) return;
  const isBuy = btn.classList.contains('stock-bond-max-buy');
  const minShares = Number(rules.bond_min_shares || 100);
  let max = 0;
  if (isBuy) {
    const bond = (data.bonds || []).find((b) => b.code === code) || {};
    const price = Number(bond.price || 0);
    const fee = Number(rules.buy_fee || 0);
    const catnip = Number(p.catnip || 0);
    let byCash = price > 0 ? Math.floor(catnip / (price * (1 + fee))) : 0;
    let guard = 0;
    while (byCash > 0 && guard < 1000) {
      const cost = Math.round(byCash * price);
      const realFee = fee > 0 ? Math.max(1, Math.round(cost * fee)) : 0;
      if (cost + realFee <= catnip) break;
      byCash -= 1;
      guard += 1;
    }
    max = Math.min(byCash, Number(rules.max_shares || byCash));
    if (max < minShares) max = 0;
  } else {
    const holding = (p.bonds || []).find((b) => b.code === code);
    max = holding ? Number(holding.sellable || 0) : 0;
  }
  input.value = max > 0 ? String(max) : '';
  stockMsgEl.classList.remove('ok');
  if (max > 0) {
    stockMsgEl.textContent = isBuy
      ? `已填入国债买入上限 ${stockMoney(max)} 张`
      : `已填入国债可卖上限 ${stockMoney(max)} 张`;
    input.focus();
    input.select();
  } else {
    stockMsgEl.textContent = isBuy
      ? `猫薄荷不足，买不起 ${minShares} 张喵`
      : '没有可卖的国债喵（可能还在锁定中）';
  }
}

function fillMaxShares(btn) {
  const code = btn.dataset.code || '';
  const data = stockLastData || {};
  const p = data.portfolio || {};
  const rules = data.rules || {};
  const row = btn.closest('tr');
  const input = row && row.querySelector('.stock-trade-shares');
  if (!input) return;
  const isBuy = btn.classList.contains('stock-max-buy');
  let max = 0;
  if (isBuy) {
    const company = (data.companies || []).find((c) => c.code === code) || {};
    const price = Number(company.price || 0);
    const fee = Number(rules.buy_fee || 0);
    const catnip = Number(p.catnip || 0);
    const lev = stockLeverage();
    let byCash = price > 0 ? Math.floor(catnip * lev / (price * (1 + fee))) : 0;
    // 手续费大于 0 时按「最低 1 猫薄荷」保底，逐股回退到真正买得起的股数
    let guard = 0;
    while (byCash > 0 && guard < 1000) {
      const cost = Math.round(byCash * price / lev);
      const realFee = fee > 0 ? Math.max(1, Math.round(cost * fee)) : 0;
      if (cost + realFee <= catnip) break;
      byCash -= 1;
      guard += 1;
    }
    max = Math.min(byCash, Number(rules.max_shares || byCash));
    if (max < 10) max = 0;
  } else {
    const holding = (p.holdings || []).find((h) => h.code === code);
    max = holding ? Number(holding.sellable || 0) : 0;
  }
  input.value = max > 0 ? String(max) : '';
  stockMsgEl.classList.remove('ok');
  if (max > 0) {
    stockMsgEl.textContent = isBuy
      ? `已填入买入上限 ${stockMoney(max)} 股`
      : `已填入可卖上限 ${stockMoney(max)} 股`;
    input.focus();
    input.select();
  } else {
    stockMsgEl.textContent = isBuy
      ? '猫薄荷不足，买不起 10 股喵'
      : '没有可卖的股份喵（可能还在锁定中）';
  }
}

stockMarketBodyEl.addEventListener('click', (e) => {
  const detailBtn = e.target.closest('.stock-detail-btn');
  if (detailBtn) {
    openStockDetail(detailBtn.dataset.code || '');
    return;
  }
  const shortOpen = e.target.closest('.stock-short-open');
  if (shortOpen) {
    openStockDetail(shortOpen.dataset.code || '');
    return;
  }
  const maxBtn = e.target.closest('.stock-max-buy, .stock-max-sell');
  if (maxBtn) {
    fillMaxShares(maxBtn);
    return;
  }
  const btn = e.target.closest('.stock-buy, .stock-sell');
  if (!btn) return;
  const code = btn.dataset.code || '';
  const input = btn.closest('.stock-trade').querySelector('input');
  const shares = input ? input.value.trim() : '';
  if (!shares) {
    stockMsgEl.textContent = '先填要交易的股数喵';
    stockMsgEl.classList.remove('ok');
    return;
  }
  const isBuy = btn.classList.contains('stock-buy');
  const body = isBuy ? { code, shares, leverage: stockLeverage() } : { code, shares };
  stockAction(`/api/stock/${isBuy ? 'buy' : 'sell'}`, body,
    isBuy ? '买入' : '卖出');
});

stockMarketBodyEl.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter' || !e.target.classList.contains('stock-trade-shares')) return;
  e.preventDefault();
  const box = e.target.closest('.stock-trade');
  const buyBtn = box && box.querySelector('.stock-buy');
  if (buyBtn) buyBtn.click();
});

stockEraCountriesEl.addEventListener('click', (e) => {
  const btn = e.target.closest('.era-country-btn');
  if (btn) openStockCountry(btn.dataset.country || '');
});

stockBondBodyEl.addEventListener('click', (e) => {
  const detailBtn = e.target.closest('.stock-bond-detail-btn');
  if (detailBtn) {
    openStockBondDetail(detailBtn.dataset.country || '');
    return;
  }
  const maxBtn = e.target.closest('.stock-bond-max-buy, .stock-bond-max-sell');
  if (maxBtn) {
    fillMaxBondShares(maxBtn);
    return;
  }
  const btn = e.target.closest('.stock-bond-buy, .stock-bond-sell');
  if (!btn) return;
  const code = btn.dataset.code || '';
  const input = btn.closest('.stock-trade').querySelector('input');
  const shares = input ? input.value.trim() : '';
  if (!shares) {
    stockMsgEl.textContent = '先填要交易的国债张数喵';
    stockMsgEl.classList.remove('ok');
    return;
  }
  const isBuy = btn.classList.contains('stock-bond-buy');
  stockAction(`/api/stock/${isBuy ? 'bond_buy' : 'bond_sell'}`, { code, shares },
    isBuy ? '买入国债' : '卖出国债');
});

stockBondBodyEl.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter' || !e.target.classList.contains('stock-bond-shares')) return;
  e.preventDefault();
  const box = e.target.closest('.stock-trade');
  const buyBtn = box && box.querySelector('.stock-bond-buy');
  if (buyBtn) buyBtn.click();
});

stockModalBodyEl.addEventListener('click', async (e) => {
  const tradeBtn = e.target.closest('.stock-detail-buy, .stock-detail-sell');
  if (tradeBtn) {
    const code = tradeBtn.dataset.code || '';
    const input = stockModalBodyEl.querySelector('.stock-detail-shares');
    const shares = input ? input.value.trim() : '';
    if (!shares) {
      stockMsgEl.textContent = '先填要交易的股数喵';
      stockMsgEl.classList.remove('ok');
      return;
    }
    const isBuy = tradeBtn.classList.contains('stock-detail-buy');
    const body = isBuy ? { code, shares, leverage: stockLeverage() } : { code, shares };
    const ok = await stockAction(`/api/stock/${isBuy ? 'buy' : 'sell'}`,
      body, isBuy ? '买入' : '卖出');
    if (ok) openStockDetail(code);
    return;
  }
  const shortBtn = e.target.closest('.stock-short-btn');
  if (shortBtn) {
    const code = shortBtn.dataset.code || '';
    const sharesEl = document.getElementById('stock-short-shares');
    const shares = sharesEl ? sharesEl.value.trim() : '';
    if (!shares) {
      stockMsgEl.textContent = '先填要做空的股数喵';
      stockMsgEl.classList.remove('ok');
      return;
    }
    const ok = await stockAction('/api/stock/short', { code, shares }, '开空');
    if (ok) closeStockModal();
    return;
  }
  const sectorBtn = e.target.closest('.stock-sector-replace, .stock-sector-expand');
  if (sectorBtn) {
    const code = sectorBtn.dataset.code || '';
    const input = document.getElementById('stock-sector-input');
    const raw = input ? input.value.trim() : '';
    if (!raw) {
      stockMsgEl.textContent = '先填新的经营方向喵';
      stockMsgEl.classList.remove('ok');
      return;
    }
    const sectors = raw.split(/[\s,，、/]+/).filter(Boolean);
    const replace = sectorBtn.classList.contains('stock-sector-replace');
    const ok = await stockAction('/api/stock/sector', { code, sectors, replace }, replace ? '改营' : '拓展');
    if (ok) {
      closeStockModal();
      openStockDetail(code);
    }
    return;
  }
  const meetingBtn = e.target.closest('.stock-meeting-open');
  if (meetingBtn) {
    const code = meetingBtn.dataset.code || '';
    const mode = meetingBtn.dataset.mode || 'enter';
    closeStockModal();
    if (mode === 'start') await stockMeetingStart(code);
    else await openStockMeeting(code);
    return;
  }
  const btn = e.target.closest('.stock-bond-policy-btn');
  if (!btn) return;
  const country = stockModalEl.dataset.bondCountry || '';
  const input = document.getElementById('stock-bond-policy-input');
  const text = input ? input.value.trim() : '';
  if (!text) {
    stockMsgEl.textContent = '先填国家发展方针诉求喵';
    stockMsgEl.classList.remove('ok');
    return;
  }
  const ok = await stockAction('/api/stock/bond_policy', { code: country, text }, '提交国策');
  if (ok) {
    closeStockModal();
    openStockBondDetail(country);
  }
});

stockModalBodyEl.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter' || !e.target.classList.contains('stock-detail-shares')) return;
  e.preventDefault();
  const buyBtn = stockModalBodyEl.querySelector('.stock-detail-buy');
  if (buyBtn) buyBtn.click();
});

document.getElementById('btn-stock-deposit').addEventListener('click', () => {
  const stone = stockStoneEl.value.trim();
  if (!stone) {
    stockMsgEl.textContent = '先填要兑换的猫眼石数量喵';
    stockMsgEl.classList.remove('ok');
    return;
  }
  stockAction('/api/stock/deposit', { stone }, '充值');
});

document.getElementById('btn-stock-withdraw').addEventListener('click', () => {
  const stone = stockStoneEl.value.trim();
  if (!stone) {
    stockMsgEl.textContent = '先填要兑换的猫眼石数量喵';
    stockMsgEl.classList.remove('ok');
    return;
  }
  stockAction('/api/stock/withdraw', { stone }, '提现');
});

// ==================== 股东大会（董事会） ====================

const stockMeetingModalEl = document.getElementById('stock-meeting-modal');
const stockMeetingTitleEl = document.getElementById('stock-meeting-title');
const stockMeetingSubEl = document.getElementById('stock-meeting-sub');
const stockMeetingTimerEl = document.getElementById('stock-meeting-timer');
const stockMeetingLogEl = document.getElementById('stock-meeting-log');
const stockMeetingDraftEl = document.getElementById('stock-meeting-draft');
const stockMeetingVotesEl = document.getElementById('stock-meeting-votes');
const stockMeetingResultEl = document.getElementById('stock-meeting-result');
const stockMeetingComposeEl = document.getElementById('stock-meeting-compose');
const stockMeetingInputEl = document.getElementById('stock-meeting-input');
const stockMeetingSendEl = document.getElementById('stock-meeting-send');
const stockMeetingHostEl = document.getElementById('stock-meeting-host');
const stockMeetingHostInputEl = document.getElementById('stock-meeting-host-input');
const stockMeetingHostSaveEl = document.getElementById('stock-meeting-host-save');
const stockMeetingOptionsEl = document.getElementById('stock-meeting-options');
const stockMeetingFinishEl = document.getElementById('stock-meeting-finish');

const MEETING_ROLE_LABEL = { system: '书记员', host: '召集人', holder: '股东', ai: '老股东' };
let stockMeetingCode = '';
let stockMeetingTimer = null;
let stockMeetingBusy = false;
let stockMeetingCurrent = null;
const STOCK_VOTE_LABEL = { ai: '书记员汇总', host: '大股东方针', old: '沿用旧方针' };

function stockVoteLabels(choices) {
  return (Array.isArray(choices) ? choices : [])
    .map((c) => STOCK_VOTE_LABEL[c] || c).join('、');
}

function stopStockMeetingPolling() {
  if (stockMeetingTimer) {
    clearInterval(stockMeetingTimer);
    stockMeetingTimer = null;
  }
}

function closeStockMeeting() {
  stopStockMeetingPolling();
  stockMeetingCode = '';
  stockMeetingModalEl.classList.add('hidden');
}

async function stockMeetingStart(code) {
  const { status, data } = await api('/api/stock/meeting/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code }),
  });
  if (status === 401) { homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    stockMsgEl.textContent = data.msg || '钟没敲响喵';
    stockMsgEl.classList.remove('ok');
    return;
  }
  if (data.overview) renderStock(data.overview);
  stockMeetingCode = code;
  stockMeetingModalEl.classList.remove('hidden');
  stopStockMeetingPolling();
  stockMeetingTimer = setInterval(refreshStockMeeting, 2000);
  await refreshStockMeeting();
}

async function openStockMeeting(code) {
  stockMeetingCode = code;
  stockMeetingModalEl.classList.remove('hidden');
  stockMeetingTitleEl.textContent = '董事会';
  stockMeetingSubEl.textContent = '书记员正在准备纸笔…';
  stopStockMeetingPolling();
  stockMeetingTimer = setInterval(refreshStockMeeting, 2000);
  await refreshStockMeeting();
}

async function refreshStockMeeting() {
  const code = stockMeetingCode;
  if (!code) return;
  const { status, data } = await api(`/api/stock/meeting?code=${encodeURIComponent(code)}`);
  if (code !== stockMeetingCode) return;  // 已经换场/离席，丢弃迟到响应
  if (status === 401) { closeStockMeeting(); homePanel.classList.add('hidden'); showLogin(); return; }
  if (status !== 200 || !data.ok) {
    stockMeetingSubEl.textContent = data.msg || '这场会议暂时进不去喵';
    return;
  }
  if (!data.active) {
    stopStockMeetingPolling();
    stockMeetingTitleEl.textContent = '董事会散会了';
    stockMeetingSubEl.textContent = data.msg || '这场会议已经结束喵';
    stockMeetingTimerEl.textContent = '';
    stockMeetingComposeEl.classList.add('hidden');
    stockMeetingHostEl.classList.add('hidden');
    stockMeetingOptionsEl.classList.add('hidden');
    stockMeetingFinishEl.classList.add('hidden');
    stockMeetingVotesEl.classList.add('hidden');
    if (data.overview) renderStock(data.overview);
    return;
  }
  renderStockMeeting(data.meeting || {});
  if (data.overview) renderStock(data.overview);   // 散会后同步刷新公司方针
  if ((data.meeting || {}).status === 'closed') stopStockMeetingPolling();
}

function renderStockMeeting(m) {
  stockMeetingCurrent = m;
  const status = m.status || 'open';
  const myVote = Array.isArray(m.my_vote) ? m.my_vote : (m.my_vote ? [m.my_vote] : []);
  const logWasBottom = stockMeetingLogEl.scrollTop + stockMeetingLogEl.clientHeight
    >= stockMeetingLogEl.scrollHeight - 40;

  stockMeetingTitleEl.textContent = `${m.company || ''} · 股东大会`;
  stockMeetingSubEl.textContent =
    `${(m.sectors || []).join('、') || '综合'}｜`
    + `${m.is_host ? '你是本次召集人' : `召集人是 ${m.host_name || '另一位股东'}`}｜`
    + `你的持股 ${stockMoney(m.my_shares)} 股`;

  const remain = Number(m.remaining || 0);
  if (status === 'confirm') {
    stockMeetingTimerEl.textContent = remain > 0 ? `确认剩余 ${remain}s` : '确认时间到，正在定案…';
    const picked = stockVoteLabels(myVote);
    stockMeetingSubEl.textContent += picked
      ? `｜你已投：${picked}（可多选，可改投）`
      : (m.can_vote ? '｜你还没投票，可同时支持多套方针' : '');
  } else if (status === 'open') {
    stockMeetingTimerEl.textContent = remain > 0 ? `讨论剩余 ${remain}s` : '时间到，书记员落笔中…';
  } else {
    stockMeetingTimerEl.textContent = '会议已结束';
  }

  stockMeetingLogEl.innerHTML = (m.messages || []).map((msg) => {
    const role = MEETING_ROLE_LABEL[msg.role] ? msg.role : 'holder';
    return `<div class="meeting-msg meeting-msg-${role}">
      <div class="meeting-msg-head">${esc(msg.name)}<span>${MEETING_ROLE_LABEL[role]}</span></div>
      <div class="meeting-msg-text">${esc(msg.text)}</div>
    </div>`;
  }).join('') || '<p class="room-empty">还没有人开口喵</p>';
  if (logWasBottom) stockMeetingLogEl.scrollTop = stockMeetingLogEl.scrollHeight;

  const options = Array.isArray(m.options) ? m.options : [];
  if (status === 'open') {
    stockMeetingDraftEl.classList.remove('hidden');
    stockMeetingDraftEl.innerHTML = `
      <div class="section-title">当前方针</div>
      <p>${esc(m.current_policy || '暂无，仍按老规矩营生')}</p>
      ${m.host_policy ? `<div class="section-title">大股东定稿</div><p>${esc(m.host_policy)}</p>` : ''}
      <p class="hint">散会前书记员会另拟一份汇总方针，连同旧方针一起交股东确认。</p>`;
  } else if (status === 'confirm' || status === 'closed') {
    stockMeetingDraftEl.classList.remove('hidden');
    stockMeetingDraftEl.innerHTML = `
      <div class="section-title">三套方针</div>
      ${options.map((o) => `<div class="meeting-option">
        <div class="meeting-option-label">${esc(o.label || o.key)}</div>
        <p>${esc(o.policy || '')}</p>
        ${(o.sectors || []).length
          ? `<p class="hint">经营范围：${esc(o.sectors.join('、'))}</p>` : ''}
      </div>`).join('')}`;
  } else {
    stockMeetingDraftEl.classList.add('hidden');
  }

  const votes = m.votes || {};
  if (status === 'confirm' || status === 'closed') {
    const humanLine = (votes.human || []).map((x) => {
      const label = stockVoteLabels(x.choices || [x.choice]);
      return `${esc(x.name)}（${stockMoney(x.shares || 0)} 股）${label}`;
    }).join('｜');
    const boardLine = (votes.board || []).map((x) => {
      const label = stockVoteLabels(x.choices || [x.choice]);
      return `${esc(x.name)}（${stockMoney(x.shares || 0)} 股）${label}`;
    }).join('｜');
    stockMeetingVotesEl.classList.remove('hidden');
    stockMeetingVotesEl.innerHTML = `
      <div class="section-title">${status === 'confirm' ? '股东确认中' : '确认结果'}</div>
      <p>书记员汇总 ${stockMoney(votes.ai || 0)} 股 · 大股东方针 ${stockMoney(votes.host || 0)} 股 · 沿用旧方针 ${stockMoney(votes.old || 0)} 股</p>
      <p class="hint">已确认 ${stockMoney(votes.total || 0)} / ${stockMoney(votes.eligible || 0)} 股（按持股比例计票，可同时支持多套；确认阶段半小时内随时可以回来投票或改票，未表态者按沿用旧方针计）</p>
      ${humanLine ? `<p class="hint">在场股东：${humanLine}</p>` : ''}
      ${boardLine ? `<p class="hint">董事会老股东：${boardLine}</p>` : ''}`;
  } else {
    stockMeetingVotesEl.classList.add('hidden');
  }

  if (status === 'closed') {
    const changed = !!m.result_choice && m.result_choice !== 'old';
    const rc = m.result_counts || {};
    stockMeetingResultEl.classList.remove('hidden');
    stockMeetingResultEl.classList.toggle('ok', changed);
    stockMeetingResultEl.innerHTML = `
      <p>${esc(m.result || '会议结束')}</p>
      ${rc.eligible
        ? `<p class="hint">确认票数：书记员汇总 ${stockMoney(rc.ai || 0)} 股 · 大股东方针 ${stockMoney(rc.host || 0)} 股 · 沿用旧方针 ${stockMoney(rc.old || 0)} 股（共 ${stockMoney(rc.eligible)} 股）</p>`
        : ''}
      ${m.policy ? `<p class="hint">当前方针：${esc(m.policy)}</p>` : ''}`;
  } else {
    stockMeetingResultEl.classList.add('hidden');
  }

  stockMeetingComposeEl.classList.toggle('hidden', status !== 'open');
  stockMeetingInputEl.disabled = !m.can_speak;
  stockMeetingSendEl.disabled = !m.can_speak;
  stockMeetingInputEl.placeholder = m.can_speak ? '说点什么…' : '股份还不够，只能旁听喵';

  const canHostEdit = status === 'open' && !!m.can_set_policy;
  stockMeetingHostEl.classList.toggle('hidden', !canHostEdit);
  stockMeetingHostSaveEl.disabled = !canHostEdit;
  if (canHostEdit && document.activeElement !== stockMeetingHostInputEl) {
    stockMeetingHostInputEl.value = m.host_policy || '';
  }

  stockMeetingOptionsEl.classList.toggle('hidden', status !== 'confirm' || !options.length);
  stockMeetingOptionsEl.innerHTML = status === 'confirm'
    ? options.map((o) => `<button class="btn btn-ghost btn-sm${myVote.includes(o.key) ? ' is-active' : ''}"
        type="button" data-choice="${esc(o.key)}"${m.can_vote ? '' : ' disabled'}>${myVote.includes(o.key) ? '✓ ' : ''}${esc(o.label || o.key)}</button>`).join('')
    : '';

  stockMeetingFinishEl.classList.toggle('hidden', !m.can_finish);
  stockMeetingFinishEl.textContent = status === 'confirm' ? '提前结束确认' : '宣布进入确认';
}

async function stockMeetingAct(path, body, label) {
  const code = stockMeetingCode;
  if (!code || stockMeetingBusy) return false;
  stockMeetingBusy = true;
  stockMeetingSubEl.textContent = `${label}…`;
  const { status, data } = await api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code, ...body }),
  });
  stockMeetingBusy = false;
  if (code !== stockMeetingCode) return false;
  if (status === 401) { closeStockMeeting(); homePanel.classList.add('hidden'); showLogin(); return false; }
  if (status !== 200 || !data.ok) {
    stockMeetingSubEl.textContent = data.msg || `${label}失败喵`;
    return false;
  }
  if (data.overview) renderStock(data.overview);
  if (data.active) renderStockMeeting(data.meeting || {});
  else refreshStockMeeting();
  return true;
}

async function stockMeetingSay() {
  const text = stockMeetingInputEl.value.trim();
  if (!text) {
    stockMeetingSubEl.textContent = '先说点什么，书记员才好记下来喵';
    return;
  }
  const ok = await stockMeetingAct('/api/stock/meeting/say', { text }, '记录中');
  if (ok) stockMeetingInputEl.value = '';
}

async function stockMeetingSetPolicy() {
  const text = stockMeetingHostInputEl.value.trim();
  await stockMeetingAct('/api/stock/meeting/policy', { text }, '定稿方针');
}

stockMeetingSendEl.addEventListener('click', stockMeetingSay);
stockMeetingInputEl.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter') return;
  e.preventDefault();
  stockMeetingSay();
});
stockMeetingHostSaveEl.addEventListener('click', stockMeetingSetPolicy);
stockMeetingHostInputEl.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter') return;
  e.preventDefault();
  stockMeetingSetPolicy();
});
stockMeetingOptionsEl.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-choice]');
  if (!btn || btn.disabled) return;
  const key = btn.dataset.choice;
  const cur = Array.isArray(stockMeetingCurrent?.my_vote) ? stockMeetingCurrent.my_vote
    : (stockMeetingCurrent?.my_vote ? [stockMeetingCurrent.my_vote] : []);
  const next = cur.includes(key) ? cur.filter((k) => k !== key) : [...cur, key];
  stockMeetingAct('/api/stock/meeting/vote', { choice: next }, '提交确认');
});
stockMeetingFinishEl.addEventListener('click', () => stockMeetingAct('/api/stock/meeting/finish', {}, '请书记员收尾'));
document.getElementById('stock-meeting-close').addEventListener('click', closeStockMeeting);
document.getElementById('stock-meeting-mask').addEventListener('click', closeStockMeeting);

// ==================== 意见栏 ====================

const feedbackFormEl = document.getElementById('feedback-form');
const feedbackInputEl = document.getElementById('feedback-input');
const feedbackMsgEl = document.getElementById('feedback-msg');
const feedbackListEl = document.getElementById('feedback-list');
let feedbackAdmin = false;

const FEEDBACK_STATUS = {
  pending: { label: '待处理', cls: 'is-pending' },
  approved: { label: '已采纳', cls: 'is-approved' },
  rejected: { label: '未采纳', cls: 'is-rejected' },
};

function feedbackTime(ts) {
  if (!ts) return '';
  const d = new Date(ts * 1000);
  const pad = (n) => String(n).padStart(2, '0');
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} `
    + `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

async function loadFeedback() {
  if (!feedbackListEl) return;
  feedbackListEl.innerHTML = '<p class="room-empty">加载中…</p>';
  const { status, data } = await api('/api/feedback');
  if (status === 401) { showLogin(); return; }
  if (status !== 200 || !data.ok) {
    feedbackListEl.innerHTML = '<p class="room-empty">留言加载失败喵</p>';
    return;
  }
  feedbackAdmin = !!data.is_admin;
  renderFeedback(data.items || []);
}

function renderFeedback(items) {
  if (!items.length) {
    feedbackListEl.innerHTML = '<p class="room-empty">还没有留言，来做第一个提意见的喵～</p>';
    return;
  }
  feedbackListEl.innerHTML = items.map((item) => {
    const meta = FEEDBACK_STATUS[item.status] || FEEDBACK_STATUS.pending;
    const adminBox = feedbackAdmin ? `
      <div class="feedback-admin-row">
        <button class="btn btn-ghost feedback-btn${item.status === 'approved' ? ' is-on' : ''}"
                data-fb-status="approved" data-fb-id="${item.id}" type="button">✓ 采纳</button>
        <button class="btn btn-ghost feedback-btn${item.status === 'rejected' ? ' is-on' : ''}"
                data-fb-status="rejected" data-fb-id="${item.id}" type="button">✗ 拒绝</button>
        <input class="feedback-reply-input" data-fb-reply-input="${item.id}" maxlength="300"
               placeholder="回复内容（可留空）" value="${esc(item.reply)}">
        <button class="btn btn-ghost" data-fb-reply="${item.id}" type="button">回复</button>
      </div>` : '';
    return `
      <div class="feedback-item${item.is_mine ? ' is-mine' : ''}">
        <div class="feedback-head">
          <span class="feedback-nick">${esc(item.nick)}${item.is_mine ? ' · 你' : ''}</span>
          <span class="feedback-time">${feedbackTime(item.ts)}</span>
          <span class="feedback-status ${meta.cls}">${meta.label}</span>
        </div>
        <div class="feedback-body">${esc(item.text)}</div>
        ${item.reply
          ? `<div class="feedback-reply"><b>管理员回复：</b>${esc(item.reply)}</div>` : ''}
        ${adminBox}
      </div>`;
  }).join('');
}

async function reviewFeedback(id, nextStatus, reply) {
  const payload = { id };
  if (nextStatus) payload.status = nextStatus;
  if (reply !== null) payload.reply = reply;
  const { status, data } = await api('/api/feedback/review', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (status === 200 && data.ok) {
    loadFeedback();
  } else {
    feedbackMsgEl.classList.remove('ok');
    feedbackMsgEl.textContent = data.msg || '处理失败喵';
  }
}

feedbackFormEl.addEventListener('submit', async (event) => {
  event.preventDefault();
  const text = feedbackInputEl.value.trim();
  if (!text) {
    feedbackMsgEl.classList.remove('ok');
    feedbackMsgEl.textContent = '留言不能是空的喵';
    return;
  }
  feedbackMsgEl.textContent = '提交中…';
  const { status, data } = await api('/api/feedback', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
  if (status === 200 && data.ok) {
    feedbackInputEl.value = '';
    feedbackMsgEl.classList.add('ok');
    feedbackMsgEl.textContent = '留言已提交喵';
    loadFeedback();
  } else {
    feedbackMsgEl.classList.remove('ok');
    feedbackMsgEl.textContent = data.msg || '提交失败喵';
  }
});

feedbackListEl.addEventListener('click', (event) => {
  const statusBtn = event.target.closest('[data-fb-status]');
  if (statusBtn) {
    reviewFeedback(Number(statusBtn.dataset.fbId), statusBtn.dataset.fbStatus, null);
    return;
  }
  const replyBtn = event.target.closest('[data-fb-reply]');
  if (replyBtn) {
    const id = Number(replyBtn.dataset.fbReply);
    const input = feedbackListEl.querySelector(`[data-fb-reply-input="${id}"]`);
    reviewFeedback(id, null, input ? input.value.trim() : '');
  }
});
