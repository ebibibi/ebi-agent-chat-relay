// The secretary's one-tap cards (#1828): completion candidates, waits without a request,
// stopped threads and unstarted goal tasks — each answered with one tap through an endpoint
// the Console already has (reply, done, item PATCH, /workspace/run).
// Run: NODE_PATH=<dir with playwright> node --test tests/console_secretary_quick.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const ago = (minutes) => new Date(Date.now() - minutes * 60000).toISOString().replace(/\.\d+Z$/, 'Z');
const row = (id, title, status, bucket, extra = {}) =>
  ({id, thread_id: id.slice(1), title, status, bucket, priority: 2, tags: [], last_activity_at: ago(30), ...extra});
const items = [
  row('t1', 'Weekly digest', 'candidate', 'candidate'),
  row('t2', 'Invoice export', 'waiting', 'me', {focus: 100}),
  row('t3', 'Refactor parser', 'idle', 'idle'),
  row('t4', 'Old cleanup', 'idle', 'idle'),
  row('t5', 'Docs pass', 'idle', 'idle'),
  row('t6', 'Fourth stop', 'idle', 'idle'),
  row('t7', 'Release notes', 'candidate', 'candidate'),
];
const line = (id, extra = {}) => ({id, title: items.find((i) => i.id === id).title, since: ago(30), ...extra});
const secretary = {
  decide: [], decide_more: 0, review: [], review_more: 0,
  unexplained: [line('t2', {status: 'waiting'})], unexplained_more: 0,
  candidates: [line('t1'), line('t7')], candidates_more: 0,
  idle: [line('t3'), line('t4'), line('t5'), line('t6')], idle_more: 2,
  working: [], working_more: 0,
  done_today: [{...line('t1'), candidate: true}, {...line('t7'), candidate: true}], calm: false,
};
const longText = ['First line of the report.', 'Second line.', 'Third.', 'Fourth.', 'Fifth.', 'Sixth line is cut.'].join('\n');
const goals = {goals: [{id: 'g12345678', title: 'Ship the AD check', state: 'active', tasks: {open: 5, list: [
  {path: 'P/ad', line: 9, text: '🧑 Approve', role: 'owner', window: 'overdue', revision: 'r1', name: 'ad'},
  {path: 'P/ad', file: 'status.md', line: 10, text: '⏳ Reply <!-- ccdb:t77 -->', role: 'waiting', window: 'week', revision: 'r1', name: 'ad'},
  {path: 'P/ad', line: 11, text: '🤖 Outline', role: 'ai', window: 'today', revision: 'r1', name: 'ad'},
  {path: 'P/ad', line: 12, text: 'Write the sales page', revision: 'r1', thread: null, name: 'ad'},
  {path: 'P/ad', line: 13, text: 'Already running', revision: 'r1', thread: 't9', name: 'ad'}]}}]};

