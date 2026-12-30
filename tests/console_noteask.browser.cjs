// Note viewer "Ask AI": the conversation beside the note, follow-ups, thread list, redraw when the AI writes.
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
    else if (p.endsWith('/messages')) data = {messages: server.messages || []};
    else if (p.endsWith('/live')) data = server.live || {running: false, live: null};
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

const say = (id, kind, content) => ({id, kind, is_bot: kind !== 'human', author: kind, content, created_at: '2026-01-05T09:00:00Z'});

test('Talk to the AI beside the note while it is redrawn', {timeout: 40000}, async t => {
  const long = Array.from({length: 60}, (_, i) => `- [ ] task ${i + 1}`).join('\n');
  const server = {revision: 'r1', text: `# Site\n${long}`, threads: [], asks: []};
  const page = await launch(t, server);
  const refresh = () => page.evaluate(() => window.ConsoleNoteAsk.refresh());
  await page.goto('http://console.test/#focus');
  await page.evaluate((p) => window.ConsoleNotes.open(p), NOTE);
  await page.locator('.note-content h1').waitFor();
  assert.equal(await page.locator('.note-ask-pane').count(), 0, 'reading a note shows the note alone');

  // The button opens the conversation to the right of the note; Ctrl+Enter sends.
  await page.locator('.note-ask-btn').click();
  const area = page.locator('.note-ask-text');
  await area.waitFor();
  assert.ok(await area.evaluate((el) => el === document.activeElement), 'the message box takes focus');
  const [note, pane] = [await page.locator('.note-body').boundingBox(), await page.locator('.note-ask-pane').boundingBox()];
  assert.ok(pane.x >= note.x + note.width - 1 && note.width > pane.width, 'note left, conversation right');
  server.threads = [{id: 't42', title: '📝 status: 先方が…', status: 'running', running: true}];
  server.messages = [say('1', 'human', '先方がデザインを承認した'), say('2', 'activity', 'tool call'), say('3', 'agent', 'ノートを直します')];
  server.live = {running: true, live: {activities: [{title: 'Edit', detail: 'status.md'}]}};
  await area.fill('先方がデザインを承認した');
  await area.press('Control+Enter');
  await page.locator('.note-ask-msgs .msg.agent').filter({hasText: 'ノートを直します'}).waitFor();
  assert.deepEqual(server.asks[0], {path: NOTE, revision: 'r1', text: '先方がデザインを承認した'});
  assert.equal(await area.inputValue(), '', 'the box is ready for the next message');
  assert.equal(await page.locator('.note-ask-msgs .activity').count(), 0);
  await page.locator('.note-ask-live').filter({hasText: 'Edit — status.md'}).waitFor();
  assert.equal(await page.locator('.note-ask-bar a').getAttribute('href'), '#focus/t42');

  // The next message continues the same thread.
  await area.fill('フッターも直して');
  await page.locator('.note-ask-compose .btn.primary').click();
  await page.waitForFunction(() => document.querySelector('.note-ask-text').value === '');
  assert.equal(server.asks[1].item, 't42');

  // The AI wrote the note while the next message is being typed: the note is redrawn where
  // the person was reading, the change is marked, and the typing is not disturbed.
  await area.fill('書きかけ');
  await page.locator('.note-body').evaluate((el) => { el.scrollTop = 200; });
  server.revision = 'r2'; server.text = server.text.replace('- [ ] task 50\n', '- [x] task 50 done\n');
  await refresh();
  const changed = page.locator('.note-changed');
  await changed.waitFor();
  assert.match(await changed.innerText(), /task 50 done/);
  assert.equal(await changed.count(), 1);
  assert.equal(await area.inputValue(), '書きかけ');
  assert.ok(await area.evaluate((el) => el === document.activeElement), 'focus stays in the message box');
  assert.equal(await page.locator('.note-body').evaluate((el) => el.scrollTop), 200);
  await page.locator('.note-changes').click();
  assert.ok(await changed.evaluate((el) => {
    const r = el.getBoundingClientRect(), b = document.querySelector('.note-body').getBoundingClientRect();
    return r.top >= b.top && r.bottom <= b.bottom;
  }), 'the button shows the change');

  // Escape in the pane does not close the note.
  await area.press('Escape');
  assert.equal(await page.evaluate(() => window.ConsoleNotes.isOpen()), true);

  // Unsaved edits: the person saves first, and an update does not replace the edit.
  await page.locator('.note-edit-btn').click();
  const editor = page.locator('.note-edit textarea').first();
  await editor.fill('# Site\nmy unsaved edit');
  await page.locator('.note-ask-compose .btn.primary').click();
  await page.locator('.toast').filter({hasText: '先に保存'}).waitFor();
  assert.equal(server.asks.length, 2);
  server.revision = 'r3';
  await refresh();
  await page.locator('.note-ask-banner').waitFor();
  assert.equal(await editor.inputValue(), '# Site\nmy unsaved edit');

  // Closing the pane gives the note its width back and keeps the draft.
  await page.locator('.note-ask-close').click();
  assert.equal(await page.locator('.note-ask-pane').count(), 0);
  await page.locator('.note-ask-btn').click();
  assert.equal(await area.inputValue(), '書きかけ');
});

