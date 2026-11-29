#!/usr/bin/env node
// 用本机 Chrome / Edge 的无头模式给页面截图：多个宽度 × 亮/暗色，外加 hover 和键盘焦点状态的局部放大图。
// 不需要装 npm 包（Node 22 以上自带 WebSocket）。
//
// 用法：
//   node shoot.mjs site/index.html --out design/shots/r1
//   node shoot.mjs http://localhost:5173 --out design/shots/r1 --hover ".cta" --hover "nav a" --tab 1,4
//   node shoot.mjs page.html --widths 390,1280 --schemes light --wait 1200
//   node shoot.mjs page.html --click ".copy" --click "#menu-toggle"     点击前后各截一张
// 输出：
//   <宽>-<light|dark>-fold.png         首屏
//   <宽>-<light|dark>-full.png         整页（最高 --max-height 像素）
//   state-<宽>-<亮暗>-hover<N>-before.png / -after.png、state-<宽>-<亮暗>-tab<N>.png、
//   state-<宽>-<亮暗>-click<N>-before.png / -after.png   局部，默认 2 倍
//   顺序是悬停 → Tab → 点击；点击会改变页面状态，多个 --click 按给出的顺序依次点（可以先点开菜单再点菜单项）。
//   点了以后页面跳转的，脚本会提醒并重新打开原页面；所以别拿它点普通链接。
//   <宽>-<light|dark>-fold-mask.png    遮字版首屏：每行字盖成色块，只看版面的明暗块面和层级（三秒测试用）
//   summary.json                       每组的横向溢出、溢出元素、控制台错误，以及 lint（可读性提示）：
//                                      文字对比度（按 WCAG：普通字 4.5:1，24px 以上或 18.66px 以上粗体 3:1；
//                                      底下是图片、渐变的跳过）、小于 12px 的字、正文行高过紧（中文 <1.4 倍，
//                                      其他 <1.3 倍）、首屏停在透明状态的内容、375 这类窄屏上输入框字号 <16px、
//                                      点开的弹窗里按钮要滚动才够得着、同一层里的字和框左边缘差 2–6px 没对齐
//   review-board-light.png / -dark.png 评审总图：这一模式下所有宽度的三秒测试图（首屏缩小 + 遮字版）、
//                                      首屏、整页和交互状态拼成一张，给用户看初稿、给评审先看总图，都用它
//                                      （--no-board 不生成）
// 找不到浏览器时设环境变量 CHROME_PATH。
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const HELP = `用法: node shoot.mjs <网址或 html 文件> [--out 目录] [--widths 375,768,1440] [--schemes light,dark]
  [--height 900] [--wait 600] [--hover 选择器 ...] [--tab 1,3] [--click 选择器 ...] [--click-wait 500]
  [--max-height 12000] [--state-scale 2] [--reduced-motion] [--no-board]
迭代时只截受影响的宽度和模式，例如 --widths 1440 --schemes light；全套只在送评审前和最后确认时截。`;

function parseArgs(argv) {
  const o = { widths: '375,768,1440', schemes: 'light,dark', height: 900, wait: 600, out: 'shots', hover: [], tab: '',
    click: [], clickWait: 500, maxHeight: 12000, stateScale: 2, reducedMotion: false };
  const pos = [];
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    const v = () => argv[++i];
    if (k === '--out') o.out = v();
    else if (k === '--widths') o.widths = v();
    else if (k === '--schemes') o.schemes = v();
    else if (k === '--height') o.height = +v();
    else if (k === '--wait') o.wait = +v();
    else if (k === '--hover') o.hover.push(v());
    else if (k === '--tab') o.tab = v();
    else if (k === '--click') o.click.push(v());
    else if (k === '--click-wait') o.clickWait = +v();
    else if (k === '--max-height') o.maxHeight = +v();
    else if (k === '--state-scale') o.stateScale = +v();
    else if (k === '--reduced-motion') o.reducedMotion = true;
    else if (k === '--no-board') o.noBoard = true;
    else if (k === '-h' || k === '--help') o.help = true;
    else pos.push(k);
  }
  o.target = pos[0];
  return o;
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

function toUrl(t) {
  if (existsSync(t)) return pathToFileURL(resolve(t)).href;
  if (/^[a-z][a-z0-9+.-]*:/i.test(t)) return t;
  if (/^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?/.test(t)) return 'http://' + t;
  throw new Error('找不到文件，也不像网址：' + t);
}

function findChrome() {
  const L = process.env.LOCALAPPDATA;
  const PF = process.env.PROGRAMFILES || 'C:/Program Files';
  const PF86 = process.env['PROGRAMFILES(X86)'] || 'C:/Program Files (x86)';
  return [process.env.CHROME_PATH,
    join(PF, 'Google/Chrome/Application/chrome.exe'), join(PF86, 'Google/Chrome/Application/chrome.exe'),
    L && join(L, 'Google/Chrome/Application/chrome.exe'),
    join(PF86, 'Microsoft/Edge/Application/msedge.exe'), join(PF, 'Microsoft/Edge/Application/msedge.exe'),
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
  ].find(p => p && existsSync(p));
}