async function open(t, {board = () => ({items, secretary}), onDone = () => {}, fail = new Set()} = {}) {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport: {width: 1280, height: 1400}, locale: 'ja-JP'});
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const calls = [];
  const snapshot = structuredClone(goals);
  await routeConsole(page, async (route, {request: req, pathname: p}) => {
    if (req.method() !== 'GET' && !p.endsWith('/timing')) calls.push({method: req.method(), path: p, body: req.postDataJSON()});
    let data = {};
    if (p.endsWith('/board')) data = {slots: {}, places: [], views: [], ...board()};
    else if (p.endsWith('/items/t1/messages')) data = {messages: [
      {kind: 'agent', content: 'older'}, {kind: 'activity', content: 'tool call'},
      {kind: 'agent', content: longText}, {kind: 'human', content: 'thanks'}]};
    else if (p.endsWith('/messages')) data = {messages: [{kind: 'agent', content: `Last words of ${p.split('/')[4]}`}]};
    else if (p.endsWith('/goals')) data = snapshot;
    else if (p.endsWith('/workspace/plan')) data = {available: false};
    else if (p.endsWith('/workspace')) data = {available: false, entries: []};
    else if (p.endsWith('/secretary/events')) return route.fulfill({status: 204, body: ''});
    else if (p.endsWith('/reply')) data = {status: 'delivered'};
    else if (p.endsWith('/workspace/run')) { snapshot.goals[0].tasks.list.find(row => row.line === req.postDataJSON().line).thread = 'c1'; data = {item: {id: 'c1'}}; }
    else if (p.endsWith('/done') && fail.has(p.split('/')[4])) return route.fulfill({status: 500, contentType: 'application/json', body: JSON.stringify({error: 'boom'})});
    else if (p.endsWith('/done')) { onDone(p.split('/')[4]); data = {item: {id: p.split('/')[4]}}; }
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/#secretary');
  await page.waitForFunction(() => state.items.length > 0);
  return {page, calls, errors};
}

test('candidates, waits, stops and goal tasks are one-tap cards', {timeout: 30000}, async (t) => {
  const {page, calls, errors} = await open(t);
  const candidates = page.locator('.sec-candidates .sq-card');
  assert.equal(await candidates.count(), 2);
  // The agent's last words, verbatim and cut to five lines; never the human's or activity.
  await page.waitForFunction(() => document.querySelector('.sec-candidates .sq-quote')?.textContent.includes('First line'));
  const quote = await candidates.first().locator('.sq-quote').innerText();
  assert.match(quote, /First line of the report\.\nSecond line\./);
  assert.doesNotMatch(quote, /Sixth line/);
  assert.match(quote, /…$/);
  // A candidate with a card is not listed again under "finished today".
  assert.equal(await page.locator('.sec-done').getByText('Weekly digest').count(), 0);

  // The wait without a request and the first three stops; the rest one click away.
  assert.match(await page.locator('.sec-unexplained').innerText(), /❓ AIが質問中[\s\S]*Invoice export[\s\S]*Last words of t2/);
  const stops = page.locator('.sec-idle .sq-card');
  assert.equal(await stops.count(), 3);
  await page.locator('.sec-idle').getByRole('button', {name: 'ほか 3 件を表示'}).click();
  assert.equal(await stops.count(), 4);

  // Goal tasks nobody has started; one already running is not offered again.
  await page.locator('.sec-goals-later .sq-card').first().waitFor();
  assert.equal(await page.locator('.sec-goals-later .sq-card').count(), 1);
  assert.match(await page.locator('.sec-goals-later').innerText(), /Write the sales page[\s\S]*目標：Ship the AD check/);

  assert.match(await page.locator('.sec-goals-overdue').innerText(), /AIに準備だけ依頼/);
  assert.match(await page.locator('.sec-goals-week').innerText(), /状況確認・催促案のみ/);
  assert.match(await page.locator('.sec-goals-today').innerText(), /Outline/);

  // ▶ Continue: the reply endpoint, as if typed in the thread.
  await stops.first().getByRole('button', {name: '▶ 続けて'}).click();
  await page.locator('.sec-idle .sq-card.sent').waitFor();
  assert.deepEqual(calls.find((c) => c.path.endsWith('/items/t3/reply')).body, {text: '続けてください。'});

  // ⏬ Later: only the order changes; the card stays usable, not marked as handled.
  await stops.nth(2).getByRole('button', {name: '⏬ 後回し'}).click();
  await page.getByText('一覧の最後に回しました').waitFor();
  assert.deepEqual(calls.find((c) => c.method === 'PATCH' && c.path.endsWith('/items/t5')).body, {later: true});
  assert.equal(await page.locator('.sec-idle .sq-card.sent').count(), 1);

  // ⏸ Hold: the item is snoozed until tomorrow 9:00 through the item PATCH.
  await stops.nth(1).getByRole('button', {name: '⏸ 明日まで保留'}).click();
  await page.waitForFunction(() => document.querySelectorAll('.sec-idle .sq-card.sent').length === 2);
  const snooze = calls.find((c) => c.method === 'PATCH' && c.path.endsWith('/items/t4'));
  const until = new Date(snooze.body.snoozed_until);
  assert.equal(until.getHours(), 9);
  assert.ok(until > new Date());

  // ✏️ Other instruction: free text to the thread.
  await page.locator('.sec-unexplained .sq-card').getByRole('button', {name: '✏️ 別の指示'}).click();
  await page.locator('.sec-unexplained textarea').fill('請求書は来月分も出して');
  await page.locator('.sec-unexplained').getByRole('button', {name: '送る'}).click();
  await page.locator('.sec-unexplained .sq-card.sent').waitFor();
  assert.deepEqual(calls.find((c) => c.path.endsWith('/items/t2/reply')).body, {text: '請求書は来月分も出して'});

  // まだ続ける with a note.
  const second = candidates.nth(1);
  await second.getByRole('button', {name: 'まだ続ける'}).click();
  await second.locator('textarea').fill('CHANGELOG が未更新');
  await second.getByRole('button', {name: '送る'}).click();
  await page.waitForFunction(() => document.querySelectorAll('.sec-candidates .sq-card.sent').length === 1);
  assert.deepEqual(calls.find((c) => c.path.endsWith('/items/t7/reply')).body,
    {text: 'まだ完了ではありません。CHANGELOG が未更新'});

  // ✓ Complete: the same finish as the detail pane's button.
  await candidates.first().getByRole('button', {name: '✓ 完了にする'}).click();
  await page.waitForFunction(() => document.querySelectorAll('.sec-candidates .sq-card.sent').length === 2);
  assert.ok(calls.some((c) => c.method === 'POST' && c.path.endsWith('/items/t1/done')));

  // ▶ Have AI start it: the goals dashboard's own run endpoint, with the goal.
  await page.locator('.sec-goals-later').getByRole('button', {name: '▶ AIに始めさせる'}).click();
  await page.locator('.sec-goals-later').waitFor({state: 'detached'});
  assert.deepEqual(calls.find((c) => c.path.endsWith('/workspace/run')).body,
    {path: 'P/ad', line: 12, revision: 'r1', goal: 'g12345678'});
  assert.deepEqual(errors, []);
  console.log('Secretary one-tap cards: passed');
});

test('the candidates heading completes every candidate card at once, folded ones too', {timeout: 30000}, async (t) => {
  // Four candidates (one folded under "show more"), one more the server only counted.
  const ids = ['t1', 't7', 't8', 't9'];
  const finished = new Set();
  const extra = [row('t8', 'Changelog', 'candidate', 'candidate'), row('t9', 'Folded one', 'candidate', 'candidate')];
  const board = () => {
    const all = [...items, ...extra].map((i) => finished.has(i.id) ? {...i, status: 'done', bucket: 'done'} : i);
    const left = ids.filter((id) => !finished.has(id));
    return {items: all, secretary: {...secretary, done_today: [], candidates_more: left.length ? 1 : 0,
      candidates: left.map((id) => ({id, title: all.find((i) => i.id === id).title, since: ago(30)}))}};
  };
  const {page, calls, errors} = await open(t, {board, onDone: (id) => finished.add(id)});
  const block = page.locator('.sec-candidates');
  assert.equal(await block.locator('.sq-card').count(), 3);
  const all = block.locator('.sec-head').getByRole('button', {name: '🏁 完了候補をすべて完了（4件）'});
  await all.waitFor();

  // Cancelling the confirmation completes nothing.
  page.once('dialog', (d) => d.dismiss());
  await all.click();
  assert.equal(calls.filter((c) => c.path.endsWith('/done')).length, 0);

  let prompt = '';
  page.once('dialog', (d) => { prompt = d.message(); d.accept(); });
  await all.click();
  await page.waitForFunction(() => !document.querySelector('.sec-candidates'));
  assert.match(prompt, /完了候補 4件をすべて完了/);
  assert.deepEqual(calls.filter((c) => c.path.endsWith('/done')).map((c) => c.path.split('/')[4]).sort(), ids);
  assert.deepEqual(errors, []);
  console.log('Secretary complete-all candidates: passed');
});

test('the complete-all button is in English on an English page', {timeout: 30000}, async (t) => {
  const {page} = await open(t);
  await page.evaluate(() => { document.documentElement.lang = 'en'; render(); });
  await page.locator('.sec-candidates .sec-head').getByRole('button', {name: '🏁 Complete all candidates (2)'}).waitFor();
});

test('a failed candidate stays, and the retry is shown on the secretary page', {timeout: 30000}, async (t) => {
  const finished = new Set();
  const fail = new Set(['t7']);
  const board = () => {
    const all = items.map((i) => finished.has(i.id) ? {...i, status: 'done', bucket: 'done'} : i);
    return {items: all, secretary: {...secretary, done_today: [],
      candidates: secretary.candidates.filter((c) => !finished.has(c.id))}};
  };
  const {page} = await open(t, {board, onDone: (id) => finished.add(id), fail});
  page.on('dialog', (d) => d.accept());
  await page.locator('.sec-candidates .sec-head').getByRole('button', {name: '🏁 完了候補をすべて完了（2件）'}).click();
  await page.locator('#bulk-errors li').waitFor();
  assert.ok(await page.locator('#bulk-bar').isVisible());
  assert.match(await page.locator('#bulk-errors').innerText(), /Release notes/);
  assert.equal(await page.locator('.sec-candidates .sq-card').count(), 1);
  fail.clear();
  await page.locator('#bulk-finish').click();
  await page.waitForFunction(() => !document.querySelector('.sec-candidates'));
  assert.ok(!(await page.locator('#bulk-bar').isVisible()));
});

test('going back from handoff review leaves the candidate actionable', async t => {
  const {page, calls} = await open(t);
  await page.evaluate(() => { window.ConsoleWorkspace.available = () => true; });
  const candidate = page.locator('.sec-candidates .sq-card').first();
  await candidate.locator('.sq-complete').click();
  await page.locator('dialog').getByText('戻る').click();
  await page.waitForFunction(() => document.querySelector('.sec-candidates .sq-complete:enabled'));
  assert.equal(await candidate.locator('.sq-complete:enabled').count(), 1);
  assert.ok(!calls.some(c => c.path.endsWith('/done')));
});

test('a goal task that is already done can be completed or corrected in its note', {timeout: 30000}, async (t) => {
  const {page, calls, errors} = await open(t);
  const card = page.locator('.sec-goals-week .sq-card');
  await card.waitFor();
  assert.doesNotMatch(await card.innerText(), /ccdb/);
  // Waiting or the AI's move: the person can close every task.
  for (const block of ['overdue', 'week', 'today', 'later'])
    assert.equal(await page.locator(`.sec-goals-${block} .sq-task-done`).count(), 1, block);
  await card.getByRole('button', {name: '✓ 完了にする'}).click();
  for (let n = 0; n < 50 && !calls.some((c) => c.path.endsWith('/workspace/tasks')); n += 1) await page.waitForTimeout(50);
  const done = calls.find((c) => c.path.endsWith('/workspace/tasks'));
  assert.deepEqual([done.method, done.body], ['PATCH', {path: 'P/ad', line: 10, revision: 'r1', done: true}]);

  await card.locator('.sq-note').click();
  await page.waitForFunction(() => location.hash === '#note/02_Contexts/P/ad/status.md');
  await page.locator('#note-viewer').waitFor();
  assert.deepEqual(errors, []);
});
