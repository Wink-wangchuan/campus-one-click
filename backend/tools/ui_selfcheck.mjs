/* =====================================================================
   ui_selfcheck.mjs —— 界面的交付前自检（node 零依赖，只读不改）
   =====================================================================
   为什么要有这个脚本：
     页面脚本里一处语法错 = 整页按钮全死，而且浏览器里零报错，肉眼看不出来。
     所以交付前用 node 把每段内联脚本都 new Function() 过一遍；
     顺带查几条我们明确约定过的红线（不许外网依赖、不许阻塞式弹窗、
     不许把 CSS 注释写坏导致令牌块被吞、不许把身份判断又做回前端开关）。

   用法：node backend/tools/ui_selfcheck.mjs backend/ui
   退出码：0 = 全部通过；1 = 有失败项
   ===================================================================== */

import fs from 'node:fs';
import path from 'node:path';

const uiDir = path.resolve(process.argv[2] || 'backend/ui');
// 走公共骨架的七个页面
const pages = ['index.html', 'chat.html', 'repair.html', 'tickets.html', 'decide.html', 'kb.html', 'ops.html'];
// 登录页是特例：它是"进系统之前"的页面，不需要顶栏/导航，所以单独校验
const special = 'login.html';

let pass = 0, fail = 0;
function check(cond, label, detail) {
  if (cond) { pass++; console.log('  [通过] ' + label + (detail ? ' —— ' + detail : '')); }
  else { fail++; console.log('  [失败] ' + label + (detail ? ' —— ' + detail : '')); }
}

