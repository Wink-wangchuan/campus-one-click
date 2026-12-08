/* =====================================================================
   app.js —— 全站公共骨架（backend/ui/assets/app.js）v3
   =====================================================================
   这个文件负责界面里"每页都一样"的部分，页面脚本只管自己的业务：

     1) 顶栏：健康状态、外观切换、侧栏开合、当前账号 + 退出
     2) 侧边栏：导航项（按登录身份过滤）、当前页高亮、桌面可折叠
     3) 接口：统一 fetch 封装（401 跳登录、业务错误统一抛出）
     4) 渲染工具：转义、时间、状态徽标、置信条、指标卡、骨架屏、Toast
     5) 全局行为：表格自动套横向滚动容器、宽表在手机上改卡片、深色模式

   v3 的改造重点（相对 v2）
     · 布局从"左侧浮动卡片导航"改成"整高固定侧边栏 + 顶部粘性栏"，
       这是现代 SaaS 的标准骨架，也让内容区拿到完整宽度。
     · 导航项带图标位，桌面可折叠成 68px 图标条（记得住选择）。
     · 全部渲染工具保持不变——8 个页面依赖它们，换皮不换契约。

   为什么不用框架：整套系统要能离线跑（答辩现场断网也要能用），
   所以不引任何 CDN；原生 JS 足够表达这些页面，也少一层构建。
   ===================================================================== */