function launch(chrome) {
  const dir = mkdtempSync(join(tmpdir(), 'shoot-'));
  const proc = spawn(chrome, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${dir}`,
    '--no-first-run', '--no-default-browser-check', '--hide-scrollbars', '--force-color-profile=srgb',
    '--mute-audio', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
  return new Promise((res, rej) => {
    let buf = '';
    const t = setTimeout(() => rej(new Error('浏览器 20 秒内没有打开调试端口')), 20000);
    proc.stderr.on('data', d => {
      buf += d;
      const m = buf.match(/DevTools listening on (ws:\/\/\S+)/);
      if (m) { clearTimeout(t); res({ proc, dir, ws: m[1] }); }
    });
    proc.on('exit', code => { clearTimeout(t); rej(new Error('浏览器启动后退出了，代码 ' + code)); });
  });
}

class CDP {
  constructor(ws) {
    this.ws = ws; this.id = 0; this.pending = new Map(); this.listeners = new Set();
    ws.addEventListener('message', e => {
      const m = JSON.parse(typeof e.data === 'string' ? e.data : e.data.toString());
      if (m.id && this.pending.has(m.id)) {
        const { res, rej, method } = this.pending.get(m.id);
        this.pending.delete(m.id);
        if (m.error) rej(new Error(`${method}: ${m.error.message}`)); else res(m.result);
      } else for (const l of this.listeners) l(m);
    });
  }
  send(method, params = {}, sessionId) {
    const id = ++this.id;
    const msg = { id, method, params };
    if (sessionId) msg.sessionId = sessionId;
    this.ws.send(JSON.stringify(msg));
    return new Promise((res, rej) => this.pending.set(id, { res, rej, method }));
  }
  on(fn) { this.listeners.add(fn); return () => this.listeners.delete(fn); }
  once(method, sessionId, timeout = 45000) {
    return new Promise((res, rej) => {
      const off = this.on(m => {
        if (m.method === method && (!sessionId || m.sessionId === sessionId)) { off(); clearTimeout(t); res(m.params); }
      });
      const t = setTimeout(() => { off(); rej(new Error('等待超时：' + method)); }, timeout);
    });
  }
}

function connect(url) {
  return new Promise((res, rej) => {
    const ws = new WebSocket(url);
    ws.addEventListener('open', () => res(new CDP(ws)));
    ws.addEventListener('error', () => rej(new Error('连不上浏览器调试端口')));
  });
}

async function evaluate(c, s, expression) {
  const r = await c.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true }, s);
  if (r.exceptionDetails) throw new Error('页面脚本出错：' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
  return r.result.value;
}

async function openPage(c, w, h, scheme, o) {
  const { targetId } = await c.send('Target.createTarget', { url: 'about:blank' });
  const { sessionId: s } = await c.send('Target.attachToTarget', { targetId, flatten: true });
  const errors = [];
  const off = c.on(m => {
    if (m.sessionId !== s) return;
    const p = m.params;
    if (m.method === 'Runtime.exceptionThrown') errors.push('异常：' + (p.exceptionDetails.exception?.description || p.exceptionDetails.text).split('\n')[0]);
    if (m.method === 'Runtime.consoleAPICalled' && p.type === 'error') errors.push('console.error：' + p.args.map(a => a.value ?? a.description ?? '').join(' '));
    if (m.method === 'Log.entryAdded' && p.entry.level === 'error') errors.push(`${p.entry.source}：${p.entry.text}${p.entry.url ? ' ' + p.entry.url : ''}`);
  });
  await c.send('Page.enable', {}, s);
  await c.send('Runtime.enable', {}, s);
  await c.send('Log.enable', {}, s);
  await c.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 600 }, s);
  const features = [{ name: 'prefers-color-scheme', value: scheme }];
  if (o.reducedMotion) features.push({ name: 'prefers-reduced-motion', value: 'reduce' });
  await c.send('Emulation.setEmulatedMedia', { features }, s);
  return { s, targetId, errors, off };
}

async function load(c, s, url, wait) {
  const loaded = c.once('Page.loadEventFired', s);
  const nav = await c.send('Page.navigate', { url }, s);
  if (nav.errorText) throw new Error('打不开页面：' + nav.errorText);
  await loaded;
  await evaluate(c, s, 'document.fonts ? document.fonts.ready.then(() => true) : true');
  await sleep(wait);
}

const OVERFLOW = `(() => {
  const de = document.documentElement, cw = de.clientWidth, off = [];
  const name = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') +
    (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\\s+/).slice(0, 2).join('.') : '');
  if (de.scrollWidth > cw + 1 && document.body) {
    for (const el of document.body.querySelectorAll('*')) {
      const r = el.getBoundingClientRect();
      if (r.width && r.right > cw + 1 && !off.some(o => o.el.contains(el))) off.push({ el, r });
      if (off.length >= 8) break;
    }
  }
  return { scrollWidth: de.scrollWidth, clientWidth: cw,
    scrollHeight: Math.max(de.scrollHeight, document.body ? document.body.scrollHeight : 0),
    offenders: off.map(o => name(o.el) + '（右边到 ' + Math.round(o.r.right) + 'px）') };
})()`;

// 在页面里运行：整个函数转成字符串传进去，所以不能用到函数外面的任何变量。
// mode：'lint' 可读性检查；'dialog' 检查点开的弹窗；'mask' 盖上遮字层；'unmask' 去掉遮字层。
function pageTools(mode, opt) {
  const ID = '__shoot_mask';
  if (mode === 'unmask') {
    document.getElementById(ID)?.remove(); document.getElementById(ID + '_css')?.remove();
    for (const el of document.querySelectorAll('[data-shoot-mask]')) el.removeAttribute('data-shoot-mask');
    return true;
  }
  if (!document.body) return mode === 'lint' ? { issues: [], notes: [] } : mode === 'dialog' ? [] : 0;
  const vw = innerWidth, vh = innerHeight;
  const name = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') +
    (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const clip = s => { s = (s || '').replace(/\s+/g, ' ').trim(); return s.length > 16 ? s.slice(0, 16) + '…' : s; };
  const vis = el => !el.checkVisibility || el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  const styles = new Map();
  const st = el => { let s = styles.get(el); if (!s) styles.set(el, s = getComputedStyle(el)); return s; };
  // 颜色统一画到 1 像素的 canvas 上再读回来，oklch、color-mix 这类写法也能换算成 sRGB
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const cx = cv.getContext('2d', { willReadFrequently: true });
  const colors = new Map();
  const rgba = c => {
    if (colors.has(c)) return colors.get(c);
    cx.clearRect(0, 0, 1, 1); cx.fillStyle = '#000'; cx.fillStyle = c; cx.fillRect(0, 0, 1, 1);
    const d = cx.getImageData(0, 0, 1, 1).data, v = [d[0], d[1], d[2], d[3] / 255];
    colors.set(c, v); return v;
  };
  const over = (t, b) => { const a = t[3]; return [t[0] * a + b[0] * (1 - a), t[1] * a + b[1] * (1 - a), t[2] * a + b[2] * (1 - a), 1]; };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const meta = document.querySelector('meta[name="color-scheme"]')?.content || '';
  const darkCanvas = /dark/.test(getComputedStyle(document.documentElement).colorScheme + ' ' + meta) && matchMedia('(prefers-color-scheme: dark)').matches;
  const base = darkCanvas ? [18, 18, 18, 1] : [255, 255, 255, 1];
  const all = [...document.body.querySelectorAll('*')];
  let media = null;
  const mediaBoxes = () => media || (media = all
    .filter(el => (/^(IMG|VIDEO|CANVAS|PICTURE|IFRAME|OBJECT|EMBED)$/.test(el.tagName) || st(el).backgroundImage !== 'none') && vis(el))
    .map(el => ({ el, r: el.getBoundingClientRect() })).filter(m => m.r.width > 0 && m.r.height > 0));
  // 文字底下的实际底色；底下有图片、视频、背景图或渐变时算不准，返回 null（跳过，不报）
  const bgOf = (el, px, py) => {
    const layers = []; let opaque = null;
    for (let p = el; p; p = p.parentElement) {
      const s = st(p);
      if (s.backgroundImage !== 'none' || /^(IMG|VIDEO|CANVAS)$/.test(p.tagName)) return null;
      const c = rgba(s.backgroundColor);
      if (c[3] > 0) layers.push(c);
      if (c[3] >= 0.99) { opaque = p; break; }
    }
    for (const m of mediaBoxes()) {
      if (m.el === el || el.contains(m.el) || m.el.contains(el)) continue;
      if (opaque && !opaque.contains(m.el)) continue;
      if (px >= m.r.left && px <= m.r.right && py >= m.r.top && py <= m.r.bottom) return null;
    }
    let col = opaque ? layers.pop() : base;
    for (let i = layers.length - 1; i >= 0; i--) col = over(layers[i], col);
    return col;
  };
  const textColor = s => { const f = rgba(s.webkitTextFillColor || s.color); return f[3] === 0 ? null : f; };
  const range = document.createRange();
  const SKIP = /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|TITLE|OPTION|TEXTAREA)$/;

  if (mode === 'dialog') {
    const out = [];
    const dialogs = [...document.querySelectorAll('dialog[open],[role="dialog"],[role="alertdialog"],[aria-modal="true"]')]
      .filter(d => vis(d) && d.getBoundingClientRect().height > 0);
    for (const d of dialogs) {
      if (!d.querySelector('input:not([type=hidden]),textarea,select,[contenteditable="true"],[contenteditable=""]')) continue;
      const btns = [...d.querySelectorAll('button,input[type=submit],input[type=button],[role="button"]')]
        .filter(b => vis(b) && b.getBoundingClientRect().width > 0);
      const b = btns.find(x => x.getAttribute('type') === 'submit') || btns[btns.length - 1];
      if (!b) continue;
      const r = b.getBoundingClientRect();
      let cut = r.top < 0 || r.bottom > vh + 1;
      for (let p = b.parentElement; p && !cut; p = p.parentElement) {
        if (/(auto|scroll|hidden|clip)/.test(st(p).overflowY)) {
          const pr = p.getBoundingClientRect();
          if (r.bottom > pr.bottom + 1 || r.top < pr.top - 1) cut = true;
        }
        if (p === d) break;
      }
      if (cut) out.push(`弹窗 ${name(d)} 的按钮「${clip(b.innerText || b.value || b.getAttribute('aria-label'))}」在视口或弹窗的滚动区外面，要滚动才够得着`);
    }
    return out;
  }

  if (mode === 'mask') {
    document.getElementById(ID)?.remove();
    const layer = document.createElement('div');
    layer.id = ID;
    layer.style.cssText = 'position:fixed;left:0;top:0;width:100vw;height:100vh;z-index:2147483647;pointer-events:none;overflow:hidden';
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let count = 0;
    const block = (r, col) => {
      const d = document.createElement('div');
      d.style.cssText = `position:absolute;left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px;` +
        `background:rgb(${col.slice(0, 3).map(Math.round).join(',')});border-radius:2px`;
      layer.appendChild(d); count++;
    };
    while (walker.nextNode() && count < 6000) {
      const t = walker.currentNode, el = t.parentElement;
      if (!t.data.trim() || !el || SKIP.test(el.tagName) || !vis(el)) continue;
      range.selectNodeContents(t);
      let col = null;
      for (const r of range.getClientRects()) {
        if (r.width < 1 || r.height < 1 || r.bottom <= 0 || r.top >= vh || r.right <= 0 || r.left >= vw) continue;
        const hit = document.elementFromPoint(Math.min(vw - 1, Math.max(0, r.left + r.width / 2)), Math.min(vh - 1, Math.max(0, r.top + r.height / 2)));
        if (hit && hit !== el && !el.contains(hit) && !hit.contains(el)) continue;   // 被别的东西盖住了
        if (!col) {
          const fg = textColor(st(el)), bg = bgOf(el, r.left + r.width / 2, r.top + r.height / 2);
          if (!fg) col = [128, 128, 128];
          else if (!bg) col = fg;
          else { const c = over(fg, bg); col = c.map((v, i) => v * 0.7 + bg[i] * 0.3); }
        }
        block(r, col);
      }
    }
    // 输入框、下拉框里的字不是文本节点：按字的实际宽度在内容区里盖一块
    for (const el of document.querySelectorAll('input,select,textarea')) {
      if (el.matches('input[type=checkbox],input[type=radio],input[type=range],input[type=hidden],input[type=color],input[type=file],input[type=image]') || !vis(el)) continue;
      const s = st(el), sel = el.tagName === 'SELECT';
      const txt = sel ? (el.options[el.selectedIndex] || {}).text : (el.value || el.placeholder);
      if (!txt || !txt.trim()) continue;
      const r = el.getBoundingClientRect();
      if (!r.width || r.bottom <= 0 || r.top >= vh) continue;
      const pl = parseFloat(s.paddingLeft) + parseFloat(s.borderLeftWidth), pr = parseFloat(s.paddingRight) + parseFloat(s.borderRightWidth);
      cx.font = s.font || `${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;
      const fs = parseFloat(s.fontSize), w = Math.min(cx.measureText(txt.split('\n')[0]).width, r.width - pl - pr);
      const fg = el.value || sel ? textColor(s) : rgba(getComputedStyle(el, '::placeholder').color);
      const bg = bgOf(el, r.left + r.width / 2, r.top + r.height / 2);
      const col = !fg ? [128, 128, 128] : !bg ? fg : over(fg, bg).map((v, i) => v * 0.7 + bg[i] * 0.3);
      const top = el.tagName === 'TEXTAREA' ? r.top + parseFloat(s.paddingTop) + parseFloat(s.borderTopWidth) : r.top + (r.height - fs * 1.2) / 2;
      block({ left: r.left + pl, top, width: w, height: fs * 1.2 }, col);
    }
    // ::before / ::after 里的字（计数器序号、引号、图标字）：伪元素的字变透明，底色涂成字色
    let pseudo = 0;
    for (const el of all) {
      for (const which of ['::before', '::after']) {
        const ps = getComputedStyle(el, which), ct = ps.content;
        if (!ct || ct === 'none' || ct === 'normal' || ps.display === 'none') continue;
        if (!/counter|attr\(|"[^"\s]|'[^'\s]/.test(ct)) continue;
        el.setAttribute('data-shoot-mask', (el.getAttribute('data-shoot-mask') || '') + which.slice(2, 3));
        pseudo++;
      }
    }
    if (pseudo) {
      const css = document.createElement('style');
      css.id = ID + '_css';
      css.textContent = '[data-shoot-mask*="b"]::before,[data-shoot-mask*="a"]::after{-webkit-text-fill-color:transparent!important;' +
        'text-shadow:none!important;background:currentColor!important;border-radius:2px;' +
        // 只缩伪元素自己的框（网格、弹性布局里被拉伸的那种），不影响别的元素的位置
        'align-self:start!important;justify-self:start!important;width:fit-content!important;height:auto!important}';
      document.head.appendChild(css);
      count += pseudo;
    }
    document.documentElement.appendChild(layer);
    return count;
  }

  // mode === 'lint'
  const groups = new Map();
  const add = (kind, key, msg) => { const k = kind + '|' + key, g = groups.get(k); if (g) g.n++; else groups.set(k, { kind, msg, n: 1 }); };
  const seen = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let checked = 0;
  while (walker.nextNode() && checked < 5000) {
    const t = walker.currentNode, el = t.parentElement;
    if (!t.data.trim() || !el || seen.has(el) || SKIP.test(el.tagName)) continue;
    seen.add(el); checked++;
    if (!vis(el)) continue;
    range.selectNodeContents(t);
    const rects = [...range.getClientRects()].filter(r => r.width > 0.5 && r.height > 0.5);
    if (!rects.length) continue;
    const s = st(el), fs = parseFloat(s.fontSize), fw = parseInt(s.fontWeight, 10) || 400, txt = t.data;
    if (fs < 12 && txt.trim().length >= 2 && !el.closest('sup,sub'))
      add('small', name(el) + fs, `字号 ${+fs.toFixed(1)}px（小于 12px）：${name(el)}「${clip(txt)}」`);
    if (!el.closest(':disabled,[aria-disabled="true"],[inert],[aria-hidden="true"]') && !(parseFloat(s.webkitTextStrokeWidth) > 0)) {
      const fg = textColor(s), r0 = rects[0], bg = fg && bgOf(el, r0.left + r0.width / 2, r0.top + r0.height / 2);
      if (bg) {
        const cr = ratio(over(fg, bg), bg), need = fs >= 24 || (fs >= 18.66 && fw >= 700) ? 3 : 4.5;
        if (cr < need) add('contrast', name(el) + cr.toFixed(1), `文字对比度 ${cr.toFixed(2)}:1（要 ≥${need}:1）：${name(el)}「${clip(txt)}」`);
      }
    }
    // 正文行高：只看 22px 以下、够长、真的排成了两行以上的段落；行距按实际行与行的间隔量，不读 CSS 的 line-height
    if (fs <= 22) {
      const body = el.textContent, cjk = (body.match(/[㐀-鿿豈-﫿]/g) || []).length;
      if (cjk >= 30 || body.trim().length >= 60) {
        const tops = [];
        for (const n of el.childNodes) if (n.nodeType === 3 && n.data.trim()) { range.selectNodeContents(n); for (const r of range.getClientRects()) if (r.width > 0.5) tops.push(r.top); }
        tops.sort((a, b) => a - b);
        const lines = tops.filter((v, i) => i === 0 || v - tops[i - 1] > 2);
        if (lines.length >= 2) {
          const gaps = lines.slice(1).map((v, i) => v - lines[i]).sort((a, b) => a - b);
          const lh = gaps[Math.floor(gaps.length / 2)] / fs, need = cjk >= 30 ? 1.4 : 1.3;
          if (lh < need - 0.02) add('tight', name(el) + lh.toFixed(2), `正文行高 ${lh.toFixed(2)} 倍字号（${cjk >= 30 ? '中文' : '西文'}要 ≥${need}）：${name(el)}「${clip(body)}」`);
        }
      }
    }
  }
  // 输入框的占位文字
  for (const el of document.querySelectorAll('input[placeholder],textarea[placeholder]')) {
    if (el.value || el.disabled || !vis(el)) continue;
    const r = el.getBoundingClientRect(); if (!r.width) continue;
    const fg = rgba(getComputedStyle(el, '::placeholder').color), bg = bgOf(el, r.left + r.width / 2, r.top + r.height / 2);
    if (!bg || fg[3] === 0) continue;
    const cr = ratio(over(fg, bg), bg);
    if (cr < 4.5) add('contrast', name(el) + 'ph' + cr.toFixed(1), `占位文字对比度 ${cr.toFixed(2)}:1（要 ≥4.5:1）：${name(el)}「${clip(el.placeholder)}」`);
  }
  // 停在透明状态的内容：首屏里的报问题，首屏以下的只记个数（多半是滚动出场还没触发）
  const ghosts = []; let below = 0;
  for (const el of all) {
    const s = st(el);
    if (!(parseFloat(s.opacity) <= 0.05) || s.visibility !== 'visible' || s.display === 'none' || s.pointerEvents === 'none') continue;
    if (el.closest('[role="tooltip"],[aria-hidden="true"],[hidden]') || ghosts.some(g => g.contains(el))) continue;
    const r = el.getBoundingClientRect();
    if (r.width * r.height < 400 || r.right <= 0 || r.left >= vw) continue;
    const txt = (el.innerText || '').trim();
    if (txt.length < 2 && !/^(IMG|VIDEO|CANVAS|SVG|PICTURE)$/i.test(el.tagName) && !el.querySelector('img,video,canvas,svg')) continue;
    ghosts.push(el);
    if (r.bottom > 0 && r.top < vh) add('ghost', name(el), `首屏有内容停在透明状态（出场动画可能没触发，或者 --wait 太短）：${name(el)}「${clip(txt)}」`);
    else below++;
  }
  // 窄屏上的输入框：字号小于 16px 时，iOS 聚焦会自动放大页面
  if (opt.width <= 480) {
    for (const el of document.querySelectorAll('input,textarea,select,[contenteditable]')) {
      if (el.matches('input[type=checkbox],input[type=radio],input[type=range],input[type=button],input[type=submit],input[type=reset],input[type=file],input[type=color],input[type=hidden],input[type=image],[contenteditable="false"]')) continue;
      if (el.disabled || el.readOnly || !vis(el) || !el.getBoundingClientRect().width) continue;
      const fs = parseFloat(st(el).fontSize);
      if (fs < 16) add('input', name(el) + fs, `窄屏上输入框字号 ${+fs.toFixed(1)}px（<16px，iOS 聚焦时会放大页面）：${name(el)}`);
    }
  }
  // 左边缘差几像素：按所在的“框”分组比较。框是有底色、左边框或阴影、又不是通栏的元素（卡片、按钮、面板）；
  // 框里的字只和同一个框里的字比，框自己的左边缘拿到外面一层去比。通栏色带不算框，免得各节分开比。
  const boxed = new Map();
  const isBoxed = el => {
    if (boxed.has(el)) return boxed.get(el);
    const s = st(el), w = el.getBoundingClientRect().width;
    const v = w > 0 && w < vw * 0.95 && (rgba(s.backgroundColor)[3] > 0 || s.backgroundImage !== 'none' || s.boxShadow !== 'none' ||
      (parseFloat(s.borderLeftWidth) > 0 && s.borderLeftStyle !== 'none' && rgba(s.borderLeftColor)[3] > 0));
    boxed.set(el, v); return v;
  };
  const boxOf = el => { for (let p = el.parentElement; p; p = p.parentElement) if (isBoxed(p)) return p; return null; };
  const lefts = new Map();   // 框 → Map(x → 元素)
  const put = (box, x, el) => { if (!lefts.has(box)) lefts.set(box, new Map()); const m = lefts.get(box); if (!m.has(x)) m.set(x, el); };
  for (const el of all) {
    const s = st(el);
    if (/^(inline|contents|none)$/.test(s.display) || !vis(el)) continue;
    if (/^(block|flex|grid|table|list-item|flow-root)$/.test(s.display) && (isBoxed(el) || /^(IMG|VIDEO|CANVAS|PICTURE)$/.test(el.tagName))) {
      const r = el.getBoundingClientRect();
      if (r.width >= 40 && r.height >= 8) put(boxOf(el), Math.round(r.left + scrollX), el);
    }
    if (!/^(left|start|justify|-webkit-left)$/.test(s.textAlign) || s.direction === 'rtl' || parseFloat(s.textIndent)) continue;
    const first = [...el.childNodes].find(n => (n.nodeType === 3 && n.data.trim()) || n.nodeType === 1);
    if (!first || first.nodeType !== 3) continue;
    range.selectNodeContents(first);
    const r = range.getClientRects()[0];
    if (!r || r.width < 1) continue;
    put(isBoxed(el) ? el : boxOf(el), Math.round(r.left + scrollX), el);
  }
  for (const m of lefts.values()) {
    const xs = [...m.keys()].sort((a, b) => a - b);
    for (let i = 1; i < xs.length; i++) {
      const d = xs[i] - xs[i - 1];
      if (d >= 2 && d <= 6) add('align', xs[i - 1] + '-' + xs[i], `左边缘 x=${xs[i - 1]}（${name(m.get(xs[i - 1]))}）和 x=${xs[i]}（${name(m.get(xs[i]))}）只差 ${d}px，看是不是该对齐`);
    }
  }
  const issues = [];
  for (const kind of ['ghost', 'contrast', 'small', 'tight', 'input', 'align']) {
    const g = [...groups.values()].filter(x => x.kind === kind);
    for (const x of g.slice(0, 6)) issues.push(x.msg + (x.n > 1 ? `（同样的共 ${x.n} 处）` : ''));
    if (g.length > 6) issues.push(`……同类还有 ${g.length - 6} 组，见页面`);
  }
  const notes = below ? [`整页图里有 ${below} 块内容是透明的（多半是滚动出场还没触发；整页图上看不到它们，不一定是页面的问题）`] : [];
  return { issues, notes };
}