function read(f) { return fs.readFileSync(path.join(uiDir, f), 'utf8'); }
function inlineScripts(html) {
  return [...html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]);
}
// 把"某个文件用到的样式类"收进来：base.css + 该页自己的 <style> 块
function classesOf(text) {
  return [...text.matchAll(/\.([a-zA-Z][\w-]*)/g)].map(m => m[1]);
}
// 页面上有 <link rel="icon"> 即可，data: 占位和真实 PNG 都算
function hasFavicon(html) {
  return /<link[^>]+rel=["']icon["'][^>]*>/i.test(html);
}

console.log('界面自检目录：' + uiDir);

// ---------- 1. 每个页面的内联脚本语法与通用红线 ----------
for (const f of pages) {
  if (!fs.existsSync(path.join(uiDir, f))) { check(false, f + ' 存在', '文件缺失'); continue; }
  const html = read(f);

  const inline = inlineScripts(html);
  let syntaxOk = true, msg = '';
  for (const [i, code] of inline.entries()) {
    try { new Function(code); }
    catch (e) { syntaxOk = false; msg = '内联脚本#' + (i + 1) + '：' + e.message; break; }
  }
  check(syntaxOk, f + ' 内联脚本语法', msg || (inline.length + ' 段脚本可解析'));

  check(/assets\/app\.js/.test(html), f + ' 引用了公共脚本');
  check(hasFavicon(html), f + ' 有 favicon');
  check(!/https?:\/\/(cdn|unpkg|jsdelivr|cdnjs)/i.test(html), f + ' 无外网依赖（离线可渲染）');
  check(!/(^|[^\w.])(alert|confirm)\s*\(|window\.(alert|confirm)\s*\(/.test(html),
        f + ' 未使用阻塞式弹窗（alert/confirm）');
  check(!/getContext\(/.test(html) || /<canvas/.test(html), f + ' 未把 canvas 方法用在非 canvas 元素上');
  check(/<aside class="nav"><\/aside>/.test(html) || /class="nav"/.test(html), f + ' 有导航挂载点');
  check(/App\.renderShell\(/.test(html), f + ' 调用了公共骨架 renderShell');
}

// ---------- 2. 登录页（特例，逐条查它该有的东西） ----------
{
  const f = special;
  if (!fs.existsSync(path.join(uiDir, f))) {
    check(false, f + ' 存在', '文件缺失');
  } else {
    const html = read(f);
    const inline = inlineScripts(html);
    let syntaxOk = true, msg = '';
    for (const [i, code] of inline.entries()) {
      try { new Function(code); }
      catch (e) { syntaxOk = false; msg = '内联脚本#' + (i + 1) + '：' + e.message; break; }
    }
    check(syntaxOk, f + ' 内联脚本语法', msg || (inline.length + ' 段脚本可解析'));
    check(/assets\/base\.css/.test(html), f + ' 引用了公共样式 base.css');
    check(!/<script[^>]+src=["'][^"']*assets\/app\.js/i.test(html), f + ' 不引用公共骨架（登录页没有顶栏/导航）');
    check(/id="uid"/.test(html) && /id="pwd"/.test(html) && /type="password"/.test(html),
          f + ' 有账号与密码输入框');
    check(/\/api\/login/.test(html), f + ' 调用了登录接口 /api/login');
    check(/nextTarget|next=/.test(html), f + ' 登录后能回到原来要去的页面（next 参数）');
    // 主题偏好存在 localStorage 是允许的；身份/口令/令牌一律不许存前端
    const noTheme = html.split('\n').filter(line => !/campus-theme|THEME_KEY/.test(line)).join('\n');
    check(!/localStorage\s*\.|sessionStorage\s*\./.test(noTheme), f + ' 不在前端存身份或密码',
          '（只允许 localStorage 存主题偏好 campus-theme）');
    check(!/https?:\/\/(cdn|unpkg|jsdelivr|cdnjs)/i.test(html), f + ' 无外网依赖（离线可渲染）');
    check(!/(^|[^\w.])(alert|confirm)\s*\(|window\.(alert|confirm)\s*\(/.test(html),
          f + ' 未使用阻塞式弹窗（alert/confirm）');
    check(hasFavicon(html), f + ' 有 favicon');
  }
}

// ---------- 3. 公共脚本与样式 ----------
const appJs = path.join(uiDir, 'assets', 'app.js');
const cssFile = path.join(uiDir, 'assets', 'base.css');

let appJsText = '';
try {
  appJsText = fs.readFileSync(appJs, 'utf8');
  new Function(appJsText);
  check(true, 'assets/app.js 语法');
} catch (e) { check(false, 'assets/app.js 语法', e.message); }

const css = fs.readFileSync(cssFile, 'utf8');
const open = (css.match(/\/\*/g) || []).length;
const close = (css.match(/\*\//g) || []).length;
check(open === close, 'base.css 注释开闭配平（注释写坏会吞掉后面的规则）', open + ' 开 / ' + close + ' 闭');
check(/:root\s*\{/.test(css), 'base.css 保留 :root 令牌块');
check(!/transition\s*:\s*all/.test(css), 'base.css 没有 transition: all');
check(/focus-visible/.test(css), 'base.css 有键盘焦点样式');

// ---------- 4. 身份只能来自登录账号（不许在前端做身份开关） ----------
{
  const all = pages.concat([special]).filter(f => fs.existsSync(path.join(uiDir, f))).map(read).join('\n');
  check(!/roleSeg/.test(all) && !/roleSeg/.test(appJsText),
        '界面上没有"身份开关"控件（身份只由登录账号决定）',
        '全站已无 roleSeg / 学生端·管理端 切换控件');
  check(/\/api\/me/.test(appJsText), 'app.js 通过 /api/me 取当前身份');
  check(/\/api\/logout/.test(appJsText), 'app.js 提供退出登录');
  check(!/localStorage\.getItem\('campus_role'\)/.test(appJsText),
        '前端不再把角色存在 localStorage（那等于谁都能改）');
}

// ---------- 5. 页面里用到的类名是否都有样式（漏写样式会变成"裸样式"观感） ----------
const knownDynamic = new Set(['clickable', 'thumb', 'thumb-big', 'bubble', 'tags', 'kv', 'data', 'mono',
  'num', 'num-t', 'hint', 'err', 'empty', 'result', 'banner',
  // 结构类：本身不写样式，由父级栅格或全局 td/tr 规则承担
  'sec', 'cell', 'cond', 'expandable', 'dt-main', 'dt-side']);
for (const f of pages.concat([special])) {
  if (!fs.existsSync(path.join(uiDir, f))) continue;
  const html = read(f);
  // 样式来源：公共 base.css + 该页自己的 <style>（登录页的版式就写在页面里）
  const own = [...html.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map(m => m[1]).join('\n');
  const cssClasses = new Set(classesOf(css).concat(classesOf(own)));
  // 只校验"静态写死"的 class 值；含 ' 或 + 的是脚本拼出来的，
  // 单独统计出来人工确认（静态扫描无法判断它们到底会拼成什么）
  const used = new Set();
  let dynamic = 0;
  for (const m of html.matchAll(/class="([^"]*)"/g)) {
    const v = m[1];
    if (/['+]/.test(v)) { dynamic++; continue; }
    v.split(/\s+/).filter(Boolean).forEach(c => used.add(c));
  }
  const missing = [...used].filter(c => !cssClasses.has(c) && !knownDynamic.has(c));
  check(missing.length === 0, f + ' 用到的类名都有对应样式',
        (missing.length ? '未定义：' + missing.join(', ') : used.size + ' 个静态类名均有样式') +
        '；另有 ' + dynamic + ' 处脚本拼接的类名（人工确认）');
}

console.log('\n总计：通过 ' + pass + ' 项，失败 ' + fail + ' 项');
process.exit(fail === 0 ? 0 : 1);
