const test = require('node:test');
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {existsSync} = require('node:fs');
const path = require('node:path');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const engines = process.env.CONSOLE_TEST_ALL_ENGINES === '1'
  ? ['chromium', 'firefox', 'webkit'] : ['chromium'];
async function launchEngine(t, engine) {
  if (engine === 'chromium') return launchBrowser(t);
  const browser = await require('playwright')[engine].launch();
  t.after(() => browser.close());
  return browser;
}

const root = path.resolve(__dirname, '..');
const python = path.join(root, '.venv/bin/python');
const py = (...args) => execFileSync(existsSync(python) ? python : 'python3', ['-c', ...args],
  {cwd: root, encoding: 'utf8', env: {...process.env, PYTHONIOENCODING: 'utf-8'}});
const policy = JSON.parse(py(`import json
from claude_discord.console.html_comments import VIEW_HEADERS
from claude_discord.console.server import _SECURITY_HEADERS
print(json.dumps([VIEW_HEADERS, _SECURITY_HEADERS["Content-Security-Policy"]]))`));
const frameHeaders = {...policy[0], 'Content-Type': 'text/html; charset=utf-8'};
const consolePolicy = policy[1];
// The shipped injection (html-comments/view), not a copy of it.
const overlayFile = path.join(root, 'claude_discord/console/static/html_overlay.js');
const inject = html => execFileSync(existsSync(python) ? python : 'python3', ['-c', `import sys
from claude_discord.console.html_comments import insert_overlay
overlay = open(sys.argv[1], encoding="utf-8").read()
sys.stdout.write(insert_overlay(sys.stdin.read(), overlay))`, overlayFile],
{cwd: root, input: html, encoding: 'utf8', env: {...process.env, PYTHONIOENCODING: 'utf-8'}});
const VIEW = '/console/api/html-comments/view';

async function openDocument(browser, html, {fallback = false} = {}) {
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  if (fallback) await page.addInitScript(() => Object.defineProperty(CSS, 'highlights', {value:undefined}));
  const hits = [], cookies = {};
  const origin = 'http://console.test';
  const body = inject(html);
  await page.context().route('**/*', async route => {
    const url = route.request().url();
    cookies[url] = (await route.request().allHeaders()).cookie;
    // The Console's own policy: its frame-src governs where the document frame may navigate.
    if (url === origin + '/') return route.fulfill({
      contentType: 'text/html',
      headers: {'Set-Cookie': 'session=secret; SameSite=Strict', 'Content-Security-Policy': consolePolicy},
      body: `<!doctype html><iframe sandbox="allow-scripts" style="width:640px;height:380px"
        src="${VIEW}?path=x&rev=1"></iframe><script src="/parent.js"></script>`,
    });
    if (url === origin + '/parent.js') return route.fulfill({contentType: 'text/javascript',
      body: 'window.events = []; onmessage = e => events.push(e.data)'});
    if (url === origin + VIEW + '?path=x&rev=1') return route.fulfill({headers: frameHeaders, body});
    if (url.startsWith('https://cdn.jsdelivr.net/')) return route.continue();
    hits.push(url);
    return route.abort();
  });
  await page.goto(origin);
  async function receive(type) {
    await page.waitForFunction(type => events.some(e => e.type === type), type);
    return page.evaluate(type => events.splice(events.findIndex(e => e.type === type), 1)[0], type);
  }
  const send = data => page.evaluate(data => frames[0].postMessage(data, '*'), data);
  await receive('ready');
  const frame = page.mainFrame().childFrames()[0];
  assert.equal(page.frames().length, 2, 'one frame level: the document itself');
  return {frame, page, hits, cookies, send, receive};
}

