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
    if (p.endsWith('/board')) return json({items:[], slots:{}, places:[], pages:[]});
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
  await page.locator('.dio-dialog select').selectOption('api');
  await page.locator('.dio-dialog input').fill('move right');
  await page.locator('.dio-dialog form button').click();
  await page.waitForFunction(() => document.querySelector('.dio-dialog input').value === '');
  assert.match(reply.text, /"cellId":"api"/);
  assert.ok(reply.text.includes(file));
  doc = {...doc, revision:'3', xml:'three'};
  const src = await page.locator('.dio-motion').getAttribute('src');
  assert.match(decodeURIComponent(src), /animateTransform.*from="-40 0"/);
  assert.match(decodeURIComponent(src), /color-scheme: dark"/);
  await frame.locator('body[data-loaded="three"]').waitFor();
  // The file link in a message opens the editor too; a phone cannot show a downloaded .drawio.
  await page.locator('.dio-dialog header button').click();
  await page.locator('.dio-dialog').waitFor({state:'detached'});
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
