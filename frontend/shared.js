function startClock(){
  const el = document.getElementById('clock');
  if(!el) return;
  function tick(){
    const d = new Date();
    el.textContent = String(d.getHours()).padStart(2,'0') + ':' + String(d.getMinutes()).padStart(2,'0');
  }
  tick(); setInterval(tick, 10000);
}

function fillTicker(items){
  const track = document.getElementById('tickerTrack');
  if(!track) return;
  [...items, ...items].forEach(t => {
    const s = document.createElement('span');
    s.className = 'ticker-item';
    s.innerHTML = '<i></i>' + t;
    track.appendChild(s);
  });
}

<<<<<<< HEAD
/* ---------- Auth ----------
   A JWT from the backend, kept in localStorage so it survives a page
   reload/tab close — this is a personal finance dashboard, not a bank's
   own login, so "stay signed in" is the right default. Every protected
   page calls requireAuth() before it does anything else; every request
   to the backend goes through authFetch() so the token is never
   forgotten on one page and not another. */

const AUTH_TOKEN_KEY = 'finsage_token';
const AUTH_EMAIL_KEY = 'finsage_email';

function getToken(){ return localStorage.getItem(AUTH_TOKEN_KEY); }
function getUserEmail(){ return localStorage.getItem(AUTH_EMAIL_KEY) || ''; }

function setAuth(token, email){
  localStorage.setItem(AUTH_TOKEN_KEY, token);
  localStorage.setItem(AUTH_EMAIL_KEY, email || '');
}

function clearAuth(){
  localStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.removeItem(AUTH_EMAIL_KEY);
}

/* Call at the top of every protected page. Redirects to login.html if
   there's no token — before any fetch fires, so the page never flashes
   real data then yanks it away. */
function requireAuth(){
  if (!getToken()){
    window.location.href = 'login.html';
    return false;
  }
  return true;
}

/* Drop-in replacement for fetch() that attaches the auth header and
   bounces to login.html on a 401 (expired/invalid token) instead of
   silently showing an empty dashboard. */
async function authFetch(url, options = {}){
  const headers = Object.assign({}, options.headers || {}, {
    Authorization: 'Bearer ' + getToken(),
  });
  const res = await fetch(url, Object.assign({}, options, { headers }));
  if (res.status === 401){
    clearAuth();
    window.location.href = 'login.html';
    throw new Error('Session expired');
  }
  return res;
}

function logout(){
  clearAuth();
  window.location.href = 'login.html';
}

/* Renders the "signed in as..." + logout chip into the taskbar's
   .task-right slot, right before the clock — same chip on every page. */
/* ---------- Desktop chrome ----------
   The "classic desktop" backdrop every page sits on: rolling-hills
   wallpaper, soft translucent clouds built from overlapping circles
   (a flat rounded rectangle reads as a "blob," not a cloud — several
   overlapping circles with a shared soft shadow is what actually looks
   like one), a small drifting flock of birds, clickable folder icons
   for quick navigation, and a taskbar Start menu + search box. Injected
   once from here rather than duplicated in every page's <style> block,
   so all six pages stay visually consistent by construction. */

const DESKTOP_PAGES = [
  { href: 'index.html',     icon: '📤', label: 'UPLOAD' },
  { href: 'dashboard.html', icon: '📊', label: 'DASHBOARD' },
  { href: 'wrapped.html',   icon: '🎁', label: 'WRAPPED' },
  { href: 'insights.html',  icon: '💡', label: 'INSIGHTS' },
  { href: 'summary.html',   icon: '🗓', label: 'SUMMARY' },
];

