/* =====================================================================
   ui.js —— 校园办事通 · LabWise 前端公共层
   ---------------------------------------------------------------------
   只做四件事：
     1) 外壳渲染：左侧导航 + 顶栏 + 移动端抽屉，以及身份展示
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
    home: '<rect x="4" y="4" width="6" height="6" rx="1.4"/><rect x="14" y="4" width="6" height="6" rx="1.4"/><rect x="4" y="14" width="6" height="6" rx="1.4"/><rect x="14" y="14" width="6" height="6" rx="1.4"/>',
    chat: '<path d="M6 4.5h12a2.5 2.5 0 0 1 2.5 2.5v8a2.5 2.5 0 0 1-2.5 2.5h-6.5l-5 3v-3H6A2.5 2.5 0 0 1 3.5 15V7A2.5 2.5 0 0 1 6 4.5z"/><path d="M8 9.5h8m-8 4h5"/>',
    wrench: '<path d="M20.4 8.5a4.7 4.7 0 0 1-6.7 4.3l-6.7 7a1.9 1.9 0 0 1-2.7-2.7l7-6.7a4.7 4.7 0 0 1 4.3-6.7l-2 2.1 1.8 2.8 2.8 1.8z"/>',
    ticket: '<rect x="6" y="5.5" width="12" height="15" rx="2"/><path d="M9.5 5.5v-1A1.5 1.5 0 0 1 11 3h2a1.5 1.5 0 0 1 1.5 1.5v1m-5 5h5m-5 4h5"/>',
    scale: '<rect x="4" y="5" width="16" height="14" rx="3"/><path d="M4 9h16m-11 5 2 2 4-4"/>',
    book: '<path d="M12 6.5C9.8 4.5 6.5 4.4 3.5 5.6v13C6.5 17.4 9.8 17.5 12 19.5c2.2-2 5.5-2.1 8.5-.9v-13c-3-1.2-6.3-1.1-8.5.9zm0 0v13"/>',
    activity: '<path d="M4 19.5h16M6.5 16v-3m5.5 3V9m5.5 7V5"/>',
    user: '<circle cx="12" cy="8" r="3.4"/><path d="M5 20a7 7 0 0 1 14 0"/>',
    sun: '<circle cx="12" cy="12" r="3.8"/><path d="M12 3v2m0 14v2M3 12h2m14 0h2M5.6 5.6 7 7m10 10 1.4 1.4m0-12.8L17 7M7 17l-1.4 1.4"/>',
    moon: '<path d="M19.7 14.6A8 8 0 0 1 9.4 4.3a8 8 0 1 0 10.3 10.3z"/>',
    auto: '<rect x="4" y="5" width="16" height="11" rx="2"/><path d="M8.5 20h7M12 16v4m-3-9.5h6"/>',
    search: '<circle cx="10.5" cy="10.5" r="5.8"/><path d="m15 15 5 5"/>',
    plus: '<path d="M12 5.5v13m-6.5-6.5h13"/>',
    close: '<path d="m6.5 6.5 11 11m0-11-11 11"/>',
    check: '<path d="m5.5 12 4 4 9-9"/>',
    alert: '<path d="m10.3 5.4-6.5 11A1.7 1.7 0 0 0 5.3 19h13.4a1.7 1.7 0 0 0 1.5-2.6l-6.5-11a2 2 0 0 0-3.4 0zM12 9v4m0 3h.01"/>',
    clock: '<circle cx="12" cy="12" r="8"/><path d="M12 7.5V12l3.5 2"/>',
    image: '<rect x="3.5" y="4.5" width="17" height="15" rx="3"/><circle cx="9" cy="9.5" r="1.3"/><path d="m4.5 17 4-4 3 3 3.5-4 4.5 5"/>',
    arrow: '<path d="M4.5 12h14m-5-5 5 5-5 5"/>',
    logout: '<path d="M10 4.5H6a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h4M9 12h11m-4-4 4 4-4 4"/>',
    more: '<circle cx="5.5" cy="12" r="1.45" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.45" fill="currentColor" stroke="none"/><circle cx="18.5" cy="12" r="1.45" fill="currentColor" stroke="none"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    refresh: '<path d="M19.5 5.5v5h-5m4.9-.1a7.6 7.6 0 1 0-1.6 7.1"/>',
    file: '<path d="M7 3.5h6l5 5V19a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 6 19V5a1.5 1.5 0 0 1 1-1.5zm5.5 0V9H18"/>',
    send: '<path d="m4 10.8 15.5-6.5-4.7 15.4-3.4-6.4L4 10.8zm7.4 2.5 6.5-7.1"/>',
    chevron: '<path d="m9.5 6 6 6-6 6"/>',
    shield: '<path d="m12 3.5 7 3v4.8c0 4.4-2.9 7.4-7 9.2-4.1-1.8-7-4.8-7-9.2V6.5zm-3 8.4 2 2 4-4"/>'
  };

  function icon(name, cls) {
    const d = P[name] || P.home;
    return '<svg class="icon ' + (cls || '') + '" viewBox="0 0 24 24" fill="none" ' +
      'stroke="currentColor" stroke-width="1.85" stroke-linecap="round" ' +
      'stroke-linejoin="round" aria-hidden="true" focusable="false">' + d + '</svg>';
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
    dialogue: '日常对话', blocked: '安全拦截', fallback: '转人工'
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

  /* ---------------- 外壳：侧栏 / 顶栏 / 抽屉 ---------------- */
  const NAV = [
    { href: '/', page: 'index', label: '总览', title: '总览', icon: 'home' },
    { href: '/chat.html', page: 'chat', label: '问一问', title: '问一问', icon: 'chat',
      roles: ['学生', '教师', '管理员'] },
    { href: '/repair.html', page: 'repair', label: '报修', title: '设施报修', icon: 'wrench',
      roles: ['学生', '教师', '管理员'] },
    { href: '/tickets.html', page: 'tickets', label: '工单', title: '工单中心', icon: 'ticket' },
    { href: '/decide.html', page: 'decide', label: '资格判定', title: '资格判定', icon: 'scale',
      roles: ['学生', '教师', '管理员'] },
    { href: '/kb.html', page: 'kb', label: '知识库', title: '知识库', icon: 'book' },
    { href: '/ops.html', page: 'ops', label: '管理', title: '管理与观测', icon: 'activity',
      roles: ['管理员'] }
  ];

  function brandMark() {
    return '<img src="/assets/campus-mark.svg" width="40" height="40" alt="">';
  }

  function visibleServices(user) {
    return NAV.filter(service => !service.roles || service.roles.indexOf(user.role) >= 0);
  }

  function currentService(page) {
    return NAV.find(service => service.page === page) || NAV[0];
  }

  function sidebarInner(user, page) {
    const links = visibleServices(user).map(service => {
      const current = service.page === page;
      return '<a class="side-link' + (current ? ' on' : '') + '" href="' + service.href + '"' +
        (current ? ' aria-current="page"' : '') + '>' +
        icon(service.icon) + '<span>' + service.label + '</span></a>';
    }).join('');
    return '<div class="sidebar-brand">' +
        '<a class="brand" href="/" aria-label="校园办事通首页">' +
          '<span class="brand-mark">' + brandMark() + '</span>' +
          '<span><b>校园办事通</b><small>Campus Service</small></span>' +
        '</a>' +
      '</div>' +
      '<div class="sidebar-scroll">' +
        '<p class="nav-caption">工作台</p>' +
        '<nav class="side-nav" aria-label="主导航">' + links + '</nav>' +
      '</div>' +
      '<div class="sidebar-foot">' +
        '<div class="side-user">' +
          '<span class="avatar">' + esc(initials(user.name)) + '</span>' +
          '<span class="side-user-main">' +
            '<span class="side-user-name">' + esc(user.name) + '</span>' +
            '<span class="side-user-role">' + esc(user.role) + '</span>' +
          '</span>' +
          '<button class="side-logout" type="button" data-logout title="退出登录" aria-label="退出登录">' +
            icon('logout') + '</button>' +
        '</div>' +
      '</div>';
  }

  function renderTopbar(user, page) {
    const bar = $('#topbar');
    if (!bar) return;
    const current = currentService(page);
    bar.className = 'topbar';
    bar.innerHTML =
      '<div class="topbar-left">' +
        '<button class="iconbtn menu-btn" id="menuBtn" type="button" aria-label="打开导航" aria-haspopup="dialog">' +
          icon('menu') + '</button>' +
        '<div class="topbar-titles">' +
          '<span class="topbar-title">' + esc(current.title) + '</span>' +
          '<span class="topbar-crumb">校园服务 / ' + esc(current.label) + '</span>' +
        '</div>' +
      '</div>' +
      '<div class="top-actions">' +
        '<button class="iconbtn" type="button" data-theme-btn aria-label="切换外观"></button>' +
        '<span class="who" title="' + esc(user.name + ' · ' + user.role) + '">' +
          '<span class="avatar">' + esc(initials(user.name)) + '</span>' +
          '<span><span class="who-name">' + esc(user.name) + '</span>' +
          '<span class="who-role">' + esc(user.role) + '</span></span>' +
        '</span>' +
        '<button class="iconbtn" id="logoutBtn" type="button" title="退出登录" aria-label="退出登录">' +
          icon('logout') + '</button>' +
      '</div>';
    $('#logoutBtn').addEventListener('click', logout);
    $('#menuBtn').addEventListener('click', function () { openSidebar(user, page); });
  }

  function openSidebar(user, page) {
    if ($('.sidebar-drawer')) return;
    const node = document.createElement('dialog');
    node.className = 'sidebar-drawer';
    node.setAttribute('aria-label', '主导航');
    node.innerHTML = sidebarInner(user, page);
    const close = showModal(node);
    const brand = $('.sidebar-brand', node);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'side-logout';
    btn.setAttribute('aria-label', '关闭导航');
    btn.innerHTML = icon('close');
    btn.addEventListener('click', close);
    brand.appendChild(btn);
    $('[data-logout]', node)?.addEventListener('click', logout);
  }

  function renderSidebar(user, page) {
    const aside = $('#sidebar');
    if (!aside) return;
    aside.className = 'sidebar';
    aside.innerHTML = sidebarInner(user, page);
    $('[data-logout]', aside)?.addEventListener('click', logout);
  }

  function buildShell() {
    if ($('.layout-root')) return;
    const bar = $('#topbar');
    const main = $('#main');
    if (!bar || !main) return;
    const dock = $('#dock');
    if (dock) dock.remove();

    const layout = document.createElement('div');
    layout.className = 'layout-root';
    const aside = document.createElement('aside');
    aside.className = 'sidebar';
    aside.id = 'sidebar';
    const workspace = document.createElement('div');
    workspace.className = 'workspace';
    const scroll = document.createElement('div');
    scroll.className = 'page-scroll';

    bar.parentNode.insertBefore(layout, bar);
    layout.appendChild(aside);
    layout.appendChild(workspace);
    workspace.appendChild(bar);
    workspace.appendChild(scroll);
    scroll.appendChild(main);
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
    buildShell();
    renderSidebar(user, page);
    renderTopbar(user, page);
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
  function showModal(node, onClose) {
    const opener = document.activeElement;
    document.body.appendChild(node);
    node.addEventListener('close', function () {
      node.remove();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus({ preventScroll: true });
      if (onClose) onClose();
    });
    node.addEventListener('keydown', function (event) {
      if (event.key !== 'Escape') return;
      event.preventDefault();
      event.stopPropagation();
      if (!event.repeat) node.close();
    });
    node.addEventListener('click', function (event) {
      if (event.target !== node) return;
      const box = node.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right ||
          event.clientY < box.top || event.clientY > box.bottom) node.close();
    });
    node.showModal();
    return function () { if (node.open) node.close(); };
  }

  function openDrawer(title, bodyHtml) {
    const node = document.createElement('dialog');
    node.className = 'drawer glass';
    node.setAttribute('aria-label', '工单 ' + title);
    node.innerHTML =
      '<div class="drawer-head"><h2>' +
      esc(title) + '</h2><button class="iconbtn" type="button" aria-label="关闭">' +
      icon('close') + '</button></div><div class="drawer-body">' + bodyHtml + '</div>';
    const close = showModal(node);
    node.querySelector('.iconbtn').addEventListener('click', close);
    node.addEventListener('click', function (e) {
      if (e.target.closest('[data-drawer-close]')) close();
    });
    return { node: node, close: close };
  }

  function confirmDialog(opts) {
    const o = Object.assign({
      title: '确认操作', body: '', okText: '确认', cancelText: '取消',
      danger: false, input: null
    }, opts || {});
    return new Promise(function (resolve) {
      const node = document.createElement('dialog');
      node.className = 'dialog';
      node.setAttribute('aria-label', o.title);
      node.innerHTML =
        '<form>' +
          '<h3>' + esc(o.title) + '</h3>' +
          (o.body ? '<p>' + esc(o.body) + '</p>' : '') +
          (o.input ? '<div class="field"><label for="confirmation-note">' + esc(o.input.label || '备注') +
            '</label><input type="text" id="confirmation-note" name="note" maxlength="' + (o.input.max || 200) +
            '" placeholder="' + esc(o.input.placeholder || '') + '"></div>' : '') +
          '<div class="dialog-actions">' +
            '<button class="btn" type="button" data-cancel>' + esc(o.cancelText) + '</button>' +
            '<button class="btn ' + (o.danger ? 'danger' : 'primary') + '" type="submit">' +
            esc(o.okText) + '</button>' +
          '</div>' +
        '</form>';
      let result = o.input ? null : false;
      const close = showModal(node, function () { resolve(result); });
      const form = node.querySelector('form');
      const input = node.querySelector('input[name="note"]');
      if (input) input.focus(); else form.querySelector('[type="submit"]').focus();
      node.querySelector('[data-cancel]').addEventListener('click', close);
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        result = o.input ? input.value.trim() : true;
        close();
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
    toast: toast, confirm: confirmDialog, openDrawer: openDrawer,
    skeleton: skeleton, empty: empty, errorText: errorText,
    icon: icon, brandMark: brandMark, cycleTheme: cycleTheme, paintTheme: paintTheme
  };
})();
