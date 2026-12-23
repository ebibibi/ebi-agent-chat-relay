// Going through completion candidates one at a time: read the end, finish, the next one is there.
// Run with Playwright installed: node --test tests/console_confirm.browser.cjs
// CONSOLE_SCREENSHOT_DIR=<dir> keeps screenshots.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const shots = process.env.CONSOLE_SCREENSHOT_DIR;

const ago = (minutes) => new Date(Date.now() - minutes * 60000).toISOString();
const cand = (id, title, minutes, extra = {}) => ({id, title, thread_id: id, status: 'candidate', bucket: 'candidate',
  priority: 2, last_activity_at: ago(minutes), ...extra});
const say = (kind, content, i) => ({id: `m${i}`, kind, is_bot: kind !== 'human', author: kind === 'human' ? '利用者' : 'AI',
  content, created_at: ago(30 - i)});
const long = Array.from({length: 60}, (_, i) => `- 確認した項目 ${i + 1}`).join('\n');

const items = () => [
  cand('a', '請求書の下書きを作る', 10),
  cand('b', '検索ページの表示崩れを直す', 20, {workspace_path: '自社製品/サイト'}),
  cand('p', '勉強会の資料をまとめる', 30), cand('k', '参考リンクを集める', 31, {parent_id: 'p'}),
  cand('d', 'バックアップの確認', 40),
  cand('blocked', '子が作業中の親', 5),
  {id: 'w', title: '作業中の子', thread_id: 'w', parent_id: 'blocked', status: 'running', bucket: 'ai', running: true, priority: 2,
    last_activity_at: ago(1)},
];
const talk = {
  a: [say('human', '前の依頼', 0), say('agent', '前の答え', 1), say('human', '請求書を作って', 2), say('activity', 'tool call', 3),
    say('agent', `下書きを作りました。\n\n${long}\n\n**このまま送ってもいいですか？**`, 4)],
  b: [say('human', '表示崩れを直して。'.repeat(30), 0), say('agent', '直して公開しました。このスレッドは閉じて大丈夫そうです。', 1)],
  p: [say('human', '資料をまとめて', 0), say('agent', '資料をまとめ、共有フォルダーに置きました。', 1)],
  k: [say('agent', 'リンクを12件集めました。', 0)],
  d: [say('human', '確認して', 0), say('agent', '昨日のバックアップは成功しています。', 1)],
};

async function open(t, {viewport = {width: 1280, height: 900}, lang = 'ja', hash = '#candidate', hasTouch = false} = {}) {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport, locale: 'ja-JP', hasTouch});
  page.setDefaultTimeout(5000);
  const app = {page, items: items(), done: [], reopened: [], replies: [], fail: new Set(), gate: null, reads: []};
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, []));
  const set = (id, changes) => { app.items = app.items.map((i) => (i.id === id ? {...i, ...changes} : i)); };
  app.set = set;
  await routeConsole(page, async (route, {request, pathname}) => {
    const send = (data, status = 200) => route.fulfill({status, contentType: 'application/json', body: JSON.stringify(data)});
    const [, id, action] = pathname.match(/\/items\/([^/]+)\/(\w+)$/) || [];
    if (action === 'done') {
      if (app.gate) await app.gate;
      app.done.push(id);
      if (app.fail.has(id)) return send({error: 'Please retry'}, 503);
      set(id, {status: 'done', bucket: 'done'});
      return send({});
    }
    if (action === 'reopen') { app.reopened.push(id); set(id, {status: 'idle', bucket: 'idle'}); return send({}); }
    if (action === 'reply') {
      app.replies.push([id, request.postDataJSON().text]);
      set(id, {status: 'running', bucket: 'ai', running: true});
      return send({});
    }
    if (action === 'messages') { app.reads.push(id); return send({messages: talk[id] || []}); }
    if (pathname.endsWith('/board')) return send({items: app.items, slots: {}, places: []});
    if (pathname.endsWith('/workspace/handoff')) {
      const ids = request.postDataJSON().ids;
      return send(Object.fromEntries(ids.map((i) => [i, {open: i === 'b' ? 1 : null, earliest: null,
        tasks: i === 'b' ? [{path: 'x', file: 'status.md', line: 3, text: '🧑 公開後の見た目を確かめる', done: false, due: '2026-12-25'}] : []}])));
    }
    return send({});
  }, 'image/svg+xml');
  await page.goto(`http://console.test/?lang=${lang}${hash}`);
  await page.waitForFunction(() => state.items.length > 0);
  app.title = () => page.locator('.confirm-title h2').innerText();
  app.at = async (title) => {
    await page.waitForFunction((want) => document.querySelector('.confirm-title h2')?.textContent === want, title);
    await page.locator('.confirm-messages').waitFor();
    await page.waitForTimeout(400); // the guard against a double click
  };
  app.shot = (name) => shots && page.screenshot({path: `${shots}/${name}.png`});
  app.start = async () => {
    await page.evaluate(() => setView('candidate'));
    await page.locator('#bulk-bar .bulk-review').click();
    await app.at('請求書の下書きを作る');
  };
  return app;
}
const settle = (page) => page.waitForFunction(() => !document.querySelector('.confirm-progress').textContent.match(/保存中|saving/));