test('A failed send keeps the message', {timeout: 30000}, async t => {
  const server = {revision: 'r1', text: '# Site\nstate', threads: [], asks: []};
  const page = await launch(t, server);
  await page.goto('http://console.test/#focus');
  await page.evaluate((p) => window.ConsoleNotes.open(p), NOTE);
  await page.locator('.note-ask-btn').click();
  await page.route('**/workspace/note/ask', (r) => r.fulfill({status: 500, contentType: 'application/json', body: '{"error":"boom"}'}));
  await page.locator('.note-ask-text').fill('keep me');
  await page.locator('.note-ask-compose .btn.primary').click();
  await page.waitForFunction(() => !document.querySelector('.note-ask-compose .btn.primary').disabled);
  assert.equal(await page.locator('.note-ask-text').inputValue(), 'keep me');
});

test('Asking with an unchanged editor closes the editor', {timeout: 30000}, async t => {
  const server = {revision: 'r1', text: '# Site\nstate', threads: [], asks: []};
  const page = await launch(t, server);
  await page.goto('http://console.test/#focus');
  await page.evaluate((p) => window.ConsoleNotes.open(p), NOTE);
  await page.locator('.note-content h1').waitFor();
  await page.locator('.note-edit-btn').click();
  await page.locator('.note-edit textarea').first().waitFor();
  await page.locator('.note-ask-btn').click();
  await page.locator('.note-ask-text').fill('更新して');
  assert.equal(await page.locator('.note-edit').count(), 1, 'talking and editing fit side by side');
  await page.locator('.note-ask-compose .btn.primary').click();
  await page.locator('.note-content h1').waitFor();
  assert.equal(await page.locator('.note-edit').count(), 0);
  assert.equal(server.asks.length, 1);
});

test('A note opened for a task finds its line and sends it along', {timeout: 30000}, async t => {
  const server = {revision: 'r1', text: '# Site\nnew line\n- [ ] ⏳ Submit **the list** <!-- ccdb:t1 -->\n- [ ] other', threads: [], asks: []};
  const page = await launch(t, server);
  await page.setViewportSize({width: 390, height: 800});
  await page.goto('http://console.test/#focus');
  // The card's line number is one behind the file.
  await page.evaluate((p) => window.ConsoleNotes.open(p, 2, {text: '⏳ Submit **the list**', talk: true}), NOTE);
  const about = page.locator('.note-ask-about');
  await about.waitFor();
  assert.match(await about.innerText(), /⏳ Submit the list/);
  assert.doesNotMatch(await about.innerText(), /ccdb/);
  assert.match(await page.locator('.note-target').innerText(), /Submit/);
  // On a phone the conversation is below the note, and both are on screen.
  const [note, pane] = [await page.locator('.note-body').boundingBox(), await page.locator('.note-ask-pane').boundingBox()];
  assert.ok(pane.y >= note.y + note.height - 1 && note.height > 150 && pane.y + pane.height <= 801);
  await page.locator('.note-ask-text').fill('提出済み');
  await page.locator('.note-ask-text').press('Control+Enter');
  await page.waitForFunction(() => document.querySelector('.note-ask-about').hidden);
  assert.equal(server.asks[0].about, '- [ ] ⏳ Submit **the list** <!-- ccdb:t1 -->');
});

test('Changed lines and moved lines of an update', {timeout: 30000}, async t => {
  const page = await launch(t, {revision: 'r1', text: '', threads: [], asks: []});
  await page.goto('http://console.test/#focus');
  const track = (a, b, line) => page.evaluate(([x, y, n]) => {
    const got = window.ConsoleNoteChanges.track(x, y);
    return [got.lines, got.map(n)];
  }, [a, b, line]);
  assert.deepEqual(await track('a\nb\nc', 'a\nb\nc', 2), [[], 2]);
  assert.deepEqual(await track('a\nb\nc', 'a\nB\nc', 2), [[2], 2]);
  assert.deepEqual(await track('a\nb\nc', 'x\ny\na\nb\nc', 3), [[1, 2], 5]);
  assert.deepEqual(await track('a\nb\nc\nd', 'a\nd', 4), [[2], 2]);
  assert.deepEqual(await track('a\nb\nc\nd\ne', 'a\nB\nc\nD\ne', 4), [[2, 4], 4]);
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
