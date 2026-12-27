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
async function open(t, {path, item = null, hash = '', before = null}) {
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
    const thread = p.match(/\/items\/(t4\d)\/messages$/);
    if (thread) return json({messages:Array.from({length:40}, (_, i) => ({id:thread[1] + i, author:'AI', content:thread[1] + ' note ' + i, created_at:'2026-12-25T00:00:00Z'}))});
    if (p.endsWith('/board')) return json({items:before ? ['t42', 't43'].map(id => ({id, thread_id:id.slice(1), title:'Thread ' + id, status:'idle', bucket:'idle'})) : [], slots:{}, places:['Office'], pages:[]});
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
  if (before) await before(page);
  if (path) await page.evaluate(([p, i]) => { ConsoleDrawio.open(p, i); }, [path, item]);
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

// The thread beside the diagram is the Console's own pane, moved into a modal dialog.
const openThread = id => async page => {
  await page.evaluate(i => openItem(i), id);
  await page.locator('#msgs', {hasText:id + ' note 39'}).waitFor();
};
const threadButton = page => page.locator('.dio-dialog > header button[aria-expanded]');

for (const folded of [false, true]) test('closing the diagram keeps the place being read in the thread' + (folded ? ', folded away' : ''), async t => {
  const {page} = await open(t, {path:'demo.drawio', item:'t42', before:openThread('t42')});
  await threadButton(page).click();
  const read = await page.evaluate(() => { const m = $('msgs'); m.scrollTop = Math.round(m.scrollHeight / 2); return m.scrollTop / m.scrollHeight; });
  assert.ok(read > 0.2);
  if (folded) await threadButton(page).click();
  await page.locator('.dio-dialog > header button:last-child').click();
  await page.locator('.dio-dialog').waitFor({state:'detached'});
  const after = await page.evaluate(() => $('msgs').scrollTop / $('msgs').scrollHeight);
  assert.ok(Math.abs(after - read) < 0.15, `was reading at ${read}, now at ${after}`);
});

test('a note opened from the thread shows above the diagram, also the second time', async t => {
  const {page} = await open(t, {path:'demo.drawio', item:'t42', before:async p => {
    await openThread('t42')(p);
    await p.evaluate(() => { location.hash = '#note/first.md'; });
    await p.locator('#note-viewer').waitFor();
    await p.evaluate(() => { location.hash = '#focus/t42'; });
    await p.locator('#note-viewer').waitFor({state:'hidden'});
  }});
  await threadButton(page).click();
  await page.evaluate(() => { location.hash = '#note/second.md'; });
  await page.locator('#note-viewer').waitFor();
  assert.equal(await page.evaluate(() => {
    const r = $('note-viewer').getBoundingClientRect();
    return Boolean(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)?.closest('#note-viewer'));
  }), true);
});

test('a note link in the thread raises the note the diagram was opened from', async t => {
  const {page} = await open(t, {path:'demo.drawio', item:'t42', before:async p => {
    await openThread('t42')(p);
    await p.evaluate(() => { location.hash = '#note/first.md'; });
    await p.locator('#note-viewer').waitFor();
  }});
  const onTop = () => page.evaluate(() => {
    const r = $('note-viewer').getBoundingClientRect();
    return Boolean(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)?.closest('#note-viewer'));
  });
  assert.equal(await onTop(), false); // the diagram starts above its note
  await page.evaluate(() => { location.hash = '#note/second.md'; });
  await page.waitForTimeout(200);
  assert.equal(await onTop(), true);
  await page.keyboard.press('Escape');
  await page.locator('#note-viewer').waitFor({state:'hidden'});
  assert.equal(await page.locator('.dio-dialog').count(), 1);
});

test('Escape in the thread beside the diagram does not close the diagram', async t => {
  const {page} = await open(t, {path:'demo.drawio', item:'t42', before:openThread('t42')});
  await threadButton(page).click();
  // Out of the reply box, as in the ordinary pane.
  await page.locator('.dio-side #reply').fill('half a reply');
  await page.locator('.dio-side #reply').press('Escape');
  await page.waitForTimeout(100);
  assert.equal(await page.locator('.dio-dialog').count(), 1);
  assert.equal(await page.evaluate(() => state.open), 't42');
  // On one of its buttons: nothing to leave, so nothing closes.
  await page.locator('.dio-side .reply-send').press('Escape');
  await page.waitForTimeout(100);
  assert.equal(await page.locator('.dio-dialog').count(), 1);
  assert.equal(await page.evaluate(() => state.open), 't42');
  // A menu the pane opened: Escape closes the menu only.
  await page.evaluate(() => { const b = ConsolePlaces.picker(state.byId.get('t42')); document.querySelector('.dio-side').append(b); b.click(); });
  await page.locator('.dio-dialog > .place-menu').waitFor();
  await page.keyboard.press('Escape');
  await page.locator('.place-menu').waitFor({state:'detached'});
  assert.equal(await page.locator('.dio-dialog').count(), 1);
});

test('Escape on the diagram closes the diagram and leaves its thread open', async t => {
  const {page} = await open(t, {path:'demo.drawio', item:'t42', before:openThread('t42')});
  await page.locator('.dio-dialog > header button:last-child').focus();
  await page.keyboard.press('Escape');
  await page.locator('.dio-dialog').waitFor({state:'detached'});
  assert.equal(await page.evaluate(() => state.open), 't42');
});

test('a diagram of another thread shows that thread, then puts the first one back', async t => {
  const {page} = await open(t, {path:'demo.drawio', item:'t43', before:openThread('t42')});
  await threadButton(page).click();
  await page.locator('.dio-side #msgs', {hasText:'t43 note 39'}).waitFor();
  await page.locator('.dio-dialog > header button:last-child').click();
  await page.locator('#app #msgs', {hasText:'t42 note 39'}).waitFor();
});

test('a popped-out window never shows its own thread beside a diagram of another one', async t => {
  const c = await open(t, {path:'demo.drawio', item:'t43', hash:'#solo/t42', before:async p => {
    await p.locator('#msgs', {hasText:'t42 note 39'}).waitFor();
    await p.evaluate(() => { window.opened = []; window.open = url => { window.opened.push(url); }; });
  }});
  await c.page.locator('.dio-main textarea').fill('move it');
  await c.page.locator('.dio-main form button').click();
  await c.info('Request sent');
  assert.equal(c.replies.length, 1);
  assert.equal(await c.page.locator('.dio-side #detail').count(), 0);
  assert.deepEqual(await c.page.evaluate(() => window.opened), []);
});