const App = (() => {

  /* ============================================================
     0. 主题：尽早应用，避免刷新时闪一下白屏
     ============================================================ */
  const THEME_KEY = 'campus-theme';        // 'auto' | 'light' | 'dark'
  const THEMES = ['auto', 'light', 'dark'];
  const THEME_LABEL = { auto: '跟随系统', light: '浅色', dark: '深色' };
  const THEME_ICON = { auto: '◐', light: '☀', dark: '☾' };

  function readTheme() {
    try {
      const v = localStorage.getItem(THEME_KEY);
      return THEMES.indexOf(v) >= 0 ? v : 'auto';
    } catch (e) { return 'auto'; }
  }

  function applyTheme(mode) {
    const root = document.documentElement;
    if (mode === 'light' || mode === 'dark') root.setAttribute('data-theme', mode);
    else root.removeAttribute('data-theme');
    try { localStorage.setItem(THEME_KEY, mode); } catch (e) { /* 隐私模式下忽略 */ }
    const b = document.getElementById('themeBtn');
    if (b) {
      b.textContent = THEME_ICON[mode];
      b.title = '外观：' + THEME_LABEL[mode] + '（点击切换）';
      b.setAttribute('aria-label', '外观：' + THEME_LABEL[mode]);
    }
  }

  let themeMode = readTheme();
  applyTheme(themeMode);

  function cycleTheme() {
    themeMode = THEMES[(THEMES.indexOf(themeMode) + 1) % THEMES.length];
    applyTheme(themeMode);
  }

  /* ============================================================
     1. 基础工具
     ============================================================ */

  // HTML 转义：所有来自后端的数据都要过这一层，避免把内容当标签渲染
  function esc(s) {
    return String(s === null || s === undefined ? '' : s)
      .replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

  // 时间：库里存 "2026-09-25 09:02:11"，默认只显示到分钟，表格更清爽
  function t(s, withSec) {
    if (!s) return '—';
    const str = String(s);
    const m = str.match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?/);
    if (!m) return str;
    const hm = m[4] + ':' + m[5] + (withSec && m[6] ? ':' + m[6] : '');
    return m[1] + '-' + m[2] + '-' + m[3] + ' ' + hm;
  }

  // 相对时间，超过 7 天退回绝对时间
  function ago(s) {
    if (!s) return '—';
    const m = String(s).match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})/);
    if (!m) return String(s);
    const d = new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]);
    const diff = (Date.now() - d.getTime()) / 1000;
    if (!isFinite(diff) || diff < 0) return t(s);
    if (diff < 60) return '刚刚';
    if (diff < 3600) return Math.floor(diff / 60) + ' 分钟前';
    if (diff < 86400) return Math.floor(diff / 3600) + ' 小时前';
    if (diff < 86400 * 7) return Math.floor(diff / 86400) + ' 天前';
    return t(s);
  }

  function num(v, digits) {
    const n = Number(v);
    if (!isFinite(n)) return '—';
    return n.toFixed(digits === undefined ? 0 : digits);
  }

  function int(v) {
    const n = Number(v);
    if (!isFinite(n)) return '—';
    return Math.round(n).toLocaleString('zh-CN');
  }

  // 工单状态徽标：颜色只是辅助，文字本身要能看懂（色盲也能用）
  function badge(status) {
    const map = { '已受理': 'info', '派单中': 'warn', '已完工': 'ok', '已取消': '' };
    const cls = map[status];
    return '<span class="badge' + (cls ? ' ' + cls : '') + '">' + esc(status || '—') + '</span>';
  }

  function chip(text, kind) {
    return '<span class="badge' + (kind ? ' ' + kind : '') + '">' + esc(text) + '</span>';
  }

  function roleBadge(role) {
    return '<span class="badge' + (role === '管理员' ? ' primary' : '') + '">' + esc(role || '未登录') + '</span>';
  }

  // 置信条：0~1 画成条，低于 0.5 用橙色（提示"该人工确认了"）
  function confBar(v) {
    const x = Number(v);
    if (!isFinite(x)) return '<span class="hint">—</span>';
    const pct = Math.max(0, Math.min(1, x)) * 100;
    const cls = x < 0.5 ? ' low' : (x >= 0.8 ? ' high' : '');
    return '<span class="bar' + cls + '"><i style="width:' + pct.toFixed(0) + '%"></i></span>'
         + '<span class="num-t">' + x.toFixed(2) + '</span>';
  }

  function emptyRow(cols, why) {
    return '<tr><td class="empty" colspan="' + cols + '">' + esc(why || '暂无数据') + '</td></tr>';
  }

  /* ============================================================
     1.5 政策条件渲染（v2 修掉 [object Object] 的地方，v3 保留）
     ------------------------------------------------------------
     /api/policies 的 conditions 是 [{field, op, value, desc}] 对象数组。
     直接 join() 会得到 "[object Object]"，必须先取 desc（政策原文），
     没有 desc 才用 field_labels + 运算符 + 值拼。
     ============================================================ */
  const OP_CN = {
    '>=': '≥', '<=': '≤', '>': '>', '<': '<',
    '==': '=', '!=': '≠', 'in': '属于', 'not in': '不属于',
  };

  function fmtValue(v) {
    if (v === true) return '是';
    if (v === false) return '否';
    if (v === null || v === undefined || v === '') return '—';
    if (typeof v === 'object') return JSON.stringify(v);
    return String(v);
  }

  function condText(c, labels) {
    if (c === null || c === undefined) return '—';
    if (typeof c === 'string') return c;
    if (typeof c !== 'object') return fmtValue(c);
    if (c.desc) return String(c.desc);              // 政策原文口径，优先
    const lab = (labels && labels[c.field]) || c.field || '条件';
    const op = OP_CN[c.op] || c.op || '=';
    return lab + ' ' + op + ' ' + fmtValue(c.value);
  }

  function condList(list, labels, sep) {
    if (!list) return '—';
    if (!Array.isArray(list)) return fmtValue(list);
    if (!list.length) return '—';
    return list.map(c => condText(c, labels)).join(sep || '；');
  }

  function condUl(list, labels) {
    if (!Array.isArray(list) || !list.length) return '<span class="hint">无附加条件</span>';
    return '<ul style="margin:0;padding-left:18px">' +
      list.map(c => '<li>' + esc(condText(c, labels)) + '</li>').join('') + '</ul>';
  }

  function joinList(list, sep) {
    if (!list) return '—';
    if (!Array.isArray(list)) return fmtValue(list);
    return list.map(fmtValue).join(sep || '、') || '—';
  }

  /* ============================================================
     2. 接口
     ============================================================ */
  async function request(path, options) {
    const opt = options || {};
    const init = { method: opt.method || 'GET', headers: {} };
    if (opt.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opt.body);
    }
    const r = await fetch(path, init);
    let data;
    try {
      data = await r.json();
    } catch (e) {
      throw new Error('接口 ' + path + ' 返回的不是 JSON（HTTP ' + r.status + '）');
    }
    // 未登录 / 会话过期：服务端会告诉前端该去哪儿
    if (r.status === 401) {
      const to = (data && data['跳转']) || '/login.html';
      location.href = to + '?next=' + encodeURIComponent(location.pathname + location.search);
      throw new Error((data && data.error) || '未登录');
    }
    // 后端自己的错误也用 200 返回 {"error": "..."}，统一抛出来
    if (data && data.error) throw new Error(data.error);
    if (!r.ok) throw new Error('HTTP ' + r.status + '：' + path);
    return data;
  }

  const get = (p) => request(p);
  const post = (p, body) => request(p, { method: 'POST', body: body || {} });

  /* ============================================================
     2.5 Toast / 骨架 / 按钮忙碌态
     ============================================================ */
  function requestId() {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    return Array.from(bytes, value => value.toString(16).padStart(2, '0')).join('');
  }

  async function uploadPhoto(file, hint) {
    if (file.size > 8 * 1024 * 1024) throw new Error('照片超出 8 MB，请压缩后重试。');
    const data = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(',')[1]);
      reader.onerror = () => reject(new Error('照片读取失败，请重新选择。'));
      reader.readAsDataURL(file);
    });
    return post('/api/upload', { filename: file.name, data_b64: data, hint_text: hint });
  }

  function toastHost() {
    let h = document.querySelector('.toast-host');
    if (!h) {
      h = document.createElement('div');
      h.className = 'toast-host';
      h.setAttribute('role', 'status');
      h.setAttribute('aria-live', 'polite');
      document.body.appendChild(h);
    }
    return h;
  }

  function toast(text, kind, ms) {
    const h = toastHost();
    const el = document.createElement('div');
    el.className = 'toast' + (kind ? ' ' + kind : '');
    el.textContent = text || '';
    h.appendChild(el);
    setTimeout(() => {
      el.classList.add('out');
      setTimeout(() => el.remove(), 220);
    }, ms || 2600);
    return el;
  }

  function skelRows(rows, cols) {
    const n = rows || 3;
    let out = '';
    for (let i = 0; i < n; i++) {
      out += '<tr>';
      for (let c = 0; c < (cols || 3); c++) {
        out += '<td><span class="skel' + (c === 0 ? ' w80' : '') + '"></span></td>';
      }
      out += '</tr>';
    }
    return out;
  }

  function skelBlock(kind) {
    if (kind === 'metrics') {
      let out = '<div class="metrics">';
      for (let i = 0; i < 8; i++) {
        out += '<div class="m"><div class="lab"><span class="skel sm w60"></span></div>' +
               '<div class="val"><span class="skel lg w60"></span></div></div>';
      }
      return out + '</div>';
    }
    if (kind === 'lines') {
      return '<div class="skel-rows">' +
        '<div class="row"><span class="skel"></span><span class="skel"></span><span class="skel"></span></div>'.repeat(4) +
        '</div>';
    }
    return '<span class="skel w80"></span>';
  }

  function setBusy(btn, busy, text) {
    if (!btn) return;
    if (busy) {
      if (!btn.dataset.label) btn.dataset.label = btn.textContent;
      btn.disabled = true;
      btn.innerHTML = '<span class="spin"></span>' + esc(text || '处理中…');
    } else {
      btn.disabled = false;
      if (btn.dataset.label) btn.textContent = btn.dataset.label;
    }
  }

  /* ============================================================
     3. 侧边栏 + 顶栏
     ------------------------------------------------------------
     NAV 每项：[文件名, 显示名, 仅管理员可见, 图标字符]
     ============================================================ */
  const NAV = [
    ['index.html',   '办事首页',     false, '▦'],
    ['chat.html',    '智能问答',     false, '◈'],
    ['decide.html',  '资助资格判定', false, '◍'],
    ['repair.html',  '设施报修',     false, '◉'],
    ['tickets.html', '报修工单',     false, '▤'],
    ['kb.html',      '知识库与政策', false, '❏'],
    ['ops.html',     '观测与评估',   true,  '◫'],
  ];
  const BRAND_IMAGE = '<img src="/assets/campus-favicon.png" alt="" width="36" height="36">';

  const SIDEBAR_KEY = 'campus-sidebar';    // 'open' | 'collapsed'
  let me = null;

  function readSidebar() {
    try { return localStorage.getItem(SIDEBAR_KEY) === 'collapsed'; } catch (e) { return false; }
  }

  function setSidebarCollapsed(on) {
    document.body.classList.toggle('sidebar-collapsed', !!on);
    try { localStorage.setItem(SIDEBAR_KEY, on ? 'collapsed' : 'open'); } catch (e) {}
    const b = document.getElementById('sidebarBtn');
    if (b) {
      b.textContent = on ? '»' : '«';
      b.title = on ? '展开侧边栏' : '收起侧边栏';
      b.setAttribute('aria-label', b.title);
    }
  }

  // 桌面才允许折叠；窄屏走抽屉，折叠态没有意义
  function canCollapse() {
    return window.innerWidth > 1024;
  }

  async function renderShell(activeFile) {
    // 侧栏折叠状态在任何绘制之前应用，避免闪一下宽度变化
    if (canCollapse() && readSidebar()) document.body.classList.add('sidebar-collapsed');

    // ---- 顶栏 ----
    // 必须插进 .shell 内部（而不是 body 的直接子元素）：桌面骨架是两行两列
    // grid，侧边栏占第 1 列通高、顶栏占第 2 列第 1 行。插在 .shell 外面
    // 它就不参与 grid，会横跨整屏并挤在侧边栏上方，破坏通高侧栏。
    const top = document.createElement('header');
    top.className = 'topbar';
    top.innerHTML =
      '<button class="iconbtn nav-toggle" id="navToggle" type="button" aria-label="打开导航" aria-expanded="false">☰</button>' +
      '<button class="iconbtn" id="sidebarBtn" type="button" aria-label="收起侧边栏">«</button>' +
      '<a class="mobile-brand" href="/" aria-label="校园办事通首页">' + BRAND_IMAGE + '<span>校园办事通</span></a>' +
      '<div class="spacer"></div>' +
      '<span class="env health-pill"><span class="dot" id="healthDot"></span><span id="healthTxt">检测中</span></span>' +
      '<button class="iconbtn" id="themeBtn" type="button" aria-label="切换外观">◐</button>' +
      '<span class="identity" id="whoami">身份读取中…</span>';

    const shellEl = document.querySelector('.shell');
    if (shellEl) shellEl.insertBefore(top, shellEl.firstChild);
    else document.body.insertBefore(top, document.body.firstChild);

    // ---- 抽屉遮罩（窄屏点空白关闭）----
    if (!document.querySelector('.nav-scrim')) {
      const scrim = document.createElement('div');
      scrim.className = 'nav-scrim';
      scrim.setAttribute('aria-hidden', 'true');
      scrim.addEventListener('click', () => setNavOpen(false));
      document.body.appendChild(scrim);
    }

    // ---- 侧边栏骨架 ----
    const nav = document.querySelector('aside.nav');
    if (nav) {
      nav.innerHTML = '<a class="nav-brand" href="/" aria-label="校园办事通首页">' + BRAND_IMAGE +
        '<span>校园办事通</span></a>' +
        '<nav id="navLinks" aria-label="校园办事导航"></nav>';
      nav.id = 'mainNav';
    }

    // ---- 交互绑定 ----
    const tb = document.getElementById('themeBtn');
    if (tb) { applyTheme(themeMode); tb.onclick = cycleTheme; }

    const sb = document.getElementById('sidebarBtn');
    if (sb) {
      setSidebarCollapsed(document.body.classList.contains('sidebar-collapsed'));
      sb.onclick = () => setSidebarCollapsed(!document.body.classList.contains('sidebar-collapsed'));
      sb.style.display = canCollapse() ? '' : 'none';
    }

    const nt = document.getElementById('navToggle');
    if (nt) {
      nt.setAttribute('aria-controls', 'mainNav');
      nt.onclick = () => setNavOpen(!document.body.classList.contains('nav-open'));
    }
    setNavOpen(false);

    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') setNavOpen(false);
    });
    window.addEventListener('resize', () => {
      if (window.innerWidth > 1024) {
        setNavOpen(false);
        const b = document.getElementById('sidebarBtn');
        if (b) b.style.display = '';
      } else {
        // 窄屏强制退出折叠态：抽屉里折叠没有意义
        document.body.classList.remove('sidebar-collapsed');
        const b = document.getElementById('sidebarBtn');
        if (b) b.style.display = 'none';
        setNavOpen(document.body.classList.contains('nav-open'));
      }
    });

    // ---- 问服务端"我是谁" ----
    try {
      const r = await get('/api/me');
      me = r.user || null;
    } catch (e) {
      me = null;      // 401 时 request() 已经跳登录页，这里只是兜底
    }
    paintNav(activeFile);
    paintIdentity();
    checkHealth();
  }

  function setNavOpen(open) {
    const wasOpen = document.body.classList.contains('nav-open');
    document.body.classList.toggle('nav-open', !!open);
    const nt = document.getElementById('navToggle');
    if (nt) {
      nt.setAttribute('aria-expanded', open ? 'true' : 'false');
      nt.setAttribute('aria-label', open ? '关闭导航' : '打开导航');
    }
    const nav = document.getElementById('mainNav');
    if (nav) nav.inert = !canCollapse() && !open;
    if (open && !wasOpen) {
      (nav?.querySelector('[aria-current="page"]') || nav?.querySelector('.nav-brand'))?.focus();
    } else if (!open && wasOpen && !canCollapse()) {
      nt?.focus();
    }
  }

  function paintNav(activeFile) {
    const box = document.getElementById('navLinks');
    if (!box) return;
    const isAdmin = !!me && me.role === '管理员';
    box.innerHTML = NAV
      .filter(([, , adminOnly]) => !adminOnly || isAdmin)
      .map(([file, label, , icon]) =>
        '<a class="nav-link" href="' + file + '" title="' + esc(label) + '" aria-label="' + esc(label) + '"' +
        (file === activeFile ? ' aria-current="page"' : '') + '>' +
        '<span class="nav-icon" aria-hidden="true">' + esc(icon) + '</span>' +
        '<span class="nav-label">' + esc(label) + '</span></a>').join('');
    box.querySelectorAll('a').forEach(a => a.addEventListener('click', () => setNavOpen(false)));
  }

  function paintIdentity() {
    const box = document.getElementById('whoami');
    if (!box) return;
    if (!me) { box.innerHTML = '<span class="hint">未登录</span>'; return; }
    box.innerHTML = '<span id="whoName"><b>' + esc(me.name || me.user_id) + '</b></span>' +
      roleBadge(me.role) +
      '<button class="btn small" id="logoutBtn" type="button">退出</button>';
    const b = document.getElementById('logoutBtn');
    if (b) {
      b.onclick = async () => {
        b.disabled = true;
        try { await post('/api/logout', {}); } catch (e) { /* 退出接口失败也要离开 */ }
        location.href = '/login.html';
      };
    }
  }

  async function checkHealth() {
    const dot = document.getElementById('healthDot');
    const txt = document.getElementById('healthTxt');
    if (!dot) return;
    try {
      await get('/api/health');
      dot.className = 'dot up';
      txt.textContent = '服务正常';
    } catch (e) {
      dot.className = 'dot down';
      txt.textContent = '服务异常';
    }
  }

  /* ============================================================
     4. 渲染小工具
     ============================================================ */
  function kvRows(obj) {
    return Object.keys(obj || {}).map(k => {
      const v = obj[k];
      const text = (v && typeof v === 'object') ? JSON.stringify(v) : v;
      return '<tr><td>' + esc(k) + '</td><td class="num-t">' + esc(text) + '</td></tr>';
    }).join('');
  }

  function metricsBox(items) {
    return '<div class="metrics">' + items.map(([lab, val, unit]) =>
      '<div class="m"><div class="lab" title="' + esc(lab) + '">' + esc(lab) + '</div>' +
      '<div class="val num-t">' + esc(val === null || val === undefined ? '—' : val) +
      (unit ? '<small>' + esc(unit) + '</small>' : '') + '</div></div>').join('') + '</div>';
  }

  function meter(label, n, maxN) {
    const pct = maxN > 0 ? (100 * n / maxN) : 0;
    return '<tr><td>' + esc(label) + '</td>' +
           '<td style="width:60%"><span class="bar" style="width:100%"><i style="width:' +
           pct.toFixed(0) + '%"></i></span></td>' +
           '<td class="num">' + n + '</td></tr>';
  }

  function banner(hostEl, kind, text) {
    if (!hostEl) return;
    hostEl.className = 'banner' + (kind ? ' ' + kind : '');
    hostEl.textContent = text || '';
  }

  /* ============================================================
     5. 全局行为：表格套滚动容器 + 宽表卡片化
     ------------------------------------------------------------
     页面里写的是 <table class="data">，这里统一给它们套一层
     .table-wrap（横向可滚），页面代码完全不用改。
     ============================================================ */
  const TABLE_SEL = 'table.data, table.kv';

  function wrapTable(tb) {
    const p = tb.parentElement;
    if (!p) return;
    if (p.classList && p.classList.contains('table-wrap')) return;
    const wrap = document.createElement('div');
    wrap.className = 'table-wrap';
    p.insertBefore(wrap, tb);
    wrap.appendChild(tb);
    markScrollable(wrap);
  }

  /**
   * 真的超宽时才提示"可以左右滑"。
   *
   * 手机上 6~8 列的业务表必然放不下，让它横向滚动是对的；但滚动容器本身
   * 没有任何视觉线索——右边缘被切掉的那一列看起来就像"表只有这么宽"，
   * 用户不会想到去滑。提示文字放在容器**外面**（下方一行小字），
   * 不做成 ::after 叠在容器里：容器自己是滚动区，画在里面的东西
   * 会跟着内容滚走，还可能盖住单元格。
   */
  function markScrollable(wrap) {
    const need = wrap.scrollWidth > wrap.clientWidth + 2;
    wrap.classList.toggle('is-scrollable', need);
    let tip = wrap.nextElementSibling;
    const isTip = tip && tip.classList && tip.classList.contains('scroll-tip');
    if (need && !isTip) {
      tip = document.createElement('div');
      tip.className = 'scroll-tip';
      tip.textContent = '← 左右滑动查看全部列 →';
      wrap.parentNode.insertBefore(tip, wrap.nextSibling);
    } else if (!need && isTip) {
      tip.remove();
    }
  }

  function syncScrollable() {
    document.querySelectorAll('.table-wrap').forEach(markScrollable);
  }

  window.addEventListener('resize', () => {
    clearTimeout(syncScrollable._t);
    syncScrollable._t = setTimeout(syncScrollable, 150);
  });

  /**
   * 宽表在手机上改成"一条一卡"。
   *
   * 为什么光靠横向滚动不够：实测政策库表在 390px 下总宽 966px，
   * 材料列与截止列各只剩 38px —— 中文字宽约 13px，38px 就是"一个字宽"，
   * 于是「申请表、成绩单、获奖证明」竖排成十几行，整行被撑到 382~630px。
   * 用户屏幕上只看到第一列，右边一大片空白，像页面坏了。
   * 加"左右滑动"提示只是告诉他可以滑，一屏两列、读一行要滑三次，仍然没法用。
   *
   * 判据不是"列多"也不是"行少"，而是**每格平均字数**：
   *   · 政策表每格约 16~20 字（条件列是整句原文）→ 切卡片
   *   · 工单表每格约 7 字（编号/地点/类型/状态）→ 保持横滚，
   *     一屏能扫 8 条，比切成 20 张卡快得多
   * 只按列数判断会把工单表也切卡，实测手机页高从 1559px 涨到 7587px。
   */
  const CARD_MIN_COLS = 5;
  const CARD_MIN_CHARS = 12;
  const CARD_MAX_ROWS = 30;

  function applyCardMode(tb) {
    const ths = [...tb.querySelectorAll('thead th')];
    const rows = [...tb.querySelectorAll('tbody tr')];
    const hasEmptyOnly = rows.some(tr => tr.querySelector('td.empty') && tr.children.length === 1);

    let chars = 0;
    let cells = 0;
    rows.forEach(tr => {
      if (tr.children.length === 1 && tr.children[0].hasAttribute('colspan')) return;
      [...tr.children].forEach(td => {
        chars += td.textContent.trim().length;
        cells += 1;
      });
    });
    const avgChars = cells ? chars / cells : 0;

    const card = ths.length >= CARD_MIN_COLS &&
      rows.length > 0 &&
      rows.length <= CARD_MAX_ROWS &&
      !hasEmptyOnly &&
      avgChars >= CARD_MIN_CHARS;

    if (tb.classList.contains('card-mode') === card) {
      if (card) fillLabels(tb, ths);      // 重渲染过的表要补 label
      return;
    }
    tb.classList.toggle('card-mode', card);
    if (card) fillLabels(tb, ths);
  }

  // 把表头文字抄进每个单元格的 data-label，CSS 用它显示字段名
  function fillLabels(tb, ths) {
    const labels = ths.map(th => th.textContent.trim());
    tb.querySelectorAll('tbody tr').forEach(tr => {
      const cells = [...tr.children];
      if (cells.length === 1 && cells[0].hasAttribute('colspan')) return;
      cells.forEach((td, i) => {
        if (!td.dataset.label && labels[i]) td.dataset.label = labels[i];
      });
    });
  }

  function wrapTables(root) {
    const scope = root || document;
    scope.querySelectorAll(TABLE_SEL).forEach(tb => {
      wrapTable(tb);
      if (tb.matches('.data')) applyCardMode(tb);
    });
    syncScrollable();
  }

  let wrapQueued = false;
  function queueWrap() {
    if (wrapQueued) return;
    wrapQueued = true;
    requestAnimationFrame(() => { wrapQueued = false; wrapTables(); });
  }

  if (document.body) {
    wrapTables();
    new MutationObserver(queueWrap).observe(document.body, { childList: true, subtree: true });
  } else {
    document.addEventListener('DOMContentLoaded', () => {
      wrapTables();
      new MutationObserver(queueWrap).observe(document.body, { childList: true, subtree: true });
    });
  }

  return {
    // 基础
    esc, t, ago, num, int, badge, chip, roleBadge, confBar, emptyRow,
    // 政策条件
    condText, condList, condUl, joinList, fmtValue,
    // 接口
    get, post, requestId, uploadPhoto,
    // 骨架
    renderShell, checkHealth, wrapTables,
    // 渲染
    kvRows, metricsBox, meter, banner,
    // 反馈
    toast, skelRows, skelBlock, setBusy,
    // 主题与布局
    theme: () => themeMode,
    setTheme: (m) => { themeMode = m; applyTheme(m); },
    setSidebarCollapsed,
    // 身份
    me: () => me,
  };
})();