const page = (c, s, mode, opt = {}) => evaluate(c, s, `(${pageTools.toString()})(${JSON.stringify(mode)}, ${JSON.stringify(opt)})`);

async function shot(c, s, file, clip) {
  const p = { format: 'png', captureBeyondViewport: !!clip };
  if (clip) p.clip = clip;
  const { data } = await c.send('Page.captureScreenshot', p, s);
  writeFileSync(file, Buffer.from(data, 'base64'));
  return file;
}

async function rectOf(c, s, elExpr) {
  return evaluate(c, s, `(() => { const el = ${elExpr}; if (!el) return null;
    el.scrollIntoView({ block: 'center', inline: 'nearest' }); const r = el.getBoundingClientRect();
    return { x: r.left, y: r.top, w: r.width, h: r.height, sx: scrollX, sy: scrollY,
      label: el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + ' ' +
        (el.tagName === 'SELECT' ? (el.options[el.selectedIndex] || {}).text || '' : (el.innerText || el.getAttribute('aria-label') || ''))
          .replace(/\\s+/g, ' ').trim().slice(0, 40) }; })()`);
}

function clipAround(r, pad, scale, w) {
  const x = Math.max(0, r.x + r.sx - pad), y = Math.max(0, r.y + r.sy - pad);
  return { x, y, width: Math.max(1, Math.min(r.w + pad * 2, w - x)), height: Math.max(1, r.h + pad * 2), scale };
}

