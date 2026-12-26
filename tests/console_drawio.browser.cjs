// Browser-facing embed protocol. No external service is used in this test.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

for (const width of [390, 1280]) test('draw.io edit, comment and animate at ' + width, async t => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({viewport:{width, height:820}});
  const origin = 'https://editor.test';
  const file = '/vault/demo.drawio';
  let doc = {revision:'1', xml:'one', file, origin};
  let reply, saved, readPath;
  await routeConsole(page, async (route, {pathname:p, request}) => {
    const json = value => route.fulfill({json:value});
    if (p.endsWith('/preview/drawio')) return json({enabled:true,store:true});
    if (p.endsWith('/drawio')) {
      if (request.method() === 'GET') readPath = new URL(request.url()).searchParams.get('path');
      if (request.method() === 'POST') {
        saved = request.postDataJSON();
        doc = {...doc, xml:saved.xml, revision:'2'};
      }
      return json(doc);
    }
    if (p.endsWith('/items/t42/reply')) reply = request.postDataJSON();
    if (p.endsWith('/items/t42/messages')) return json({messages:[...Array.from({length:30}, (_, i) => ({id:'o'+i, author:'AI', content:'Older note '+i, created_at:'2026-12-25T00:00:00Z'})),
      {id:'m1', author:'AI', content:'Moved it right.', created_at:'2026-12-26T00:00:00Z'}]});
    if (p.endsWith('/board')) return json({items:[{id:'t42', thread_id:'42', title:'Diagram thread', status:'idle', bucket:'idle'}], slots:{}, places:[], pages:[]});
    return json({});
  });
  await page.route(origin + '/**', route => route.fulfill({contentType:'text/html', body:`
    <button onclick="send({event:'save',xml:'two'})">Save</button>
    <script>
      const send = m => parent.postMessage(JSON.stringify(m),'http://console.test');
      let xml;
      onmessage = e => {
        const m = JSON.parse(e.data);
        if (m.action === 'load') {
          xml = m.xml;
          document.body.dataset.loaded = xml;
          send({event:'load'});
        }
        if (m.action === 'export') {
          const svg = '<svg xmlns="http://www.w3.org/2000/svg" style="color-scheme: light dark" width="80" height="40"><g data-cell-id="api"><rect x="'+(xml==='three'?40:0)+'" width="20" height="20"/></g></svg>';
          send({event:'export',data:'data:image/svg+xml;base64,' + btoa(svg)});
        }
      };
      send({event:'init'});
    </script>`}));
  await page.goto('http://console.test/');
  await page.waitForFunction(() => window.ConsoleDrawio?.enabled());
  await page.evaluate(() => {
    document.body.append(ConsoleDrawio.tile('demo.drawio','t42'));
  });
  await page.locator('.dio-tile img').waitFor();
  await page.locator('.dio-tile').evaluate(btn => btn.click());
  const frame = page.frameLocator('.dio-stage iframe');
  await frame.locator('body[data-loaded="one"]').waitFor();
  assert.match(await page.locator('.dio-stage iframe').getAttribute('src'), /[?&]dark=1(&|$)/);
  // Only the configured editor frame may save.
  await page.evaluate(() => postMessage(JSON.stringify({event:'save', xml:'evil'}), '*'));
  await page.waitForTimeout(300);
  assert.equal(saved, undefined);
  await frame.getByText('Save').click();
  await page.waitForFunction(() => document.querySelector('.dio-dialog header span').textContent === 'Saved');
  assert.deepEqual(saved, {path:'demo.drawio', revision:'1', xml:'two'});
  await page.locator('.dio-main select').selectOption('api');
  await page.locator('.dio-main textarea').fill('move right');
  // Enter is a newline; Ctrl+Enter sends, as in every Console text box.
  await page.locator('.dio-main textarea').press('Enter');
  assert.equal(await page.locator('.dio-main textarea').inputValue(), 'move right\n');
  await page.locator('.dio-main textarea').press('Control+Enter');
  await page.waitForFunction(() => document.querySelector('.dio-main textarea').value === '');
  // Sending opens the thread beside the diagram; the toggle folds it away again.
  await page.locator('.dio-side #msgs', {hasText:'Moved it right.'}).waitFor();
  await page.waitForFunction(() => { const m = document.getElementById('msgs'); return m.scrollHeight > m.clientHeight && m.scrollHeight - m.scrollTop - m.clientHeight < 40; });
  // What the panel puts on <body> must not sit behind the modal dialog.
  await page.evaluate(() => toast('panel toast'));
  assert.equal(await page.locator('.dio-dialog > .toast', {hasText:'panel toast'}).isVisible(), true);
  await page.screenshot({path:`/tmp/dio-thread-${width}.png`});
  await page.locator('.dio-dialog > header button[aria-expanded]').click();
  assert.equal(await page.locator('.dio-side').isHidden(), true);
  await page.locator('.dio-dialog > header button[aria-expanded]').click();
  assert.equal(await page.locator('.dio-side').isVisible(), true);
  assert.match(reply.text, /"cellId":"api"/);
  assert.ok(reply.text.includes(file));
  doc = {...doc, revision:'3', xml:'three'};
  const src = await page.locator('.dio-motion').getAttribute('src');
  assert.match(decodeURIComponent(src), /animateTransform.*from="-40 0"/);
  assert.match(decodeURIComponent(src), /color-scheme: dark"/);
  await frame.locator('body[data-loaded="three"]').waitFor();
  // The file link in a message opens the editor too; a phone cannot show a downloaded .drawio.
  await page.locator('.dio-dialog > header button:last-child').click();
  await page.locator('.dio-dialog').waitFor({state:'detached'});
  assert.equal(await page.evaluate(() => document.getElementById('detail').parentNode.id), 'app');
  const link = '/console/api/files/42/' + 'a'.repeat(32) + '/%E5%9B%B3.drawio';
  await page.evaluate(href => {
    const a = document.createElement('a');
    a.href = href; a.textContent = 'diagram';
    document.body.append(a);
  }, link);
  await page.locator('a', {hasText:'diagram'}).click();
  await page.locator('.dio-dialog').waitFor();
  assert.equal(readPath, decodeURIComponent(link));
});