function _injectDesktopStyles(){
  const style = document.createElement('style');
  style.textContent = `
    .fs-wallpaper{ position:fixed; inset:0; z-index:-5; }
    .fs-wallpaper svg{ width:100%; height:100%; display:block; }

    .fs-cloud{ position:fixed; z-index:-4; animation:fsCloudDrift linear infinite; opacity:.88;
      filter:drop-shadow(0 6px 10px rgba(10,40,90,.12)); }
    @keyframes fsCloudDrift{ from{ transform:translateX(-22vw);} to{ transform:translateX(122vw);} }

    .fs-bird{ position:fixed; z-index:-4; animation:fsBirdDrift linear infinite; opacity:.55; }
    .fs-bird svg{ display:block; animation:fsBirdFlap 1.1s ease-in-out infinite; }
    @keyframes fsBirdDrift{
      0%{ transform:translate(-8vw, 0); }
      50%{ transform:translate(55vw, -3.5vh); }
      100%{ transform:translate(118vw, 1vh); }
    }
    @keyframes fsBirdFlap{ 0%,100%{ transform:scaleY(1);} 50%{ transform:scaleY(.55);} }

    .fs-desktop-icons{ position:fixed; top:18px; left:14px; z-index:-1; display:flex; flex-direction:column; gap:22px; }
    .fs-desktop-icon{ display:flex; flex-direction:column; align-items:center; gap:5px; width:64px; cursor:pointer;
      text-decoration:none; transition:transform .12s ease; }
    .fs-desktop-icon:hover{ transform:translateY(-3px) scale(1.04); }
    .fs-desktop-icon .fs-icon-glyph{ font-size:28px; filter:drop-shadow(0 3px 5px rgba(10,25,50,.35)); }
    .fs-desktop-icon .fs-icon-label{ font-family:var(--pixel,'Press Start 2P',monospace); font-size:5.5px; color:#fff;
      text-align:center; line-height:1.5; text-shadow:0 1px 3px rgba(0,0,0,.55), 0 0 2px rgba(0,0,0,.4); }
    @media (max-width:720px){ .fs-desktop-icons{ display:none; } }

    .fs-search-wrap{ position:relative; }
    .fs-search-input{ font-family:var(--pixel,'Press Start 2P',monospace); font-size:6px; color:#fff;
      background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.25); border-radius:6px;
      padding:8px 10px; width:120px; transition:width .15s ease; }
    .fs-search-input::placeholder{ color:rgba(255,255,255,.6); }
    .fs-search-input:focus{ outline:none; width:180px; background:rgba(255,255,255,.22); }

    .fs-start-menu{ position:fixed; bottom:50px; left:8px; z-index:1001; background:var(--chrome,#F2F5F9);
      border-radius:10px; overflow:hidden; width:210px; box-shadow:0 16px 40px rgba(10,25,50,.35), 0 2px 0 rgba(255,255,255,.6) inset;
      display:none; }
    .fs-start-menu.open{ display:block; }
    .fs-start-menu-head{ background:linear-gradient(180deg,var(--blue,#1E56C7),var(--blue-dark,#0B2C63));
      padding:10px 12px; font-family:var(--pixel,'Press Start 2P',monospace); font-size:7px; color:#fff; }
    .fs-start-menu a{ display:flex; align-items:center; gap:10px; padding:10px 12px; font-family:var(--pixel,'Press Start 2P',monospace);
      font-size:6px; color:var(--ink,#0B1526); text-decoration:none; border-bottom:1px solid var(--border,#D6DEE8); }
    .fs-start-menu a:hover{ background:#EEF3FB; }
    .fs-start-menu .fs-logout-row{ display:flex; align-items:center; gap:10px; padding:10px 12px; font-family:var(--pixel,'Press Start 2P',monospace);
      font-size:6px; color:var(--red,#C23B3B); cursor:pointer; }
    .fs-start-menu .fs-logout-row:hover{ background:#FBEAEA; }
  `;
  document.head.appendChild(style);
}

function _wallpaperSVG(){
  // Two layered hill curves (darker behind, lighter in front) for depth,
  // a soft sun, under a sky gradient — the classic "green hills, blue
  // sky, white clouds" desktop look, built as one static vector scene.
  return `
    <svg viewBox="0 0 1600 900" preserveAspectRatio="xMidYMax slice" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="fsSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#2F6FE0"/>
          <stop offset="55%" stop-color="#8FC2F2"/>
          <stop offset="100%" stop-color="#BFE0F7"/>
        </linearGradient>
        <linearGradient id="fsHillBack" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#5FBE8C"/>
          <stop offset="100%" stop-color="#2C9A5E"/>
        </linearGradient>
        <linearGradient id="fsHillFront" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#7FD9A8"/>
          <stop offset="100%" stop-color="#1F8A4F"/>
        </linearGradient>
      </defs>
      <rect width="1600" height="900" fill="url(#fsSky)"/>
      <circle cx="1340" cy="130" r="52" fill="#EAF4FF" opacity=".9"/>
      <circle cx="1340" cy="130" r="80" fill="#DCEBFF" opacity=".35"/>
      <path d="M0,620 C220,560 380,660 620,600 C860,540 1000,620 1220,580 C1380,552 1500,600 1600,580 L1600,900 L0,900 Z" fill="url(#fsHillBack)"/>
      <path d="M0,720 C260,660 460,750 720,690 C980,630 1180,720 1420,670 C1500,655 1560,670 1600,665 L1600,900 L0,900 Z" fill="url(#fsHillFront)"/>
    </svg>`;
}