// 评审总图：每个模式一张，用同一个无头浏览器把截图排进一个 HTML 页面再截下来，不需要额外的图片库
async function makeBoards(c, out, summary, schemes) {
  const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
  const foldW = w => (w >= 1000 ? 620 : w >= 700 ? 380 : 220);
  const fullW = w => (w >= 1000 ? 420 : w >= 700 ? 280 : 180);
  const glanceW = w => (w >= 1000 ? 480 : w >= 700 ? 300 : 180);
  const made = [];
  for (const scheme of schemes) {
    const group = summary.shots.filter(s => s.scheme === scheme);
    if (!group.length) continue;
    const fig = (src, w, cap) => `<figure><img src="${esc(src)}" style="width:${w}px"><figcaption>${esc(cap)}</figcaption></figure>`;
    const glance = group.filter(s => s.files.includes(`${s.width}-${scheme}-fold-mask.png`))
      .map(s => fig(`${s.width}-${scheme}-fold.png`, glanceW(s.width), `${s.width} 缩小`) +
        fig(`${s.width}-${scheme}-fold-mask.png`, glanceW(s.width), `${s.width} 遮字`)).join('');
    const folds = group.map(s => fig(`${s.width}-${scheme}-fold.png`, foldW(s.width), `${s.width} 首屏`)).join('');
    const fulls = group.map(s => fig(`${s.width}-${scheme}-full.png`, fullW(s.width), `${s.width} 整页`)).join('');
    const states = group.flatMap(s => s.files.filter(f => f.startsWith('state-')))
      .map(f => `<figure><img src="${esc(f)}" style="max-width:380px"><figcaption>${esc(f.replace(/^state-|\.png$/g, ''))}</figcaption></figure>`).join('');
    const issues = group.map(s => [s.horizontalOverflow, ...s.consoleErrors, ...s.lint].filter(Boolean))
      .map((list, i) => list.length ? `<li><b>${group[i].width}</b><ul>${list.map(x => `<li>${esc(x)}</li>`).join('')}</ul></li>` : '').join('');
    const html = `<!doctype html><meta charset="utf-8"><style>
      body{margin:24px;font:14px/1.45 "Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif;background:#E6E6E1;color:#222}
      h1{font-size:22px;margin:0 0 8px}h2{font-size:17px;margin:20px 0 8px}
      .row{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start}figure{margin:0}
      img{display:block;border:1px solid #AAA;background:#FFF}figcaption{margin-top:4px;color:#555}</style>
      <h1>评审总图：${scheme === 'dark' ? '暗色' : '亮色'}模式</h1>
      ${issues ? `<p>自动检查的提示：</p><ul>${issues}</ul>` : '<p>自动检查：没有横向溢出、控制台错误和可读性提示。</p>'}
      ${glance ? `<h2>三秒测试（首屏缩小、遮字版各看三秒）</h2><div class="row">${glance}</div>` : ''}
      <h2>首屏</h2><div class="row">${folds}</div>
      <h2>整页（缩小，看细节请开单张截图）</h2><div class="row">${fulls}</div>
      ${states ? `<h2>交互状态（2 倍局部）</h2><div class="row">${states}</div>` : ''}`;
    const htmlPath = join(out, `review-board-${scheme}.html`);
    writeFileSync(htmlPath, html);
    const pg = await openPage(c, 1600, 900, 'light', {});
    try {
      await load(c, pg.s, pathToFileURL(htmlPath).href, 200);
      const h = await evaluate(c, pg.s, 'document.documentElement.scrollHeight');
      const file = join(out, `review-board-${scheme}.png`);
      await shot(c, pg.s, file, { x: 0, y: 0, width: 1600, height: Math.min(h, 16000), scale: 1 });
      made.push(file);
    } finally {
      pg.off();
      await c.send('Target.closeTarget', { targetId: pg.targetId }).catch(() => {});
    }
  }
  return made;
}