// A stub editor whose saves the test sends itself; `hold` keeps a save in flight.
async function open(t, {path, item = null, hash = ''}) {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({viewport:{width:1280, height:820}});
  page.setDefaultTimeout(6000);
  const origin = 'https://editor.test', saves = [], gates = [];
  const ctl = {page, saves, gates, hold:false, cells:['api', 'db'], replies:[]};
  let doc = {revision:'1', xml:'one', file:'/vault/demo.drawio', origin};
  await routeConsole(page, async (route, {pathname:p, request}) => {
    const json = value => route.fulfill({json:value});
    if (p.endsWith('/preview/drawio')) return json({enabled:true, store:true});
    if (p.endsWith('/drawio')) {
      if (request.method() === 'POST') {
        const body = request.postDataJSON();
        saves.push(body);
        if (ctl.hold) await new Promise(go => gates.push(go));
        doc = {...doc, xml:body.xml, revision:String(Number(doc.revision) + 1)};
      }
      return json(doc);
    }
    if (p.endsWith('/reply')) ctl.replies.push(request.postDataJSON().text);
    if (p.endsWith('/board')) return json({items:[], slots:{}, places:[], pages:[]});
    return json({});
  });
  await page.route(origin + '/**', route => route.fulfill({contentType:'text/html', body:`<script>
    const send = m => parent.postMessage(JSON.stringify(m), 'http://console.test');
    onmessage = e => {
      const m = JSON.parse(e.data);
      if (m.action === 'load') { document.title = m.xml; send({event:'load'}); }
      if (m.action === 'export') send({event:'export', data:'data:image/svg+xml;base64,' + btoa('<svg xmlns="http://www.w3.org/2000/svg">'
        + ${JSON.stringify(ctl.cells)}.filter(id => document.title !== 'no-db' || id !== 'db').map(id => '<g data-cell-id="' + id + '"><rect x="0" width="9" height="9"/></g>').join('') + '</svg>')});
    };
    send({event:'init'});
  </script>`}));
  await page.goto('http://console.test/' + hash);
  await page.waitForFunction(() => window.ConsoleDrawio?.enabled());
  if (!hash) await page.evaluate(([p, i]) => { ConsoleDrawio.open(p, i); }, [path, item]);
  await page.locator('.dio-stage iframe').waitFor();
  ctl.save = async xml => (await (await page.locator('.dio-stage iframe').elementHandle()).contentFrame())
    .evaluate(x => send({event:'save', xml:x}), xml);
  ctl.info = text => page.waitForFunction(x => document.querySelector('.dio-dialog header span').textContent === x, text);
  return ctl;
}

test('the chosen shape stays the target after a save, and says when it is gone', async t => {
  const c = await open(t, {path:'demo.drawio', item:'t42'});
  const select = c.page.locator('.dio-main select');
  await select.locator('option[value="db"]').waitFor({state:'attached'});
  await select.selectOption('db');
  await c.save('two');
  await c.info('Saved');
  await c.page.waitForTimeout(500);
  assert.equal(await select.inputValue(), 'db');
  await c.page.locator('.dio-main textarea').fill('make it red');
  await c.page.locator('.dio-main form button').click();
  await c.info('Request sent');
  assert.match(c.replies[0], /"cellId":"db"/);
  await c.save('no-db');
  await c.info('The chosen shape is gone. The target is now the whole diagram');
  assert.equal(await select.inputValue(), '');
});

test('a save made while another is in flight is written too', async t => {
  const c = await open(t, {path:'demo.drawio', item:'t42'});
  c.hold = true;
  await c.save('two');
  while (!c.gates.length) await c.page.waitForTimeout(20);
  await c.save('three');
  await c.save('four');
  await c.page.waitForTimeout(100);
  c.hold = false;
  c.gates[0]();
  await c.info('Saved');
  assert.deepEqual(c.saves.map(s => [s.revision, s.xml]), [['1', 'two'], ['2', 'four']]);
});

test('closing a diagram opened by address goes back to what the Console shows', async t => {
  const c = await open(t, {hash:'#note/demo.drawio'});
  await c.page.evaluate(() => { state.open = 't42'; window.expected = viewHash(); });
  assert.notEqual(await c.page.evaluate(() => window.expected), '#focus');
  await c.page.locator('.dio-dialog > header button:last-child').click();
  assert.equal(await c.page.evaluate(() => location.hash), await c.page.evaluate(() => window.expected));
  // Back while a diagram is open: closing it leaves the address the person went to alone.
  await c.page.evaluate(() => { location.hash = '#note/demo.drawio'; });
  await c.page.locator('.dio-stage iframe').waitFor();
  await c.page.evaluate(() => { history.replaceState(null, '', '#elsewhere'); });
  await c.page.locator('.dio-dialog > header button:last-child').click();
  assert.equal(await c.page.evaluate(() => location.hash), '#elsewhere');
});
