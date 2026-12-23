// Note viewer "Ask AI": request box, follow-ups, thread list, reload when the AI writes.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_noteask.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {staticAsset} = require('./console_static.cjs');

const NOTE = '02_Contexts/Work/Site/status.md';

async function launch(t, server) {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width:1280,height:900},locale:'ja-JP'});
  page.setDefaultTimeout(10000);
  await page.route('http://console.test/**', async route => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    if (p.endsWith('/vendor-codemirror.min.js')) return route.fulfill({status: 404, body: ''});
    const asset = staticAsset(p);
    if (asset) return route.fulfill(asset);
    let data = {}, status = 200;
    if (p.endsWith('/board')) data = {items: server.items || [],slots:{},places:[]};
    else if (p.endsWith('/messages')) data = {messages: []};
    else if (p.endsWith('/workspace/note/ask')) {
      server.asks.push(JSON.parse(route.request().postData()));
      data = {item:{id:'t42'}}; status = 201;
    } else if (p.endsWith('/workspace/note/threads')) data = {revision: server.revision, threads: server.threads};
    else if (p.endsWith('/workspace/note')) data = {path: NOTE, revision: server.revision, modified: 0, text: server.text, links: {}};
    else if (p.endsWith('/workspace/backlinks')) data = {backlinks: []};
    else if (p.endsWith('/workspace/plan')) data = {available:false};
    else if (p.endsWith('/workspace')) data = {available:true,entries:[]};
    return route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
  });
  return page;
}

test('Ask AI from the note viewer', {timeout: 40000}, async t => {
  const server = {revision: 'r1', text: '# Site\nold state', threads: [], asks: []};
  const page = await launch(t, server);
  await page.goto('http://console.test/#focus');
  await page.evaluate((p) => window.ConsoleNotes.open(p), NOTE);
  await page.locator('.note-content h1').waitFor();

  // The button opens a request box; Ctrl+Enter sends path, revision and text.
  await page.locator('.note-ask-btn').click();
  const area = page.locator('.note-ask-text');
  await area.waitFor();
  assert.ok(await area.evaluate((el) => el === document.activeElement), 'the request box takes focus');
  await area.fill('先方がデザインを承認した');
  await area.press('Control+Enter');
  await page.locator('.toast').filter({hasText: 'AI に頼みました'}).waitFor();
  assert.deepEqual(server.asks[0], {path: NOTE, revision: 'r1', text: '先方がデザインを承認した'});
  assert.equal(await page.locator('.note-ask-compose').count(), 0, 'the box closes after sending');

  // The thread shows up with an open link; "ask more" continues it.
  server.threads = [{id: 't42', title: '📝 status: 先方が…', status: 'running', running: true}];
  await page.evaluate(() => window.ConsoleNoteAsk.refresh());
  const row = page.locator('.note-ask-threads li');
  await row.waitFor();
  assert.ok((await row.innerText()).includes('実行中'));
  assert.equal(await row.locator('a').getAttribute('href'), '#focus/t42');
  await row.locator('button').click();
  assert.equal(await page.locator('.note-ask-target').inputValue(), 't42');
  await area.fill('フッターも直して');
  await page.locator('.note-ask-compose .btn.primary').click();
  await page.waitForFunction(() => document.querySelectorAll('.note-ask-compose').length === 0);
  assert.equal(server.asks[1].item, 't42');

  // The AI wrote the note: the viewer reloads it.
  server.revision = 'r2'; server.text = '# Site\nnew state';
  await page.evaluate(() => window.ConsoleNoteAsk.refresh());
  await page.locator('.note-content').filter({hasText: 'new state'}).waitFor();

  // While a request is being typed, a change is only announced.
  await page.locator('.note-ask-btn').click();
  await area.fill('書きかけ');
  server.revision = 'r3'; server.text = '# Site\nnewer state';
  await page.evaluate(() => window.ConsoleNoteAsk.refresh());
  await page.locator('.note-ask-banner').waitFor();
  assert.ok((await page.locator('.note-content').innerText()).includes('new state'));
  assert.equal(await area.inputValue(), '書きかけ');
  // Escape inside the box does not close the viewer and lose the text.
  await area.press('Escape');
  assert.equal(await page.evaluate(() => window.ConsoleNotes.isOpen()), true);
  await page.locator('.note-ask-banner button').click();
  await page.locator('.note-content').filter({hasText: 'newer state'}).waitFor();

  // Unsaved edits: the person saves first.
  await page.locator('.note-edit-btn').click();
  const editor = page.locator('.note-edit textarea').first();
  await editor.waitFor();
  await editor.fill('# Site\nmy unsaved edit');
  await page.locator('.note-ask-btn').click();
  await page.locator('.toast').filter({hasText: '先に保存'}).waitFor();
  assert.equal(await page.locator('.note-ask-compose').count(), 0);
});

test('Ask AI while the editor has no changes closes it and opens the box', {timeout: 30000}, async t => {
  const server = {revision: 'r1', text: '# Site\nstate', threads: [], asks: []};
  const page = await launch(t, server);
  await page.goto('http://console.test/#focus');
  await page.evaluate((p) => window.ConsoleNotes.open(p), NOTE);
  await page.locator('.note-content h1').waitFor();
  await page.locator('.note-edit-btn').click();
  await page.locator('.note-edit textarea').first().waitFor();
  await page.locator('.note-ask-btn').click();
  await page.locator('.note-ask-text').waitFor();
  assert.equal(await page.locator('.note-edit').count(), 0);
});

test('Opening a thread from a note closes the note and shows the thread', {timeout: 30000}, async t => {
  const thread = {id: 't42', thread_id: '42', title: 'Site work', status: 'running', bucket: 'me', priority: 2};
  const server = {revision: 'r1', text: '# Site\nstate\n\n[in the text](/#focus/t42)', asks: [], items: [thread],
    threads: [{id: 't42', title: 'Site work', status: 'running', running: true}]};
  const page = await launch(t, server);
  const viewer = page.locator('#note-viewer');
  await page.goto('http://console.test/#focus');
  await page.evaluate((p) => window.ConsoleNotes.open(p), NOTE);

  // The Open button in the thread list above the note.
  await page.locator('.note-ask-threads a').click();
  await viewer.waitFor({state: 'hidden'});
  await page.waitForFunction(() => state.open === 't42' && location.hash === '#focus/t42');
  assert.equal(await page.evaluate(() => window.ConsoleNotes.isOpen()), false);
  assert.ok(await page.locator('#msgs').isVisible());

  // The browser's Back returns to the note; a thread link in its text behaves the same.
  await page.goBack();
  await page.locator('.note-content a').click();
  await viewer.waitFor({state: 'hidden'});
  assert.equal(await page.evaluate(() => location.hash), '#focus/t42');

  // Unsaved edits are kept unless the person agrees to drop them.
  await page.goBack();
  await page.locator('.note-content').waitFor();
  await page.locator('.note-edit-btn').click();
  await page.locator('.note-edit textarea').first().fill('[link](/#focus/t42) unsaved');
  const link = page.locator('.note-edit a[href$="#focus/t42"]');
  await link.waitFor();
  page.once('dialog', (d) => d.dismiss());
  await link.click();
  assert.equal(await viewer.isVisible(), true);
  assert.equal(await page.evaluate(() => location.hash.startsWith('#note/')), true);
  page.once('dialog', (d) => d.accept());
  await link.click();
  await viewer.waitFor({state: 'hidden'});
  assert.equal(await page.evaluate(() => location.hash), '#focus/t42');
});