for (const engine of engines) {
  test(engine + ' draws a Chart.js graph from an allowed CDN', async t => {
    const browser = await launchEngine(t, engine);
    const url = 'https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js';
    const {frame} = await openDocument(browser, '<!doctype html><canvas width="300" height="150"></canvas>');
    const loaded = await frame.evaluate(src => new Promise(resolve => {
      const script = document.createElement('script');
      script.onload = () => resolve(true);
      script.onerror = () => resolve(false);
      script.src = src;
      document.head.append(script);
      setTimeout(() => resolve(false), 8000);
    }), url);
    if (!loaded) {
      // Distinguish an unreachable CDN from a regression in the sandbox policy.
      const probe = await browser.newPage();
      const response = await probe.goto(url, {timeout:8000}).catch(() => null);
      if (!response?.ok()) return t.skip('Chart.js CDN unreachable');
      assert.fail('Chart.js did not load inside the live frame');
    }
    assert.ok(await frame.evaluate(() => {
      const canvas = document.querySelector('canvas');
      new Chart(canvas, {type:'bar', data:{labels:['a','b'], datasets:[{data:[1,2]}]},
        options:{animation:false, responsive:false}});
      return canvas.getContext('2d').getImageData(0, 0, 300, 150).data.some(value => value);
    }));
  });

  test(engine + ' live frame isolates scripted documents', async t => {
    const browser = await launchEngine(t, engine);
    const {frame, page, hits, cookies, receive} = await openDocument(browser, `<!doctype html>
      <form action="http://console.test/submit" method="post"></form><button>Try</button>
      <script>
      const blocked = fn => { try { return !fn() } catch { return true } };
      document.querySelector('button').onclick = async () => {
        const result = [blocked(() => parent.document), blocked(() => top.document),
          blocked(() => document.cookie), blocked(() => localStorage),
          blocked(() => open('https://example.com/popup')),
          blocked(() => top.location.href = 'http://console.test/exit')];
        document.forms[0].submit();
        const attempts = await Promise.allSettled([
          fetch('http://console.test/api', {credentials:'include'}),
          fetch('http://console.test/api', {method:'POST',headers:{'X-Console-Request':'1'}}),
          fetch('https://example.com/'),
          new Promise((ok, fail) => {
            const socket = new WebSocket('wss://example.com/');
            socket.onopen = ok; socket.onerror = fail;
          }),
          new Promise((ok, fail) => {
            const image = new Image();
            image.onload = ok; image.onerror = fail; image.src = 'https://example.com/beacon';
          }),
        ]);
        top.postMessage({type:'report', result, attempts:attempts.map(x => x.status)}, '*');
      };
      </script>`);
    await frame.click('button');
    const report = await receive('report');
    assert.deepEqual(report.result, Array(6).fill(true));
    assert.deepEqual(report.attempts, Array(5).fill('rejected'));
    // Navigating its own frame elsewhere could carry the document out in the URL.
    await frame.evaluate(() => { location.href = 'https://example.com/exit?text=secret'; }).catch(() => {});
    await page.waitForTimeout(500);
    assert.equal(page.context().pages().length, 1);
    assert.equal(page.url(), 'http://console.test/');
    assert.deepEqual(hits, []);
    // The Console loads the frame, so the request carries the Strict sign-in cookie. Playwright's
    // WebKit hides cookies from routes; a real server showed WebKit sending it too (2026-12-29).
    if (engine !== 'webkit') {
      assert.equal(cookies['http://console.test' + VIEW + '?path=x&rev=1'], 'session=secret');
    }
    // frame-src 'self' still lets the document navigate its frame to a Console URL. Chromium and
    // Firefox drop the cookie; WebKit sent it on a real server. API GETs must stay side-effect free.
    const api = 'http://console.test/console/api/board?text=secret';
    await page.frames()[1].evaluate(url => { location.href = url; }, api).catch(() => {});
    await page.waitForTimeout(500);
    assert.deepEqual(hits, [api]);
    if (engine !== 'webkit') assert.equal(cookies[api], undefined);
  });

  test(engine + ' cross-node quote survives page overrides and rewrites', async t => {
    const browser = await launchEngine(t, engine);
    const {frame, receive, send} = await openDocument(browser, `<!doctype html><html><head>
      <script>
        window.parent = null;
        window.postMessage = window.addEventListener = window.getSelection = () => null;
      </script></head><body><p>Same. A</p><p id="target">Sa<b>me.</b> B</p><p>Same. C</p>`);
    assert.equal(await frame.evaluate(() => document.compatMode), 'CSS1Compat');
    await frame.evaluate(() => {
      const p = document.querySelector('#target');
      document.getSelection().setBaseAndExtent(p.firstChild, 0, p.querySelector('b').firstChild, 3);
      document.dispatchEvent(new MouseEvent('mouseup', {bubbles: true}));
      document.getSelection().removeAllRanges();
      document.body.prepend('a completely new section');
    });
    const {anchor} = await receive('select');
    assert.deepEqual(anchor, {kind:'text', exact:'Same.', prefix:'Same. A', suffix:' BSame. C', start:7});
    await send({action:'anchors', comments:[
      {id:'a', status:'needs_agent', anchor},
      {id:'b', status:'resolved', anchor:{...anchor, exact:'removed'}},
    ]});
    assert.deepEqual(await receive('placed'), {type:'placed', found:['a'], missing:['b']});
    assert.ok(await frame.evaluate(() => {
      if (!CSS.highlights || !window.Highlight) return true;
      const [range] = CSS.highlights.get('console-needs_agent');
      return range.toString() === 'Same.' && range.commonAncestorContainer.id === 'target';
    }));
    await frame.click('#target b');
    assert.equal((await receive('focus')).id, 'a');
  });

  test(engine + ' renders fallback boxes without changing the body', async t => {
    const browser = await launchEngine(t, engine);
    const {frame, send, receive, page} = await openDocument(browser,
      '<!doctype html><p>Fallback</p>', {fallback:true});
    const before = await page.screenshot();
    await send({action:'anchors', comments:[{id:'f', status:'needs_person',
      anchor:{kind:'text', exact:'Fallback', start:0}}]});
    assert.deepEqual((await receive('placed')).found, ['f']);
    assert.equal(await frame.evaluate(() => document.body.innerHTML), '<p>Fallback</p>');
    assert.notDeepEqual(await page.screenshot(), before);
    await send({action:'anchors', comments:[]});
    await receive('placed');
    assert.deepEqual(await page.screenshot(), before);
  });

  test(engine + ' relocates a moved row only when its text is unique', async t => {
    const browser = await launchEngine(t, engine);
    const {frame, send, receive} = await openDocument(browser,
      '<!doctype html><ul><li>First</li><li>Target</li></ul>');
    await send({action:'mode', mode:'pick'});
    await frame.click('li:last-child');
    const {anchor} = await receive('pick');
    const anchors = {action:'anchors', comments:[{id:'row', status:'needs_agent', anchor}]};
    await frame.evaluate(() => document.querySelector('ul').insertAdjacentHTML('afterbegin', '<li>Inserted</li>'));
    await send(anchors);
    assert.deepEqual((await receive('placed')).found, ['row']);
    await frame.click('li:last-child');
    assert.equal((await receive('focus')).id, 'row');
    await frame.evaluate(() => document.querySelector('ul').insertAdjacentHTML('beforeend', '<li>Target</li>'));
    await send(anchors);
    assert.deepEqual((await receive('placed')).missing, ['row']);
  });

  test(engine + ' pick, cancel, place and scroll to an element', async t => {
    const browser = await launchEngine(t, engine);
    const {frame, send, receive} = await openDocument(browser,
      '<!doctype html><div style="height:1200px"></div><button id="a:b">Chart</button>');
    await send({action:'mode', mode:'pick'});
    await frame.press('button', 'Escape');
    await receive('cancel');
    await send({action:'mode', mode:'pick'});
    await frame.hover('button');
    await frame.click('button');
    const {anchor} = await receive('pick');
    assert.equal(anchor.kind, 'element');
    assert.equal(anchor.text, 'Chart');
    assert.equal(anchor.box.length, 4);
    assert.ok(anchor.box.every(n => n >= 0 && n <= 1));
    await frame.evaluate(() => { document.body.prepend(document.createElement('button')); scrollTo(0, 0); });
    await send({action:'anchors', comments:[{id:'e', status:'resolved', anchor}]});
    assert.deepEqual((await receive('placed')).found, ['e']);
    await send({action:'scroll', id:'e'});
    await frame.waitForFunction(() => scrollY > 700);
    await send({action:'getScroll'});
    assert.ok((await receive('scroll')).ratio > 0.95);
    await send({action:'scroll', ratio:0.4});
    await frame.waitForFunction(() => Math.abs(scrollY / (document.documentElement.scrollHeight - innerHeight) - 0.4) < 0.01);
  });
}