function _cloudSVG(w, opacity){
  const h = w * 0.42;
  return `<svg width="${w}" height="${h}" viewBox="0 0 120 50" opacity="${opacity}">
    <ellipse cx="30" cy="34" rx="26" ry="15" fill="#fff"/>
    <ellipse cx="55" cy="24" rx="30" ry="20" fill="#fff"/>
    <ellipse cx="85" cy="32" rx="24" ry="16" fill="#fff"/>
    <ellipse cx="60" cy="38" rx="42" ry="12" fill="#fff"/>
  </svg>`;
}

function _birdSVG(size, tone){
  return `<svg width="${size}" height="${size*0.55}" viewBox="0 0 22 12">
    <path d="M0 6 Q5 0 11 6 Q17 0 22 6" stroke="${tone}" stroke-width="2" fill="none" stroke-linecap="round"/>
  </svg>`;
}

function mountDesktopChrome(){
  if (document.querySelector('.fs-wallpaper')) return;  // don't double-inject on hot navigation edge cases
  _injectDesktopStyles();

  const wallpaper = document.createElement('div');
  wallpaper.className = 'fs-wallpaper';
  wallpaper.innerHTML = _wallpaperSVG();
  document.body.prepend(wallpaper);

  const cloudSpecs = [
    { w: 180, top: '8%',  dur: 46, delay: 0,  op: .9 },
    { w: 120, top: '16%', dur: 60, delay: 14, op: .8 },
    { w: 150, top: '5%',  dur: 52, delay: 26, op: .85 },
    { w: 100, top: '22%', dur: 68, delay: 6,  op: .75 },
  ];
  cloudSpecs.forEach(c => {
    const el = document.createElement('div');
    el.className = 'fs-cloud';
    el.style.cssText = `top:${c.top}; animation-duration:${c.dur}s; animation-delay:-${c.delay}s;`;
    el.innerHTML = _cloudSVG(c.w, c.op);
    document.body.prepend(el);
  });

  const birdSpecs = [
    { size: 22, top: '18%', dur: 22, delay: 0,  tone: 'rgba(11,21,38,.55)' },
    { size: 15, top: '24%', dur: 18, delay: 7,  tone: 'rgba(11,21,38,.4)' },
    { size: 18, top: '13%', dur: 26, delay: 13, tone: 'rgba(11,21,38,.45)' },
  ];
  birdSpecs.forEach(b => {
    const el = document.createElement('div');
    el.className = 'fs-bird';
    el.style.cssText = `top:${b.top}; animation-duration:${b.dur}s; animation-delay:-${b.delay}s;`;
    el.innerHTML = _birdSVG(b.size, b.tone);
    document.body.prepend(el);
  });
}

function mountDesktopIcons(){
  if (!document.querySelector('.taskbar')) return;  // login page etc. — no desktop nav needed
  if (document.querySelector('.fs-desktop-icons')) return;

  const wrap = document.createElement('div');
  wrap.className = 'fs-desktop-icons';
  const currentPage = location.pathname.split('/').pop() || 'index.html';
  wrap.innerHTML = DESKTOP_PAGES.map((p, i) => `
    <a class="fs-desktop-icon" href="${p.href}" style="transform:rotate(${i % 2 === 0 ? '-1.5deg' : '1.5deg'});">
      <span class="fs-icon-glyph">🗂️</span>
      <span class="fs-icon-label">${p.label}${p.href === currentPage ? ' •' : ''}</span>
    </a>
  `).join('');
  document.body.appendChild(wrap);
}

