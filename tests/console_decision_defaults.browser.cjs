// The secretary home's "when nobody answers a card in time" block (#1759): folded under the
// cards, it switches the safe scopes on and off through POST /defaults/decision-defaults, shows a
// scope only the server's file lists read-only, and says that publishing, sending, payment,
// deletion and production changes can never be switched on. A broken file disables the switches.
// Run: NODE_PATH=<dir with playwright> node tests/console_decision_defaults.browser.cjs
// SHOTS=<dir> also writes screenshots.
const { chromium } = require('playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const root = require('node:path').resolve(__dirname, '../claude_discord/console/static') + '/';
const card = {request_id: 1, id: 't42', thread_id: '42', kind: 'waiting', item_title: 'Teams 通知の文面', reasons: [],
  since: '2026-12-04T09:00:00Z', detail: {about: '月曜の案内文'}, card: {title: 'Teams 通知の文面をどちらにするか',
    context: '月曜の案内文。どちらも下書きで、送信はしません。', options: [{label: 'A案で書く', effect: '下書きを作る（送らない）', recommended: true},
    {label: 'B案で書く', effect: '下書きを作る（送らない）'}], deadline: '明日 9:00 までに答えがなければ A案で下書きを作ります'}};
const secretary = {decide: [card], decide_more: 0, review: [], review_more: 0, unexplained: [], unexplained_more: 0,
  working: [], working_more: 0, done_today: [], calm: false};
const items = [{id: 't42', title: 'Teams 通知の文面', thread_id: '42', status: 'waiting', bucket: 'me', running: false,
  priority: 2, focus: 100, last_activity_at: '2026-12-04T09:00:00Z'}];
const row = (key, label, enabled, source, switchable = true) => ({key, label, enabled, source, switchable});
const LABELS = {drafts: 'Write drafts…', readonly_checks: 'Read-only…'};
function initial(fileError) {
  return {enabled: false, store: true, file: {configured: true, error: fileError || null},
    scopes: [row('drafts', LABELS.drafts, false, 'default'), row('readonly_checks', LABELS.readonly_checks, false, 'default'),
      row('repo_pr', '個人リポジトリでブランチとPRを作るまで（マージはしない）', !fileError, 'file', false)]};
}

async function open(browser, width, height, fileError) {
  const page = await browser.newPage({viewport: {width, height}, locale: 'ja-JP'});
  const errors = [];
  const posts = [];
  let current = initial(fileError);
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('http://console.test/**', async (route) => {
    const req = route.request();
    const pathname = new URL(req.url()).pathname;
    if (pathname === '/') return route.fulfill({contentType: 'text/html', body: fs.readFileSync(root + 'index.html', 'utf8')});
    if (pathname.startsWith('/static/')) {
      const file = pathname.split('/').pop();
      const type = file.endsWith('.css') ? 'text/css' : file.endsWith('.js') ? 'text/javascript' : 'image/svg+xml';
      return route.fulfill({contentType: type, body: fs.readFileSync(root + file)});
    }
    if (pathname.endsWith('/defaults/decision-defaults')) {
      if (req.method() === 'POST') {
        const body = JSON.parse(req.postData());
        posts.push(body);
        current = {...current, scopes: current.scopes.map((s) => s.key === body.scope
          ? {...s, enabled: body.mode === 'on', source: 'console'} : s)};
        current.enabled = current.scopes.some((s) => s.enabled);
      }
      return route.fulfill({contentType: 'application/json', body: JSON.stringify(current)});
    }
    if (pathname.endsWith('/secretary/events')) return route.fulfill({status: 204, body: ''});
    let data = {};
    if (pathname.endsWith('/board')) data = {items, slots: {}, places: [], secretary};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.evaluate(() => { localStorage.setItem('lang', 'ja'); localStorage.setItem('view', 'secretary'); });
  await page.reload();
  await page.waitForFunction(() => typeof state !== 'undefined' && state.items.length === 1);
  await page.evaluate(() => setView('secretary'));
  return {page, errors, posts};
}

(async () => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  for (const [width, height] of [[1280, 900], [390, 844]]) {
    const {page, errors, posts} = await open(browser, width, height);
    const block = page.locator('.sec-defaults');
    await block.waitFor();
    // Folded by default; the summary says what proceeds without opening it.
    const details = block.locator('details');
    assert.equal(await details.evaluate((d) => d.open), false, 'folded by default');
    assert.match(await block.locator('summary').innerText(), /期限までに答えがないとき/);
    assert.equal(await block.locator('.dd-summary').innerText(), '推奨で進む: 設定ファイルの 1 件');
    if (process.env.SHOTS) await block.screenshot({path: `${process.env.SHOTS}/decision-defaults-folded-${width}.png`});
    await block.locator('summary').click();
    // The catalog is switchable; a scope only the file lists is shown, read-only.
    const drafts = block.locator('input[data-scope="drafts"]');
    const readonly = block.locator('input[data-scope="readonly_checks"]');
    const filed = block.locator('input[data-scope="repo_pr"]');
    assert.equal(await drafts.isDisabled(), false);
    assert.equal(await filed.isDisabled(), true, 'a file-only scope is read-only');
    assert.equal(await filed.isChecked(), true);
    assert.match(await block.innerText(), /下書き・メモ・資料を作る（公開・送信はしない）/);
    assert.match(await block.innerText(), /公開・送信・支払い・削除・本番の変更はオンにできず/);
    // Switching sends exactly the catalog key and on/off, and the summary follows.
    await drafts.check();
    await page.waitForFunction(() => document.querySelector('.sec-defaults .dd-summary')?.textContent === '推奨で進む: 下書き / 設定ファイルの 1 件');
    assert.deepEqual(posts, [{scope: 'drafts', mode: 'on'}]);
    assert.equal(await page.locator('.sec-defaults details').evaluate((d) => d.open), true, 'stays open after a redraw');
    assert.equal(await page.locator('.sec-defaults input[data-scope="drafts"]').isChecked(), true);
    if (process.env.SHOTS) await page.screenshot({path: `${process.env.SHOTS}/decision-defaults-${width}.png`, fullPage: false});
    await page.locator('.sec-defaults input[data-scope="drafts"]').uncheck();
    await page.waitForFunction(() => !document.querySelector('.sec-defaults .dd-summary')?.textContent.includes('下書き'));
    assert.deepEqual(posts[1], {scope: 'drafts', mode: 'off'});
    assert.equal(await readonly.isChecked(), false);
    assert.deepEqual(errors, []);
    await page.close();
  }
  // A broken scope file: everything is off and nothing can be switched on.
  const {page, errors, posts} = await open(browser, 1280, 900, 'cannot read /etc/ccdb/defaults.json');
  await page.locator('.sec-defaults summary').click();
  assert.match(await page.locator('.sec-defaults .dd-warn').innerText(), /設定ファイルが壊れているため、すべてオフ/);
  assert.equal(await page.locator('.sec-defaults input[data-scope="drafts"]').isDisabled(), true);
  assert.match(await page.locator('.sec-defaults .dd-summary').innerText(), /オフ/);
  assert.deepEqual(posts, []);
  assert.deepEqual(errors, []);
  await browser.close();
  console.log('console_decision_defaults: ok');
})().catch((err) => { console.error(err); process.exit(1); });