const file = '/console/api/files/42/' + 'a'.repeat(32) + '/report.HTML';
const quote = {kind:'text', exact:'Original', prefix:'', suffix:'', start:0};
async function viewer(t, engine, width, failures = 0) {
  const browser = await launchEngine(t, engine);
  const page = await browser.newPage({viewport:{width, height:800}});
  page.setDefaultTimeout(7000);
  const posts = [];
  const doc = {revision:'1', thread:'t42', comments:[{id:'a', anchor:quote, status:'needs_person',
    replies:[{role:'agent', body:'Private reply'}]}]};
  await routeConsole(page, (route, {pathname, request, url}) => {
    const json = value => route.fulfill({json:value});
    if (pathname.endsWith('/preview/html-comments')) return json({enabled:true, store:true});
    if (pathname.endsWith('/board')) return json({items:[], slots:{}, places:[], pages:[]});
    if (!pathname.includes('/html-comments')) return json({});
    if (request.method() === 'GET') {
      assert.equal(url.searchParams.get('path'), file);
      const title = doc.revision === '1' ? 'Original' : 'Changed';
      const html = '<!doctype html><p>' + title + '</p><div style="height:4000px"></div>' +
        '<script>window.log=[];onmessage=e=>log.push(e.data)</script>';
      return json(url.searchParams.get('since') === doc.revision ? doc : {...doc, html});
    }
    const data = request.postDataJSON();
    posts.push({pathname, data});
    const comment = data.anchor ? {id:'b', anchor:data.anchor, replies:[]} : doc.comments[0];
    if (data.anchor) doc.comments.push(comment);
    if (data.body) comment.replies.push({role:'person', body:data.body});
    comment.status = data.body ? 'needs_agent' : 'resolved';
    return json({comment, delivery:data.anchor ? 'failed' : undefined});
  });
  let loads = 0;
  const views = [];
  await page.route('**/html-comments/view?*', route => {
    const url = new URL(route.request().url());
    views.push({path:url.searchParams.get('path'), rev:url.searchParams.get('rev')});
    if (++loads <= failures) return route.fulfill({status:502, contentType:'text/html', body:'Bad gateway'});
    const title = doc.revision === '1' ? 'Original' : 'Changed';
    return route.fulfill({headers:frameHeaders, body:inject('<!doctype html><p>' + title +
      '</p><div style="height:4000px"></div><script>window.log=[];onmessage=e=>log.push(e.data)</script>')});
  });
  await page.goto('http://console.test/', {timeout:30000});
  assert.ok(await page.evaluate(() => !!window.ConsoleHtmlComments));
  await page.waitForFunction(() => ConsoleHtmlComments.enabled(), null, {timeout:30000});
  await page.evaluate(path => {
    document.documentElement.lang = 'en';
    const register = ConsoleNet.busy;
    window.checks = new Set();
    ConsoleNet.busy = check => {
      checks.add(check);
      const remove = register(check);
      return () => { checks.delete(check); remove(); };
    };
    ConsoleHtmlComments.button(path, 'report.HTML').click();
  }, file);
  const dialog = page.locator('.hc-dialog');
  const inner = dialog.frameLocator('iframe');
  if (failures < 2) {
    await inner.getByText('Original').waitFor();
    await oneFrame(page);
  }
  return {page, dialog, inner, posts, doc, views, loads:() => loads};
}

