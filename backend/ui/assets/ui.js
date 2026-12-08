/* =====================================================================
   ui.js —— 校园办事通 · Mist 前端公共层（v4，全量重写）
   ---------------------------------------------------------------------
   只做四件事：
     1) 顶栏 / 移动端 Dock 的渲染与身份展示
     2) 统一的 fetch 封装（JSON、401 跳登录、错误上抛）
     3) 常用格式化与状态徽标
     4) 弹层基础件：Toast / Confirm / Drawer / Sheet
   不依赖任何第三方库。
   ===================================================================== */
(function () {
  'use strict';

  const THEME_KEY = 'mist-theme';
  const THEME_ORDER = ['auto', 'light', 'dark'];

  /* ---------------- 图标 ---------------- */
  const P = {
    home: '<path d="M3 10.7 12 3l9 7.7V21a1 1 0 0 1-1 1h-5.2v-6.6H9.2V22H4a1 1 0 0 1-1-1z"/>',
    chat: '<path d="M21 11.6a8 8 0 0 1-8 8H8l-4 2.6v-3.9A8 8 0 1 1 21 11.6z"/><path d="M8.5 11.5h7M8.5 8.5h4.5"/>',
    wrench: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.8 2.8-2.2-2.2z"/>',
    ticket: '<path d="M4 7h16v3.2a1.8 1.8 0 0 0 0 3.6V17H4v-3.2a1.8 1.8 0 0 0 0-3.6z"/><path d="M9 7v10" stroke-dasharray="2 3"/>',
    scale: '<path d="M12 3v18M5 7h14"/><path d="m7.5 7-3 6h6zM16.5 7l3 6h-6z"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v18H6.5A2.5 2.5 0 0 0 4 23.5z"/><path d="M4 5.5v15"/>',
    activity: '<path d="M3 12h4l2.2-6.5L13.4 19l2.3-7H21"/>',
    user: '<circle cx="12" cy="8" r="3.6"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    moon: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
    auto: '<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17a8.5 8.5 0 0 0 0-17z" fill="currentColor" stroke="none"/>',
    search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    close: '<path d="m6 6 12 12M18 6 6 18"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    alert: '<path d="M12 3 2.8 20h18.4z"/><path d="M12 9v5M12 17.2v.1"/>',
    clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><circle cx="8.5" cy="9" r="1.6"/><path d="m4.5 17 5-5 4 4 2.5-2.5 4 4"/>',
    arrow: '<path d="M5 12h14M14 7l5 5-5 5"/>',
    logout: '<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4"/><path d="M10 8l-4 4 4 4M6 12h9"/>',
    more: '<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',
    refresh: '<path d="M20 11a8 8 0 1 0-1.8 6.7"/><path d="M20 5v6h-6"/>',
    file: '<path d="M6 3h7l5 5v13H6z"/><path d="M13 3v5h5"/>',
    send: '<path d="M4 12 20 4l-3 16-5.5-5z"/><path d="m11.5 15 8.5-11"/>',
    chevron: '<path d="m9 5 7 7-7 7"/>',
    shield: '<path d="M12 3 4.5 6v5.5c0 4.5 3.2 7.7 7.5 9.5 4.3-1.8 7.5-5 7.5-9.5V6z"/><path d="m9 12 2 2 4-4"/>'
  };

  function icon(name, cls) {
    const d = P[name] || P.home;
    return '<svg class="icon ' + (cls || '') + '" viewBox="0 0 24 24" fill="none" ' +
      'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" ' +
      'stroke-linejoin="round" aria-hidden="true">' + d + '</svg>';
  }

  /* ---------------- 基础工具 ---------------- */
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.prototype.slice.call((root || document).querySelectorAll(sel));

  function esc(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/[&<>"']/g, function (c) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
      });
  }

  function num(value, digits) {
    const n = Number(value);
    if (!isFinite(n)) return '—';
    const d = digits === undefined ? 0 : digits;
    return n.toLocaleString('zh-CN', { minimumFractionDigits: d, maximumFractionDigits: d });
  }

  function pct(value, digits) {
    const n = Number(value);
    if (!isFinite(n)) return '—';
    return n.toFixed(digits === undefined ? 1 : digits) + '%';
  }

  function parseTime(text) {
    if (!text) return null;
    const d = new Date(String(text).replace(' ', 'T'));
    return isNaN(d.getTime()) ? null : d;
  }

  function fmtTime(text) {
    const d = parseTime(text);
    if (!d) return text || '—';
    const now = new Date();
    const sameDay = d.getFullYear() === now.getFullYear() &&
      d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
    const hh = String(d.getHours()).padStart(2, '0');
    const mm = String(d.getMinutes()).padStart(2, '0');
    if (sameDay) return hh + ':' + mm;
    return (d.getMonth() + 1) + '-' + String(d.getDate()).padStart(2, '0') + ' ' + hh + ':' + mm;
  }

  function fmtDate(text) {
    const d = parseTime(text);
    if (!d) return text || '—';
    return d.getFullYear() + '-' +
      String(d.getMonth() + 1).padStart(2, '0') + '-' +
      String(d.getDate()).padStart(2, '0');
  }

  function initials(name) {
    const s = String(name || '?').trim();
    return s ? s.slice(0, 1) : '?';
  }

  function greeting() {
    const h = new Date().getHours();
    if (h < 6) return '夜深了';
    if (h < 11) return '早上好';
    if (h < 14) return '中午好';
    if (h < 18) return '下午好';
    return '晚上好';
  }

  /* ---------------- 状态与语义 ---------------- */
  const BRANCH = {
    greeting: '开场白', knowledge: '知识库', tool: '办事', vision_ok: '拍照受理',
    ask_confirm: '待确认', ask_more: '待补充', decision: '资格判定',
    blocked: '安全拦截', fallback: '转人工'
  };

  function branchLabel(b) { return BRANCH[b] || b || '—'; }

  function statusBadge(status) {
    const map = {
      '已受理': 'info', '派单中': 'warn', '已完工': 'ok', '已取消': 'plain'
    };
    return '<span class="badge ' + (map[status] || 'plain') + '">' + esc(status || '未知') + '</span>';
  }

  function urgencyBadge(urgency) {
    return urgency === '紧急'
      ? '<span class="badge bad">紧急</span>'
      : '<span class="badge plain">' + esc(urgency || '一般') + '</span>';
  }

  function sourceBadge(source) {
    return source === 'photo'
      ? '<span class="badge info">拍照</span>'
      : '<span class="badge plain">文字</span>';
  }

  function condText(cond, labels) {
    if (!cond) return '';
    if (typeof cond.desc === 'string' && cond.desc.trim()) return cond.desc.trim();
    const op = { '>=': '≥', '<=': '≤', '==': '=', '!=': '≠', '>': '>', '<': '<' }[cond.op] || cond.op || '';
    const field = (labels && labels[cond.field]) || cond.field || '';
    return field + ' ' + op + ' ' + (cond.value === undefined ? '' : cond.value);
  }

  /* ---------------- 接口 ---------------- */
  function redirectLogin() {
    const next = location.pathname + location.search;
    location.replace('/login.html?next=' + encodeURIComponent(next));
  }

  async function api(path, options) {
    const opts = Object.assign({ credentials: 'same-origin' }, options || {});
    const res = await fetch(path, opts);
    const ct = res.headers.get('content-type') || '';
    let data = null;
    if (ct.indexOf('application/json') >= 0) {
      try { data = await res.json(); } catch (e) { data = null; }
    }
    if (res.status === 401) {
      redirectLogin();
      throw new Error('登录已过期');
    }
    if (!res.ok) {
      const err = new Error((data && data.error) || ('请求失败（' + res.status + '）'));
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  function post(path, body) {
    return api(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {})
    });
  }

  /* ---------------- 主题 ---------------- */
  function themeMode() {
    try { return localStorage.getItem(THEME_KEY) || 'auto'; } catch (e) { return 'auto'; }
  }

  function resolveTheme(mode) {
    if (mode === 'light' || mode === 'dark') return mode;
    try {
      return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    } catch (e) { return 'light'; }
  }

  function paintTheme() {
    const mode = themeMode();
    document.documentElement.setAttribute('data-theme', resolveTheme(mode));
    $$('[data-theme-btn]').forEach(function (btn) {
      const name = mode === 'auto' ? 'auto' : mode === 'light' ? 'sun' : 'moon';
      const label = mode === 'auto' ? '跟随系统' : mode === 'light' ? '浅色' : '深色';
      btn.innerHTML = icon(name);
      btn.title = '外观：' + label + '（点击切换）';
      btn.setAttribute('aria-label', '外观：' + label);
    });
  }

  function cycleTheme() {
    const i = THEME_ORDER.indexOf(themeMode());
    const next = THEME_ORDER[(i + 1) % THEME_ORDER.length];
    try { localStorage.setItem(THEME_KEY, next); } catch (e) { /* 隐私模式忽略 */ }
    paintTheme();
  }

  function bootTheme() {
    paintTheme();
    $$('[data-theme-btn]').forEach(function (btn) {
      btn.addEventListener('click', cycleTheme);
    });
    try {
      window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () {
        if (themeMode() === 'auto') paintTheme();
      });
    } catch (e) { /* 旧浏览器忽略 */ }
  }

  /* ---------------- 顶栏 / Dock ---------------- */
  const NAV = [
    { href: '/', page: 'index', label: '总览', icon: 'home' },
    { href: '/chat.html', page: 'chat', label: '问一问', icon: 'chat' },
    { href: '/repair.html', page: 'repair', label: '报修', icon: 'wrench' },
    { href: '/tickets.html', page: 'tickets', label: '工单', icon: 'ticket' },
    { href: '/decide.html', page: 'decide', label: '资格判定', icon: 'scale' },
    { href: '/kb.html', page: 'kb', label: '知识库', icon: 'book' },
    { href: '/ops.html', page: 'ops', label: '观测', icon: 'activity', admin: true }
  ];

  function brandMark() {
    return '<svg viewBox="0 0 40 40" fill="none" aria-hidden="true">' +
      '<rect x="4" y="4" width="32" height="32" rx="10" fill="rgba(255,255,255,.14)"/>' +
      '<path d="M10 21h6.2l2.6-7 4.2 13 2.4-6H30" stroke="#fff" stroke-width="2.4" ' +
      'stroke-linecap="round" stroke-linejoin="round"/></svg>';
  }

  function renderTopbar(user, page) {
    const bar = $('#topbar');
    if (!bar) return;
    const links = NAV.filter(function (n) { return !n.admin || user.role === '管理员'; })
      .map(function (n) {
        return '<a class="navlink' + (n.page === page ? ' on' : '') + '" href="' + n.href + '">' +
          icon(n.icon) + '<span>' + n.label + '</span></a>';
      }).join('');
    bar.className = 'topbar';
    bar.innerHTML =
      '<div class="topbar-inner glass">' +
        '<a class="brand" href="/" aria-label="校园办事通首页">' +
          '<span class="brand-mark">' + brandMark() + '</span>' +
          '<span><span class="brand-name">校园办事通</span>' +
          '<span class="brand-sub">CAMPUS DESK</span></span>' +
        '</a>' +
        '<nav class="navlinks" aria-label="主导航">' + links + '</nav>' +
        '<div class="top-actions">' +
          '<button class="iconbtn" type="button" data-theme-btn aria-label="切换外观"></button>' +
          '<span class="who" title="' + esc(user.name + ' · ' + user.role) + '">' +
            '<span class="avatar">' + esc(initials(user.name)) + '</span>' +
            '<span><span class="who-name">' + esc(user.name) + '</span>' +
            '<span class="who-role">' + esc(user.role) + '</span></span>' +
          '</span>' +
          '<button class="iconbtn" id="logoutBtn" type="button" title="退出登录" aria-label="退出登录">' +
            icon('logout') + '</button>' +
        '</div>' +
      '</div>';
    $('#logoutBtn').addEventListener('click', logout);
  }

  function renderDock(user, page) {
    const dock = $('#dock');
    if (!dock) return;
    const primary = ['index', 'chat', 'repair', 'tickets'];
    const items = primary.map(function (p) {
      const n = NAV.filter(function (x) { return x.page === p; })[0];
      return '<a class="dock-item' + (page === n.page ? ' on' : '') + '" href="' + n.href + '">' +
        icon(n.icon) + '<span>' + n.label + '</span></a>';
    }).join('');
    dock.className = 'dock';
    dock.innerHTML = '<div class="dock-inner glass">' + items +
      '<button class="dock-item" type="button" id="dockMore">' + icon('more') +
      '<span>更多</span></button></div>';
    $('#dockMore').addEventListener('click', function () {
      const extra = ['decide', 'kb'].concat(user.role === '管理员' ? ['ops'] : [])
        .map(function (p) {
          const n = NAV.filter(function (x) { return x.page === p; })[0];
          return '<a class="row clickable" href="' + n.href + '">' +
            '<span class="row-main"><span class="row-title">' + icon(n.icon, 'lg') + ' ' +
            n.label + '</span></span>' + icon('chevron') + '</a>';
        }).join('');
      openSheet('<div class="stack-sm">' + extra +
        '<button class="row clickable" type="button" id="sheetLogout">' +
        '<span class="row-main"><span class="row-title">' + icon('logout', 'lg') +
        ' 退出登录</span></span></button></div>');
      $('#sheetLogout').addEventListener('click', logout);
    });
  }

  async function logout() {
    const ok = await confirmDialog({
      title: '退出登录？', body: '退出后需要重新输入账号和密码。',
      okText: '退出', danger: true
    });
    if (!ok) return;
    try { await post('/api/logout', {}); } catch (e) { /* 忽略 */ }
    location.replace('/login.html');
  }

  async function boot(page) {
    bootTheme();
    const data = await api('/api/me');
    const user = data && data.user;
    if (!user) { redirectLogin(); return null; }
    renderTopbar(user, page);
    renderDock(user, page);
    bootTheme();
    document.body.setAttribute('data-ready', '1');
    return user;
  }

  /* ---------------- Toast ---------------- */
  function toast(message, kind) {
    let host = $('#toastHost');
    if (!host) {
      host = document.createElement('div');
      host.id = 'toastHost';
      host.className = 'toast-host';
      document.body.appendChild(host);
    }
    const el = document.createElement('div');
    el.className = 'toast ' + (kind || '');
    el.setAttribute('role', 'status');
    el.textContent = message;
    host.appendChild(el);
    setTimeout(function () {
      el.style.opacity = '0';
      el.style.transform = 'translateY(6px)';
      el.style.transition = 'opacity .2s ease, transform .2s ease';
      setTimeout(function () { el.remove(); }, 220);
    }, 3200);
  }

  /* ---------------- 弹层基础 ---------------- */
  function withScrim(node, onClose) {
    const scrim = document.createElement('div');
    scrim.className = 'scrim';
    document.body.appendChild(scrim);
    document.body.appendChild(node);
    requestAnimationFrame(function () {
      scrim.classList.add('show');
      node.classList.add('show');
    });
    function close() {
      scrim.classList.remove('show');
      node.classList.remove('show');
      setTimeout(function () { scrim.remove(); node.remove(); }, 240);
      document.removeEventListener('keydown', onKey);
      if (onClose) onClose();
    }
    function onKey(e) { if (e.key === 'Escape') close(); }
    document.addEventListener('keydown', onKey);
    scrim.addEventListener('click', close);
    return close;
  }

  function openDrawer(title, bodyHtml) {
    const node = document.createElement('aside');
    node.className = 'drawer glass';
    node.innerHTML =
      '<div class="drawer-head"><h2>' +
      esc(title) + '</h2><button class="iconbtn" type="button" aria-label="关闭">' +
      icon('close') + '</button></div><div class="drawer-body">' + bodyHtml + '</div>';
    const close = withScrim(node);
    node.querySelector('.iconbtn').addEventListener('click', close);
    node.addEventListener('click', function (e) {
      if (e.target.closest('[data-drawer-close]')) close();
    });
    return { node: node, close: close };
  }

  function openSheet(html) {
    const node = document.createElement('div');
    node.className = 'sheet glass';
    node.innerHTML = html;
    return withScrim(node);
  }

  function confirmDialog(opts) {
    const o = Object.assign({
      title: '确认操作', body: '', okText: '确认', cancelText: '取消',
      danger: false, input: null
    }, opts || {});
    return new Promise(function (resolve) {
      const wrap = document.createElement('div');
      wrap.className = 'dialog-wrap';
      wrap.innerHTML =
        '<form class="dialog" role="dialog" aria-modal="true">' +
          '<h3>' + esc(o.title) + '</h3>' +
          (o.body ? '<p>' + esc(o.body) + '</p>' : '') +
          (o.input ? '<div class="field"><label>' + esc(o.input.label || '备注') +
            '</label><input type="text" name="note" maxlength="' + (o.input.max || 200) +
            '" placeholder="' + esc(o.input.placeholder || '') + '"></div>' : '') +
          '<div class="dialog-actions">' +
            '<button class="btn" type="button" data-cancel>' + esc(o.cancelText) + '</button>' +
            '<button class="btn ' + (o.danger ? 'danger' : 'primary') + '" type="submit">' +
            esc(o.okText) + '</button>' +
          '</div>' +
        '</form>';
      document.body.appendChild(wrap);
      const form = wrap.querySelector('form');
      const input = wrap.querySelector('input[name="note"]');
      if (input) input.focus(); else form.querySelector('[type="submit"]').focus();
      function done(value) {
        document.removeEventListener('keydown', onKey);
        wrap.remove();
        resolve(value);
      }
      function onKey(e) { if (e.key === 'Escape') done(o.input ? null : false); }
      document.addEventListener('keydown', onKey);
      wrap.addEventListener('click', function (e) { if (e.target === wrap) done(o.input ? null : false); });
      wrap.querySelector('[data-cancel]').addEventListener('click', function () {
        done(o.input ? null : false);
      });
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        done(o.input ? (input.value.trim()) : true);
      });
    });
  }

  /* ---------------- 骨架与空态 ---------------- */
  function skeleton(target, lines) {
    const el = typeof target === 'string' ? $(target) : target;
    if (!el) return;
    let html = '';
    for (let i = 0; i < (lines || 4); i++) {
      html += '<div class="skel skel-line" style="width:' + (i === (lines || 4) - 1 ? 58 : 92) + '%"></div>';
    }
    el.innerHTML = html;
  }

  function empty(title, sub) {
    return '<div class="empty"><strong>' + esc(title) + '</strong>' + esc(sub || '') + '</div>';
  }

  function errorText(err) {
    return (err && err.message) ? err.message : '操作失败，请稍后重试';
  }

  /* ---------------- 对外 ---------------- */
  window.Mist = {
    $: $, $$: $$, esc: esc, num: num, pct: pct,
    fmtTime: fmtTime, fmtDate: fmtDate, initials: initials, greeting: greeting,
    branchLabel: branchLabel, statusBadge: statusBadge, urgencyBadge: urgencyBadge,
    sourceBadge: sourceBadge, condText: condText,
    api: api, post: post, boot: boot, logout: logout,
    toast: toast, confirm: confirmDialog, openDrawer: openDrawer, openSheet: openSheet,
    skeleton: skeleton, empty: empty, errorText: errorText,
    icon: icon, brandMark: brandMark, cycleTheme: cycleTheme, paintTheme: paintTheme
  };
})();
