/* =====================================================================
   ui_check.mjs —— LabWise 前端交付前自检（node 零依赖，只读不改）
   ---------------------------------------------------------------------
   检查的是"页面会不会一打开就坏"和"有没有把旧约定带回来"：
     1) 每页脚本语法能过（一处语法错 = 整页按钮全死）
     2) 不引外网 CDN、不用阻塞式 alert/confirm
     3) 新设计系统的骨架齐全（顶栏挂载点 / ui.css / ui.js / 侧栏外壳）
     4) 旧版前端痕迹不得残留（base.css / app.js / renderShell）
   用法：node backend/tools/ui_check.mjs backend/ui
   ===================================================================== */

import fs from 'node:fs';
import path from 'node:path';

const uiDir = path.resolve(process.argv[2] || 'backend/ui');
const pages = ['index.html', 'chat.html', 'repair.html', 'tickets.html', 'decide.html', 'kb.html', 'ops.html'];
const login = 'login.html';

let pass = 0, fail = 0;
function check(cond, label, detail) {
  if (cond) { pass++; console.log('  [通过] ' + label + (detail ? ' —— ' + detail : '')); }
  else { fail++; console.log('  [失败] ' + label + (detail ? ' —— ' + detail : '')); }
}
function read(f) { return fs.readFileSync(path.join(uiDir, f), 'utf8'); }
function inlineScripts(html) {
  return [...html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]);
}

console.log('界面自检目录：' + uiDir);

function commonChecks(f) {
  const html = read(f);
  const inline = inlineScripts(html);
  let syntaxOk = true, msg = '';
  for (const [i, code] of inline.entries()) {
    try { new Function(code); }
    catch (e) { syntaxOk = false; msg = '内联脚本#' + (i + 1) + '：' + e.message; break; }
  }
  check(syntaxOk, f + ' 内联脚本语法', msg || (inline.length + ' 段脚本可解析'));
  check(/<meta[^>]+name="viewport"/i.test(html), f + ' 有 viewport');
  check(/<title>[^<]+<\/title>/i.test(html), f + ' 有页面标题');
  check(/<link[^>]+rel=["']icon["']/i.test(html), f + ' 有 favicon');
  check(/assets\/ui\.css/.test(html), f + ' 引用 ui.css');
  check(/assets\/ui\.js/.test(html), f + ' 引用 ui.js');
  check(!/https?:\/\/(cdn|unpkg|jsdelivr|cdnjs)/i.test(html), f + ' 无外网依赖');
  check(!/(^|[^\w.])(alert|confirm)\s*\(|window\.(alert|confirm)\s*\(/.test(html),
        f + ' 未使用阻塞式弹窗');
  check(!/assets\/(base\.css|app\.js)/.test(html) && !/renderShell/.test(html) && !/roleSeg/.test(html),
        f + ' 未残留旧版前端');
  return html;
}

// ---------- 1. 业务页面 ----------
for (const f of pages) {
  if (!fs.existsSync(path.join(uiDir, f))) { check(false, f + ' 存在', '文件缺失'); continue; }
  const html = commonChecks(f);
  check(/id="topbar"/.test(html), f + ' 有顶栏挂载点');
  check(/M\.boot\(\s*['"][a-z]+['"]\s*\)/.test(html), f + ' 调用 M.boot 初始化身份');
}

// ---------- 2. 登录页 ----------
{
  if (!fs.existsSync(path.join(uiDir, login))) {
    check(false, login + ' 存在', '文件缺失');
  } else {
    const html = commonChecks(login);
    check(/id="uid"/.test(html) && /id="pwd"/.test(html) && /type="password"/.test(html),
          login + ' 有账号与密码输入框');
    check(/\/api\/login/.test(html), login + ' 调用登录接口');
    check(/register\.html/.test(html) && /forgot\.html/.test(html),
          login + ' 有注册与忘记密码入口');
    const noTheme = html.split('\n').filter(l => !/mist-theme|THEME_KEY/.test(l)).join('\n');
    check(!/localStorage\s*\.|sessionStorage\s*\./.test(noTheme), login + ' 前端不存身份或密码',
          '（只允许 localStorage 存主题偏好 mist-theme）');
  }
}

// ---------- 2.5 注册 / 找回密码 ----------
for (const f of ['register.html', 'forgot.html']) {
  if (!fs.existsSync(path.join(uiDir, f))) { check(false, f + ' 存在', '文件缺失'); continue; }
  const html = commonChecks(f);
  check(/class="login-hero"/.test(html) && /class="login-panel"/.test(html),
        f + ' 使用登录页分栏布局');
  check(/id="uid"/.test(html), f + ' 有账号输入框');
  const api = f === 'register.html' ? /\/api\/register/ : /\/api\/password\/forgot/;
  check(api.test(html), f + ' 调用对应接口');
  const noTheme = html.split('\n').filter(l => !/mist-theme|THEME_KEY/.test(l)).join('\n');
  check(!/localStorage\s*\.|sessionStorage\s*\./.test(noTheme), f + ' 前端不存身份或密码');
}

// ---------- 3. 公共资源 ----------
const cssFile = path.join(uiDir, 'assets', 'ui.css');
const jsFile = path.join(uiDir, 'assets', 'ui.js');
let jsText = '';
try {
  jsText = fs.readFileSync(jsFile, 'utf8');
  new Function(jsText);
  check(true, 'assets/ui.js 语法');
} catch (e) { check(false, 'assets/ui.js 语法', e.message); }

let css = '';
try {
  css = fs.readFileSync(cssFile, 'utf8');
  const open = (css.match(/\/\*/g) || []).length;
  const close = (css.match(/\*\//g) || []).length;
  check(open === close, 'ui.css 注释开闭配平', open + ' 开 / ' + close + ' 闭');
  check(/:root\s*\{/.test(css), 'ui.css 有 :root 令牌');
  check(/\[data-theme="dark"\]/.test(css), 'ui.css 有深色主题');
  check(!/transition\s*:\s*all/.test(css), 'ui.css 没有 transition: all');
  check(/focus-visible/.test(css), 'ui.css 有键盘焦点样式');
  check(/\.table-scroll\s*\{[^}]*overflow:\s*auto/.test(css), '宽表格可在自身容器滚动');
  check(/\.sidebar\s*\{/.test(css) && /\.layout-root\s*\{/.test(css), 'ui.css 有侧栏外壳布局');
  check(/--nav:\s*#16233a/.test(css), 'ui.css 使用 LabWise 导航色令牌');
} catch (e) { check(false, 'ui.css 可读取', e.message); }

check(/window\.Mist\s*=/.test(jsText), 'ui.js 暴露 Mist 命名空间');
check(/function boot\(/.test(jsText), 'ui.js 提供 boot 初始化');
check(/function buildShell\(/.test(jsText) && /sidebar/.test(jsText), 'ui.js 负责搭建侧栏外壳');
check(!/(^|[^\w.])(alert|confirm)\s*\(/.test(jsText), 'ui.js 未使用阻塞式弹窗');

console.log('\n总计：通过 ' + pass + ' 项，失败 ' + fail + ' 项');
process.exit(fail === 0 ? 0 : 1);