function mountStartMenuAndSearch(){
  const taskbar = document.querySelector('.taskbar');
  const startBtn = document.querySelector('.taskbar .start');
  if (!taskbar || !startBtn || document.querySelector('.fs-start-menu')) return;

  const menu = document.createElement('div');
  menu.className = 'fs-start-menu';
  menu.innerHTML = `
    <div class="fs-start-menu-head">💰 FINSAGE</div>
    ${DESKTOP_PAGES.map(p => `<a href="${p.href}">${p.icon} ${p.label}</a>`).join('')}
    <div class="fs-logout-row" id="fsStartLogout">🚪 LOG OUT</div>
  `;
  document.body.appendChild(menu);

  startBtn.style.cursor = 'pointer';
  startBtn.addEventListener('click', e => {
    e.stopPropagation();
    menu.classList.toggle('open');
  });
  document.addEventListener('click', e => {
    if (!e.target.closest('.fs-start-menu') && !e.target.closest('.taskbar .start')) menu.classList.remove('open');
  });
  const logoutRow = menu.querySelector('#fsStartLogout');
  if (logoutRow) logoutRow.addEventListener('click', logout);

  // Search box: quick keyword -> page jump, dropped into the taskbar
  // right before the account/logout chip.
  const taskRight = document.querySelector('.task-right');
  if (taskRight && !document.querySelector('.fs-search-input')){
    const searchWrap = document.createElement('div');
    searchWrap.className = 'fs-search-wrap';
    searchWrap.innerHTML = `<input class="fs-search-input" placeholder="🔎 GO TO..." />`;
    taskRight.insertBefore(searchWrap, taskRight.firstChild);

    const input = searchWrap.querySelector('input');
    input.addEventListener('keydown', e => {
      if (e.key !== 'Enter') return;
      const q = input.value.trim().toLowerCase();
      const match = DESKTOP_PAGES.find(p => p.label.toLowerCase().includes(q) || p.href.toLowerCase().includes(q));
      if (match) window.location.href = match.href;
    });
  }
}

function mountAccountChip(){
  const right = document.querySelector('.task-right');
  if (!right || !getToken()) return;
  const chip = document.createElement('span');
  chip.className = 'task-chip clickable';
  chip.style.cssText = 'font-size:6.5px;';
  chip.title = getUserEmail();
  chip.textContent = '👤 ' + (getUserEmail().split('@')[0] || 'ACCOUNT').toUpperCase() + ' · LOG OUT';
  chip.onclick = logout;
  right.insertBefore(chip, right.firstChild);
}

/* ---------- Modal (replaces window.alert/confirm) ----------
   Native browser dialogs ("localhost:3000 says...") look completely out
   of place against the retro chrome/pixel UI. This is a self-contained
   modal — injects its own styles and DOM on first use, relies only on
   the CSS custom properties every page already defines in its own
   :root (--blue-dark, --ink, --border, etc.) so it automatically matches
   whichever page it's used from without needing a shared stylesheet link. */