// iOS Safari left a srcdoc frame nested in a sandboxed frame blank: keep one level, by URL.
async function oneFrame(page) {
  assert.equal(page.frames().length, 2);
  assert.equal(await page.locator('.hc-dialog iframe').count(), 1);
  assert.equal(await page.locator('[srcdoc]').count(), 0);
  assert.equal(await page.locator('.hc-dialog iframe').getAttribute('sandbox'), 'allow-scripts');
  assert.equal(await page.frames()[1].evaluate(() => document.querySelectorAll('iframe,[srcdoc]').length), 0);
}

for (const engine of engines) {
  test(engine + ' retries a transient loader error and bounds persistent failures', async t => {
    const first = await viewer(t, engine, 1280, 1);
    assert.equal(first.loads(), 2);
    await first.page.close();
    const {dialog, inner, loads} = await viewer(t, engine, 1280, 2);
    await dialog.getByText('Could not load HTML').waitFor();
    assert.equal(loads(), 2);
    await dialog.getByText('Retry', {exact:true}).click();
    await inner.getByText('Original').waitFor();
    assert.equal(loads(), 3);
  });

  test(engine + ' shows while the AI is working on the thread', async t => {
    const {page, dialog, doc} = await viewer(t, engine, 1280);
    const working = dialog.locator('.hc-working');
    assert.equal(await working.isVisible(), false);
    doc.working = true;
    await working.waitFor({state:'visible', timeout:8000});
    assert.match(await working.innerText(), /AI is working/);
    assert.equal(await working.getAttribute('role'), 'status');
    doc.working = false;
    await working.waitFor({state:'hidden', timeout:8000});
    await page.close();
  });

  test(engine + ' draft replies block automatic sign-in reload until cleared or closed', async t => {
    const {page, dialog} = await viewer(t, engine, 1280);
    const busy = () => page.evaluate(() => [...checks].some(check => check()));
    const reply = dialog.getByPlaceholder('Reply');
    assert.equal(await busy(), false);
    assert.equal(await reply.getAttribute('data-ephemeral'), '');
    await reply.fill('Unsent');
    assert.equal(await busy(), true);
    await reply.fill('');
    assert.equal(await busy(), false);
    await reply.fill('Another draft');
    await dialog.getByText('Close', {exact:true}).click();
    await dialog.waitFor({state:'detached'});
    assert.equal(await page.evaluate(() => checks.size), 0);
  });

  test(engine + ' comment viewer preserves a selection and drafts across rewrites', async t => {
    const {page, dialog, inner, posts, doc, views} = await viewer(t, engine, 1280);
    await dialog.getByText('Private reply').waitFor();
    const card = dialog.getByRole('article').filter({hasText:'Private reply'});
    const reply = card.getByPlaceholder('Reply');
    await reply.fill('My reply');
    await inner.locator('p').click();
    await inner.locator('p').evaluate(p => {
      getSelection().removeAllRanges();
      getSelection().selectAllChildren(p);
      p.dispatchEvent(new MouseEvent('mouseup', {bubbles:true}));
      scrollTo(0, (document.documentElement.scrollHeight - innerHeight) * 0.6);
    });
    const box = dialog.getByPlaceholder('Comment');
    await box.fill('My draft');
    doc.revision = '2';
    await inner.getByText('Changed').waitFor();
    await oneFrame(page);
    assert.deepEqual(views, [{path:file, rev:'1'}, {path:file, rev:'2'}]);
    await dialog.getByText('Lost their place').waitFor();
    assert.ok(await inner.locator('p').evaluate(() =>
      Math.abs(scrollY / (document.documentElement.scrollHeight - innerHeight) - 0.6) < 0.05));
    assert.equal(await reply.inputValue(), 'My reply');
    assert.equal(await box.inputValue(), 'My draft');
    assert.deepEqual(posts, []);
    await box.press('Control+Enter');
    await dialog.getByText(/not delivered/i).waitFor();
    assert.deepEqual(posts[0].data, {path:file, anchor:quote, body:'My draft'});
    await reply.press('Meta+Enter');
    await card.locator('p').filter({hasText:'My reply'}).waitFor();
    assert.ok(posts[1].pathname.endsWith('/a/replies'));
    await card.getByText('Resolve').click();
    await dialog.getByText('Resolved', {exact:true}).waitFor();
    assert.ok(posts[2].pathname.endsWith('/a/resolve'));
    assert.doesNotMatch(await inner.locator('p').evaluate(() => JSON.stringify(window.log)), /Private reply|My draft|My reply/);
  });

  test(engine + ' comment viewer requires explicit send and isolates mobile drafts', async t => {
    const {page, dialog, inner, posts} = await viewer(t, engine, 800);
    const toggle = dialog.getByRole('button', {name:'Comments'});
    const reply = dialog.getByText('Private reply');
    assert.equal(await reply.isVisible(), false);
    await toggle.click();
    await reply.waitFor();
    await toggle.click();
    await reply.waitFor({state:'hidden'});
    const box = dialog.getByPlaceholder('Comment');
    await page.evaluate(anchor => window.postMessage({type:'select', anchor}, '*'), quote);
    const forge = anchor => inner.locator('p').evaluate((_, anchor) =>
      top.postMessage({type:'select', anchor}, '*'), anchor);
    await forge({...quote, exact:'x'.repeat(1001)});
    await forge({...quote, exact:'<img>', body:'Injected'});
    await dialog.getByText('<img>', {exact:true}).waitFor();
    assert.equal(await box.inputValue(), '');
    await box.fill('Typed');
    await forge(quote);
    assert.deepEqual(posts, []);
    await dialog.locator('.hc-compose').getByText('Send').click();
    await dialog.getByText('Typed').waitFor();
    assert.deepEqual(posts.map(p => p.data), [{path:file, body:'Typed', anchor:{...quote, exact:'<img>'}}]);
    await inner.locator('p').evaluate(() => {
      for (const missing of [['a', 'unknown'], ['a', 2], ['a', ,], ['a', 'b', 'a']]) {
        top.postMessage({type:'placed', missing}, '*');
      }
      top.postMessage({type:'focus', id:'a'}, '*');
    });
    await dialog.locator('article.selected').waitFor();
    assert.equal(await dialog.locator('.hc-list > article:first-child.selected').count(), 1);
    await toggle.click();
    await dialog.getByText('Pick element').click();
    await inner.locator('p').click();
    await box.waitFor();
    await box.press('Escape');
    await box.waitFor({state:'hidden'});
    assert.equal(posts.length, 1);
    await dialog.getByText('Close', {exact:true}).click();
    await dialog.waitFor({state:'detached'});
  });
}