const key = (c, s, type) => c.send('Input.dispatchKeyEvent', { type, key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9, nativeVirtualKeyCode: 9 }, s);

async function main() {
  const o = parseArgs(process.argv.slice(2));
  if (o.help || !o.target) { console.log(HELP); process.exit(o.help ? 0 : 1); }
  const url = toUrl(o.target);
  const widths = o.widths.split(',').map(Number).filter(Boolean);
  const schemes = o.schemes.split(',').map(x => x.trim()).filter(Boolean);
  const tabs = o.tab.split(',').map(Number).filter(Boolean).sort((a, b) => a - b);
  const out = resolve(o.out);
  mkdirSync(out, { recursive: true });
  const chrome = findChrome();
  if (!chrome) throw new Error('找不到 Chrome 或 Edge，设置环境变量 CHROME_PATH 指向浏览器程序');

  const { proc, dir, ws } = await launch(chrome);
  const c = await connect(ws);
  const summary = { url, browser: chrome, shots: [] };
  try {
    for (const w of widths) for (const scheme of schemes) {
      const tag = `${w}-${scheme}`;
      const pg = await openPage(c, w, o.height, scheme, o);
      const files = [], warnings = [];
      try {
        await load(c, pg.s, url, o.wait);
        const ov = await evaluate(c, pg.s, OVERFLOW);
        const lint = await page(c, pg.s, 'lint', { width: w });
        warnings.push(...lint.notes);
        files.push(await shot(c, pg.s, join(out, `${tag}-fold.png`)));
        const fullH = Math.min(ov.scrollHeight, o.maxHeight);
        files.push(await shot(c, pg.s, join(out, `${tag}-full.png`), { x: 0, y: 0, width: w, height: fullH, scale: 1 }));
        if (ov.scrollHeight > o.maxHeight) warnings.push(`页面高 ${ov.scrollHeight}px，整页图只截了前 ${o.maxHeight}px`);
        if (await page(c, pg.s, 'mask')) files.push(await shot(c, pg.s, join(out, `${tag}-fold-mask.png`)));
        await page(c, pg.s, 'unmask');

        for (const [i, sel] of o.hover.entries()) {
          const r = await rectOf(c, pg.s, `document.querySelector(${JSON.stringify(sel)})`);
          if (!r) { warnings.push('hover 选择器没找到元素：' + sel); continue; }
          const clip = clipAround(r, 24, o.stateScale, w);
          await c.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 0, y: 0 }, pg.s);
          await sleep(150);
          files.push(await shot(c, pg.s, join(out, `state-${tag}-hover${i + 1}-before.png`), clip));
          await c.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: r.x + r.w / 2, y: r.y + r.h / 2 }, pg.s);
          await sleep(400);
          files.push(await shot(c, pg.s, join(out, `state-${tag}-hover${i + 1}-after.png`), clip));
          await c.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 0, y: 0 }, pg.s);
        }

        let pressed = 0;
        for (const n of tabs) {
          while (pressed < n) { await key(c, pg.s, 'keyDown'); await key(c, pg.s, 'keyUp'); pressed++; }
          await sleep(250);
          const r = await rectOf(c, pg.s, 'document.activeElement === document.body ? null : document.activeElement');
          if (!r) { warnings.push(`按 ${n} 次 Tab 后没有元素获得焦点`); continue; }
          files.push(await shot(c, pg.s, join(out, `state-${tag}-tab${n}.png`), clipAround(r, 24, o.stateScale, w)));
          warnings.push(`tab${n} 停在：${r.label.trim()}`);
        }

        for (const [i, sel] of o.click.entries()) {
          const q = `document.querySelector(${JSON.stringify(sel)})`;
          const r = await rectOf(c, pg.s, q);
          if (!r) { warnings.push('click 选择器没找到元素：' + sel); continue; }
          files.push(await shot(c, pg.s, join(out, `state-${tag}-click${i + 1}-before.png`), clipAround(r, 24, o.stateScale, w)));
          const before = await evaluate(c, pg.s, 'location.href');
          const x = r.x + r.w / 2, y = r.y + r.h / 2;
          await c.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y }, pg.s);
          await c.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1 }, pg.s);
          await c.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 1 }, pg.s);
          await sleep(o.clickWait);
          const after = await evaluate(c, pg.s, 'location.href').catch(() => '');
          if (after && after.split('#')[0] !== before.split('#')[0]) {
            warnings.push(`click${i + 1}（${sel}）点了以后跳转到了 ${after}，已重新打开原页面`);
            await load(c, pg.s, url, o.wait);
            continue;
          }
          const r2 = (await rectOf(c, pg.s, q)) || r;
          files.push(await shot(c, pg.s, join(out, `state-${tag}-click${i + 1}-after.png`), clipAround(r2, 24, o.stateScale, w)));
          warnings.push(`click${i + 1} 点了：${r.label.trim()} → ${r2.label.trim()}`);
          for (const x of await page(c, pg.s, 'dialog')) lint.issues.push(`click${i + 1} 之后：${x}`);
        }

        const overflow = ov.scrollWidth > ov.clientWidth + 1 ? `页面宽 ${ov.scrollWidth}px，超出视口 ${ov.scrollWidth - ov.clientWidth}px` : null;
        const errors = [...new Set(pg.errors)];
        summary.shots.push({ width: w, scheme, files: files.map(f => f.slice(out.length + 1)), horizontalOverflow: overflow,
          overflowElements: ov.offenders, consoleErrors: errors, lint: lint.issues, notes: warnings });
        console.log(`${tag.padEnd(12)} ${overflow ? '横向溢出：' + overflow : '无横向溢出'}  控制台错误 ${errors.length}  可读性提示 ${lint.issues.length}  截图 ${files.length} 张`);
        for (const x of ov.offenders) console.log('    溢出元素：' + x);
        for (const x of errors.slice(0, 5)) console.log('    ' + x);
        for (const x of lint.issues) console.log('    提示：' + x);
        for (const x of warnings) console.log('    ' + x);
      } finally {
        pg.off();
        await c.send('Target.closeTarget', { targetId: pg.targetId }).catch(() => {});
      }
    }
    if (!o.noBoard) {
      summary.boards = (await makeBoards(c, out, summary, schemes)).map(f => f.slice(out.length + 1));
      for (const b of summary.boards) console.log('评审总图：' + join(out, b));
    }
  } finally {
    await c.send('Browser.close').catch(() => {});
    await Promise.race([new Promise(r => proc.once('exit', r)), sleep(3000)]);
    if (proc.exitCode === null) proc.kill();
    for (let i = 0; i < 5; i++) { try { rmSync(dir, { recursive: true, force: true }); break; } catch { await sleep(300); } }
  }
  writeFileSync(join(out, 'summary.json'), JSON.stringify(summary, null, 2));
  console.log('截图和 summary.json 在：' + out);
}

main().catch(e => { console.error('出错：' + e.message); process.exit(1); });