let _modalStylesInjected = false;
function _injectModalStyles(){
  if (_modalStylesInjected) return;
  _modalStylesInjected = true;
  const style = document.createElement('style');
  style.textContent = `
    .fs-modal-overlay{ position:fixed; inset:0; background:rgba(11,21,38,.55); z-index:999;
      display:flex; align-items:center; justify-content:center; padding:20px;
      opacity:0; transition:opacity .12s ease; }
    .fs-modal-overlay.show{ opacity:1; }
    .fs-modal{ background:var(--chrome,#F2F5F9); border-radius:12px; width:100%; max-width:440px;
      overflow:hidden; box-shadow:0 24px 60px rgba(10,25,50,.35), 0 2px 0 rgba(255,255,255,.6) inset;
      transform:translateY(8px) scale(.98); transition:transform .12s ease; }
    .fs-modal-overlay.show .fs-modal{ transform:translateY(0) scale(1); }
    .fs-modal-titlebar{ background:linear-gradient(180deg,var(--blue,#1E56C7),var(--blue-dark,#0B2C63));
      padding:10px 14px; display:flex; align-items:center; gap:9px; }
    .fs-modal-titlebar span{ font-family:var(--pixel),monospace; font-size:8px; color:#fff; }
    .fs-modal-body{ padding:20px 22px; font-family:var(--body),sans-serif; font-size:13.5px;
      color:var(--ink,#0B1526); line-height:1.6; max-height:52vh; overflow-y:auto; }
    .fs-modal-body ul{ margin:10px 0; padding-left:0; list-style:none; }
    .fs-modal-body li{ padding:6px 0; border-bottom:1px dashed var(--border,#D6DEE8); font-size:12.5px; }
    .fs-modal-body li:last-child{ border-bottom:none; }
    .fs-modal-body .fs-sim{ color:var(--ink-soft,#4E5D71); font-size:11px; }
    .fs-modal-actions{ display:flex; gap:10px; padding:14px 22px 20px; }
    .fs-modal-btn{ font-family:var(--pixel),monospace; font-size:7px; padding:11px 16px; border-radius:8px;
      border:none; cursor:pointer; transition:transform .08s, box-shadow .08s; flex:1; text-align:center; }
    .fs-modal-btn.primary{ background:linear-gradient(180deg,var(--green,#1E9E5A),var(--green-dark,#146B3E));
      color:#fff; box-shadow:0 4px 0 #0E4E2C; }
    .fs-modal-btn.primary:hover{ transform:translateY(-1px); box-shadow:0 5px 0 #0E4E2C; }
    .fs-modal-btn.primary:active{ transform:translateY(2px); box-shadow:0 2px 0 #0E4E2C; }
    .fs-modal-btn.ghost{ background:#fff; color:var(--ink-soft,#4E5D71); border:1px solid var(--border,#D6DEE8);
      box-shadow:0 3px 0 var(--border,#D6DEE8); }
    .fs-modal-btn.ghost:hover{ background:#F7F9FC; }
    .fs-modal-btn.ghost:active{ transform:translateY(2px); box-shadow:0 1px 0 var(--border,#D6DEE8); }
    .fs-modal-btn.danger{ background:linear-gradient(180deg,#D9534F,#A83630); color:#fff; box-shadow:0 4px 0 #7A251F; }
    .fs-modal-btn.danger:hover{ transform:translateY(-1px); box-shadow:0 5px 0 #7A251F; }
    .fs-modal-btn.danger:active{ transform:translateY(2px); box-shadow:0 2px 0 #7A251F; }
  `;
  document.head.appendChild(style);
}

/* showConfirm(title, bodyHtml, {okText, cancelText, danger}) -> Promise<boolean>
   bodyHtml is trusted content built by our own code (never raw user/API
   text without escaping) — same assumption the old confirm()/alert()
   calls already made. */
function showConfirm(title, bodyHtml, opts = {}){
  _injectModalStyles();
  const { okText = 'OK', cancelText = 'CANCEL', danger = false } = opts;

  return new Promise(resolve => {
    const overlay = document.createElement('div');
    overlay.className = 'fs-modal-overlay';
    overlay.innerHTML = `
      <div class="fs-modal">
        <div class="fs-modal-titlebar"><span>${title}</span></div>
        <div class="fs-modal-body">${bodyHtml}</div>
        <div class="fs-modal-actions">
          ${cancelText ? `<button class="fs-modal-btn ghost" data-choice="cancel">${cancelText}</button>` : ''}
          <button class="fs-modal-btn ${danger ? 'danger' : 'primary'}" data-choice="ok">${okText}</button>
        </div>
      </div>`;
    document.body.appendChild(overlay);
    requestAnimationFrame(() => overlay.classList.add('show'));

    function close(result){
      overlay.classList.remove('show');
      setTimeout(() => overlay.remove(), 120);
      resolve(result);
    }
    overlay.addEventListener('click', e => {
      if (e.target === overlay) close(!cancelText);   // clicking the backdrop on a single-button modal just dismisses it
      const choice = e.target.closest('[data-choice]');
      if (choice) close(choice.dataset.choice === 'ok');
    });
  });
}

/* showAlert(title, bodyHtml) -> Promise<void> — single-button variant for errors/notices. */
function showAlert(title, bodyHtml, opts = {}){
  return showConfirm(title, bodyHtml, { okText: opts.okText || 'GOT IT', cancelText: '', danger: opts.danger })
    .then(() => {});
}

document.addEventListener('DOMContentLoaded', () => {
  startClock();
  mountAccountChip();
  mountDesktopChrome();
  mountDesktopIcons();
  mountStartMenuAndSearch();
});
=======
document.addEventListener('DOMContentLoaded', startClock);
>>>>>>> d48cc5a63c447820e469ac70b1a9fb6e7c1f8895