test('read the end, finish with one key, and the next card is there', async (t) => {
  const app = await open(t);
  const {page} = app;
  await app.start();
  assert.equal(await page.evaluate(() => location.hash), '#confirm');
  assert.match(await page.locator('.confirm-progress').innerText(), /残り 4件 ・ 完了 0件/);
  // The whole last answer is there, scrolled to its end, with the closing question pointed out.
  assert.ok(await page.locator('.confirm-messages strong', {hasText: 'このまま送ってもいいですか'}).isVisible());
  assert.ok(await page.evaluate(() => { const b = document.querySelector('.confirm-card'); return b.scrollTop > 0 && b.scrollHeight - b.scrollTop - b.clientHeight < 2; }));
  assert.equal(await page.locator('.confirm-flag.is-asking').count(), 1);
  assert.doesNotMatch(await page.locator('.confirm-messages').innerText(), /前の答え|tool call/);
  await app.shot('desktop-1-end');
  await page.locator('.confirm-earlier').evaluate((b) => b.click());
  await page.waitForFunction(() => document.querySelector('.confirm-messages')?.textContent.includes('前の答え'));
  assert.ok(await page.evaluate(() => { const b = document.querySelector('.confirm-card'); return b.scrollTop > 0; }),
    'earlier messages load above the text being read');

  await page.keyboard.press('ArrowRight');
  await app.at('検索ページの表示崩れを直す');
  assert.match(await page.locator('.confirm-flag.is-todo summary').innerText(), /未完了のTODOが1件/);
  assert.equal(await page.locator('.confirm-flag.is-asking').count(), 0);
  assert.match(await page.locator('.confirm-asked summary').innerText(), /依頼: 表示崩れを直して/);
  await app.shot('desktop-2-todo');
  await page.locator('.confirm-complete').click();

  // The family is one card; children finish before the parent and can be read first.
  await app.at('勉強会の資料をまとめる');
  assert.equal(await page.locator('.confirm-complete').innerText(), '✅ 親子2件を完了');
  await page.locator('.confirm-children > summary').click();
  await page.locator('.confirm-child > summary').click();
  await page.locator('.confirm-child-body', {hasText: 'リンクを12件集めました'}).waitFor();
  await app.shot('desktop-3-family');
  await page.keyboard.press('e');
  await app.at('バックアップの確認');
  await page.keyboard.press('ArrowRight');
  await page.locator('.confirm-end').waitFor();
  await settle(page);
  assert.deepEqual(app.done, ['a', 'b', 'k', 'p', 'd']);
  assert.match(await page.locator('.confirm-result').innerText(), /完了 4件/);
  assert.match(await page.locator('.confirm-blocked').innerText(), /1件/);
  assert.equal(await page.locator('.handoff-dialog').count(), 0, 'no dialog interrupts the run');
  await app.shot('desktop-4-finished');
  await page.keyboard.press('Escape');
  assert.equal(await page.locator('#confirm-panel').isHidden(), true);
  assert.equal(await page.evaluate(() => location.hash), '#candidate');
});

test('later, keep going and undo', async (t) => {
  const app = await open(t);
  const {page} = app;
  await app.start();
  await page.keyboard.press('ArrowDown');
  await app.at('検索ページの表示崩れを直す');
  await page.keyboard.press('ArrowRight');
  await app.at('勉強会の資料をまとめる');
  await page.keyboard.press('z');
  await app.at('検索ページの表示崩れを直す');
  await settle(page);
  assert.deepEqual([app.done, app.reopened], [['b'], ['b']]);
  assert.equal(await app.title(), '検索ページの表示崩れを直す', 'an undone thread stays although it is no longer marked');
  await page.keyboard.press('ArrowRight');
  await app.at('勉強会の資料をまとめる');

  await page.keyboard.press('ArrowLeft');
  await page.locator('.confirm-note').fill('e 表紙も付けて'); // letters are text here, not shortcuts
  await page.evaluate(() => refresh());
  assert.equal(await page.locator('.confirm-note').inputValue(), 'e 表紙も付けて', 'a poll keeps the note');
  await app.shot('desktop-5-keep');
  await page.keyboard.press('Control+Enter');
  await app.at('バックアップの確認');
  assert.deepEqual(app.replies, [['p', 'まだ完了ではありません。e 表紙も付けて']]);
  assert.equal(await page.locator('.confirm-undo').isDisabled(), true, 'a sent reply cannot be undone');

  // Its child is still a candidate of its own once the parent works again.
  await page.keyboard.press('ArrowRight');
  await app.at('参考リンクを集める');
  await page.keyboard.press('ArrowRight');
  await page.locator('.confirm-again').click();
  await app.at('請求書の下書きを作る');
  await settle(page);
  assert.deepEqual(app.done, ['b', 'b', 'd', 'k']);
});

test('a failure comes back with its error; nothing is finished unread or twice', async (t) => {
  const app = await open(t);
  const {page} = app;
  await app.start();
  app.fail.add('a');
  await page.locator('.confirm-complete').dblclick();
  await app.at('検索ページの表示崩れを直す');
  await settle(page);
  assert.deepEqual(app.done, ['a'], 'the second click of a double click finishes nothing');
  await page.keyboard.press('ArrowDown'); await page.keyboard.press('ArrowDown'); await page.keyboard.press('ArrowDown');
  await app.at('請求書の下書きを作る');
  assert.match(await page.locator('.confirm-flag.is-error').innerText(), /Please retry/);
  app.fail.clear();
  await page.keyboard.press('ArrowRight');
  await page.locator('.confirm-end').waitFor();
  await settle(page);
  assert.deepEqual(app.done, ['a', 'a']);
});

test('a thread that starts working again leaves the queue; the thread opens and Back returns', async (t) => {
  const app = await open(t, {lang: 'en', hash: '#confirm'});
  const {page} = app;
  await app.at('請求書の下書きを作る');
  assert.equal(await page.locator('.confirm-complete').innerText(), '✅ Complete');
  await page.locator('.confirm-thread').click();
  await page.waitForFunction(() => state.open === 'a' && document.querySelector('#confirm-panel').hidden);
  await page.goBack();
  await app.at('請求書の下書きを作る');
  app.set('a', {status: 'running', bucket: 'ai', running: true});
  await page.evaluate(() => refresh());
  await app.at('検索ページの表示崩れを直す');
  assert.deepEqual(app.done, []);
});

test('on a phone: fits, big button, swipe right finishes and left leaves it for later', async (t) => {
  const app = await open(t, {viewport: {width: 390, height: 844}, hasTouch: true});
  const {page} = app;
  await app.start();
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  const box = await page.locator('.confirm-complete').boundingBox();
  assert.ok(box.width > 300 && box.height >= 48 && box.y + box.height <= 844, JSON.stringify(box));
  await app.shot('phone-1-end');
  const swipe = (dx) => page.evaluate((by) => {
    const el = document.querySelector('.confirm-card');
    const fire = (type, x) => el.dispatchEvent(new PointerEvent(type, {bubbles: true, isPrimary: true, pointerId: 7,
      pointerType: 'touch', clientX: x, clientY: 400}));
    fire('pointerdown', 200); fire('pointermove', 200 + by / 2); fire('pointermove', 200 + by); fire('pointerup', 200 + by);
  }, dx);
  await swipe(40);
  assert.equal(await app.title(), '請求書の下書きを作る', 'a short drag decides nothing');
  await swipe(150);
  await app.at('検索ページの表示崩れを直す');
  await app.shot('phone-2-todo');
  await swipe(-150);
  await app.at('勉強会の資料をまとめる');
  await settle(page);
  assert.deepEqual(app.done, ['a']);
});
