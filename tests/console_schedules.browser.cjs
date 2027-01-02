// 🗓 Schedules (#2751): a first schedule from a template, its result the next day, and the
// conversation behind it, against a small stateful double of /console/api/schedules.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { launchBrowser } = require('./console_browser.cjs');
const { routeConsole } = require('./console_static.cjs');

const API = '/console/api/schedules';
const LATER = '2031-05-05T09:00:00+09:00', RAN = '2031-05-04T09:00:00+09:00';
const task = (id, name, more = {}) => ({ key: `task:${id}`, source: 'task', id, name, once: false, rule: { type: 'daily', time: '09:00' },
  state: 'active', running: false, next_run_at: LATER, last_run: null, last_run_at: null, prompt: 'Do it', item_id: null,
  working_dir: null, backend: null, model: null, attention: false, ...more });
const ran = (key, name, status, more = {}) => ({ ref: `${key}-${status}`, schedule: key, source: key.split(':')[0], name, status, trigger: 'schedule',
  started_at: RAN, finished_at: RAN, duration_seconds: 95, item_id: 't501', error: null, summary: null, attempt: null, ...more });

async function open(t, { lang = 'en', width = 1280, schedules = [], runs = [], hash = '#schedules', refuse = {}, available = true, title = 'Morning digest' } = {}) {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({ viewport: { width, height: 844 }, isMobile: width < 900, hasTouch: width < 900, timezoneId: 'Asia/Tokyo' });
  page.setDefaultTimeout(5000);
  const errors = [], writes = [], asked = [], db = { schedules, runs };
  page.on('pageerror', (e) => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, []));
  const item = { id: 't501', thread_id: '501', title, status: 'idle', bucket: 'idle', priority: 2, tags: [], last_activity_at: RAN };
  await routeConsole(page, async (route, { request, url, pathname }) => {
    const reply = (json, status = 200) => route.fulfill({ json, status });
    if (pathname.startsWith(API)) {
      const method = request.method(), rest = pathname.slice(API.length), body = method === 'GET' ? null : request.postDataJSON();
      if (method !== 'GET') {
        writes.push([method, rest, body]);
        assert.equal(request.headers()['x-console-request'], '1');
        if (refuse[method]) return reply({ error: refuse[method] }, 409);
      }
      const attention = db.schedules.filter((row) => row.attention).length;
      if (rest === '/summary') return reply({ attention });
      if (rest === '/preview') { asked.push(JSON.parse(url.searchParams.get('rule'))); return reply({ next_runs: [LATER] }); }
      if (rest === '/runs') {
        const bad = url.searchParams.get('status') === 'failed', only = url.searchParams.get('schedule'), source = url.searchParams.get('source');
        const before = Number(url.searchParams.get('before') || 0);
        const found = db.runs.filter((run) => (!bad || run.status !== 'success') && (!only || run.schedule === only) && (!source || run.source === source)).slice(before);
        return reply({ runs: found.slice(0, 20), next: found.length > 20 ? before + 20 : null });
      }
      if (rest === '/ack') { db.schedules = db.schedules.map((row) => row.key === body.schedule ? { ...row, attention: false } : row); return reply({ ok: true }); }
      if (rest === '/note-filing') {
        db.schedules = db.schedules.map((row) => row.provider ? { ...row, provider: { ...row.provider, contexts: body.contexts } } : row);
        return reply({ ok: true });
      }
      const id = Number(rest.split('/')[1]);
      if (method === 'POST' && !rest) {
        db.schedules = [...db.schedules, task(1, body.name, { rule: body.rule, prompt: body.prompt })];
        if (body.run_now) db.runs = [ran('task:1', body.name, 'success', { trigger: 'manual', summary: 'Three stories today' })];
        return reply({ id: 1, key: 'task:1' }, 201);
      }
      if (method === 'DELETE') db.schedules = db.schedules.filter((row) => row.id !== id);
      if (method === 'PATCH') db.schedules = db.schedules.map((row) => row.id === id ? { ...row, ...body,
        ...('enabled' in body ? { state: body.enabled ? 'active' : 'paused' } : {}) } : row);
      if (method !== 'GET') return reply({ ok: true });
      return reply({ available, schedules: db.schedules, attention, problems: [], finished_total: db.schedules.filter((r) => r.state === 'finished').length,
        zone: { name: 'JST', offset_minutes: 540 }, now: RAN, backends: ['claude', 'codex'], can_anonymize: true });
    }
    const routine = pathname.match(/\/automation\/routines\/([\w-]+)$/);
    if (routine && request.method() === 'PUT') {
      const { enabled } = request.postDataJSON();
      writes.push(['PUT', routine[1], { enabled }]);
      if (refuse.PUT) return reply({ error: refuse.PUT }, 409);
      db.schedules = db.schedules.map((row) => row.id === routine[1] ? { ...row, state: enabled ? 'active' : 'paused', next_run_at: enabled ? LATER : null } : row);
      return reply({ ok: true });
    }
    if (pathname.endsWith('/board')) return reply({ items: [item], slots: {}, places: [] });
    if (pathname.endsWith('/usage')) return reply({ now: 1, backends: [] });
    if (pathname.endsWith('/messages')) return reply({ messages: [
      { id: '1', author: 'You', is_bot: false, kind: 'human', content: 'Collect the open questions', created_at: RAN },
      { id: '2', author: 'AI', is_bot: true, kind: 'agent', content: 'Here they are', created_at: RAN }] });
    return reply({});
  });
  await page.goto(`http://console.test/?lang=${lang}${hash}`);
  return { page, writes, asked, db, screen: page.locator('#page-schedules'), form: page.locator('.schedule-form') };
}
const noSideScroll = (page) => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
  [...document.querySelectorAll('#page-schedules, .schedule-form')].every((el) => el.scrollWidth <= el.clientWidth));

for (const [lang, width, words] of [
  ['en', 1280, { nav: '🗓 Schedules', template: 'Morning news', attempt: 'Create and try it now', open: 'Open conversation', done: 'Finished' }],
  ['ja', 390, { nav: '🗓 定期実行', template: '朝のニュースまとめ', attempt: '作成して、今すぐ1回試す', open: '会話を開く', done: '完了' }],
]) test(`a first schedule from a template, then its result and conversation (${lang} ${width})`, async (t) => {
  const { page, screen, form, writes, asked } = await open(t, { lang, width, hash: '#focus' });
  if (width < 900) await page.locator('#nav-toggle').click();
  const nav = page.locator('.nav-schedules');
  assert.match(await nav.textContent(), new RegExp(words.nav));
  await nav.click();
  await screen.locator('.sch-template').first().waitFor();
  assert.ok(await noSideScroll(page));
  await screen.locator('.sch-template', { hasText: words.template }).click();
  assert.equal(await form.locator('input[type=time]').inputValue(), '08:00');
  await form.locator('.sf-preview:not(:empty)').waitFor();
  assert.deepEqual(asked.at(-1), { type: 'weekdays', time: '08:00' });
  assert.ok(await noSideScroll(page));
  await form.getByRole('button', { name: words.attempt }).click();
  await form.waitFor({ state: 'detached' });
  const [method, path, body] = writes[0];
  assert.deepEqual([method, path, body.run_now, body.rule], ['POST', '', true, { type: 'weekdays', time: '08:00' }]);
  const result = screen.locator('.sch-results .sch-row');
  assert.match(await result.textContent(), new RegExp(`${words.done}.*${words.template}.*Three stories today`));
  await result.getByRole('button', { name: words.open }).click();
  await page.locator('#msgs').getByText('Here they are').waitFor();
  assert.match(page.url(), /#schedules\/t501$/);
});

test('failures are counted in the menu until they are checked', async (t) => {
  const key = 'task:7', bad = ran(key, 'Backup check', 'failed', { error: 'The model is not available' });
  const { page, screen, writes } = await open(t, { hash: '#focus',
    schedules: [task(7, 'Backup check', { attention: true, last_run: bad })], runs: [bad, ran(key, 'Backup check', 'success')] });
  const count = page.locator('.nav-schedules .count');
  await page.waitForFunction(() => document.querySelector('.nav-schedules .count').textContent === '1');
  await page.locator('.nav-schedules').click();
  const card = screen.locator('.sch-attention');
  assert.match(await card.textContent(), /1 failure to check.*Backup check.*The model is not available/);
  await screen.getByRole('button', { name: 'Failures only' }).click();
  await page.waitForFunction(() => document.querySelectorAll('.sch-results .sch-row').length === 1);
  await card.getByRole('button', { name: 'Checked' }).click();
  await card.waitFor({ state: 'detached' });
  assert.deepEqual(writes, [['POST', '/ack', { schedule: key, ref: bad.ref }]]);
  assert.equal(await count.textContent(), '');
});

for (const [lang, width, words] of [
  ['en', 1280, { all: 'All', ai: 'AI schedules', jobs: 'External jobs', bad: 'Failures only', history: 'Results: Nightly export' }],
  ['ja', 390, { all: 'すべて', ai: 'AIの予定', jobs: '外部ジョブ', bad: '失敗だけ', history: '結果を見る: Nightly export' }],
]) test(`results can be narrowed to the AI's own or to external jobs (${lang} ${width})`, async (t) => {
  const good = ran('task:1', 'Digest', 'success'), bad = ran('task:1', 'Digest', 'failed'), other = ran('job:nightly', 'Nightly export', 'success');
  const job = { ...task('nightly', 'Nightly export'), key: 'job:nightly', source: 'job', rule: { type: 'external', text: [] }, last_run: other };
  const { page, screen } = await open(t, { lang, width, schedules: [task(1, 'Digest'), job], runs: [other, good, bad] });
  const chip = (name) => screen.locator('.sch-filter').getByRole('button', { name, exact: true });
  const shows = (n) => page.waitForFunction((want) => document.querySelectorAll('.sch-results .sch-row').length === want, n);
  await shows(3);
  assert.ok(await noSideScroll(page));
  await chip(words.ai).click();
  await shows(2);
  assert.equal(await chip(words.ai).getAttribute('aria-pressed'), 'true');
  assert.equal(await chip(words.all).getAttribute('aria-pressed'), 'false');
  await chip(words.bad).click();
  await shows(1);
  await chip(words.jobs).click();
  await shows(0);
  await chip(words.all).click();
  await shows(3);
  // One schedule's results are never emptied by a kind chosen before.
  await chip(words.ai).click();
  await shows(2);
  await screen.getByRole('button', { name: words.history }).click();
  await shows(1);
  assert.match(await screen.locator('.sch-results .sch-row').textContent(), /Nightly export/);
  await chip(words.ai).click();
  await shows(2);
  assert.equal(await screen.locator('.sch-only').count(), 0);
});

test('without external jobs there is no kind to choose', async (t) => {
  const { screen } = await open(t, { schedules: [task(1, 'Digest')], runs: [ran('task:1', 'Digest', 'success')] });
  await screen.locator('.sch-results .sch-row').waitFor();
  assert.deepEqual(await screen.locator('.sch-filter .chip').allTextContents(), ['All', 'Failures only']);
});

test('edit, pause, resume, run once and delete by keyboard', async (t) => {
  const { page, screen, form, writes } = await open(t, { schedules: [task(3, 'Weekly review')] });
  const press = async (locator, key = 'Enter') => { await locator.focus(); await page.keyboard.press(key); };
  const button = (name) => screen.getByRole('button', { name: `${name}: Weekly review` });
  await press(button('Pause'));
  await button('Resume').waitFor();
  assert.match(await screen.locator('.sch-row').first().textContent(), /Paused/);
  await press(button('Resume'));
  await button('Pause').waitFor();
  await press(button('Run once now'));
  await page.waitForFunction(() => !document.querySelector('[data-k="run-task:3"]').ariaDisabled);
  assert.equal(await page.evaluate(() => document.activeElement.dataset.k), 'run-task:3', 'a redraw keeps the focus');
  await press(button('Edit'));
  await form.locator('h2').waitFor();
  assert.equal(await page.evaluate(() => document.activeElement.value), 'Weekly review');
  await form.locator('textarea').fill('Only this week');
  await press(form.getByRole('button', { name: 'Save' }));
  await form.waitFor({ state: 'detached' });
  await press(button('Edit'));
  await form.getByRole('radio', { name: 'Chosen days' }).check();
  await form.getByRole('checkbox', { name: 'Fri' }).check();
  await press(form.getByRole('button', { name: 'Save' }));
  await form.waitFor({ state: 'detached' });
  page.on('dialog', (dialog) => dialog.accept());
  await press(button('Edit'));
  await press(form.getByRole('button', { name: 'Delete' }));
  await screen.locator('.sch-welcome').waitFor();
  assert.deepEqual(writes.map(([method, path]) => `${method} ${path}`),
    ['PATCH /3', 'PATCH /3', 'POST /3/run', 'PATCH /3', 'PATCH /3', 'DELETE /3']);
  assert.equal('rule' in writes[3][2], false, 'a new text does not move the next run');
  assert.deepEqual(writes[4][2].rule, { type: 'weekly', time: '09:00', weekdays: ['mon', 'fri'] });
});

test('a refused schedule keeps what was typed, and closing asks first', async (t) => {
  const { page, screen, form } = await open(t, { lang: 'ja', refuse: { POST: 'A schedule with this name already exists.' } });
  await screen.locator('[data-k=create]').click();
  await form.locator('input[type=text]').first().fill('朝の確認');
  await form.locator('textarea').fill('確認して');
  await form.getByRole('button', { name: '作成する' }).click();
  assert.match(await form.getByRole('alert').textContent(), /同じ名前の予定がもうあります/);
  assert.equal(await form.locator('textarea').inputValue(), '確認して');
  page.once('dialog', (dialog) => dialog.dismiss());
  await page.keyboard.press('Escape');
  assert.equal(await form.count(), 1);
  page.once('dialog', (dialog) => dialog.accept());
  await page.keyboard.press('Escape');
  await form.waitFor({ state: 'detached' });
});

test('a conversation becomes a schedule', async (t) => {
  const { page, form, writes } = await open(t, { hash: '#idle/t501' });
  await page.locator('#msgs').getByText('Here they are').waitFor();
  await page.locator('.d-more').click();
  await page.locator('.make-schedule').click();
  assert.equal(await form.locator('input[type=text]').first().inputValue(), 'Morning digest');
  assert.equal(await form.locator('textarea').inputValue(), 'Collect the open questions');
  await form.getByRole('radio', { name: 'Continue this conversation' }).check();
  await form.getByRole('button', { name: 'Create', exact: true }).click();
  await page.locator('#page-schedules .sch-row').first().waitFor();
  assert.deepEqual([writes[0][2].item_id, writes[0][2].continue, writes[0][2].run_now], ['t501', true, false]);
});

for (const [title, name] of [
  ['🔄 [Scheduled] 朝のニュースまとめ', '朝のニュースまとめ'],
  ['🏁 🔄 [Scheduled] 🔄 [Scheduled] Morning news', 'Morning news'],
  ['Why [Scheduled] is in the title', 'Why [Scheduled] is in the title'],
  ['🔄 [Scheduled] ', '🔄 [Scheduled] '],
]) test(`the scheduled mark is not carried into a new name: ${title}`, async (t) => {
  const { page, form } = await open(t, { hash: '#idle/t501', title });
  await page.locator('.d-more').click();
  await page.locator('.make-schedule').click();
  assert.equal(await form.locator('input[type=text]').first().inputValue(), name);
});

test('one-time work and other timers are kept apart, and nothing unknown looks fine', async (t) => {
  const job = { ...task('nightly', 'Nightly export'), key: 'job:nightly', source: 'job', rule: { type: 'external', text: [] }, next_run_at: null };
  const check = { ...task('goal-check', 'Goal consistency check'), key: 'routine:goal-check', source: 'routine', state: 'paused',
    rule: { type: 'hours', hours: 24 }, next_run_at: null };
  const over = task(9, 'wakeup-thread-501', { once: true, state: 'finished', item_id: 't501', rule: { type: 'once', at: RAN }, next_run_at: null });
  const { screen } = await open(t, { schedules: [task(1, 'Daily'), over, job, check] }); // registered by an administrator
  const group = (name) => screen.locator('details', { has: screen.page().getByRole('heading', { name, exact: false }) });
  assert.equal(await group('Repeating (1)').locator('.sch-row').count(), 1);
  assert.equal(await group('Finished one-time work (1)').getAttribute('open'), null);
  assert.match(await group('Finished one-time work (1)').textContent(), /Continues “Morning digest”/);
  const row = group('Jobs of the external scheduler').locator('.sch-row');
  assert.match(await row.textContent(), /Timed by its own scheduler.*Next run unknown.*Last run unknown/);
  assert.equal(await row.getByRole('button').count(), 0);
  assert.equal(await group('Added by the administrator').getAttribute('open'), null);
});

test('what runs next is not hidden by a job that runs every few minutes', async (t) => {
  const at = (minutes) => new Date(Date.parse(RAN) + minutes * 6e4).toISOString();
  const job = (id, last, next) => ({ ...task(id, id), key: `job:${id}`, source: 'job', rule: { type: 'external', text: [] }, last_run_at: at(last), next_run_at: at(next) });
  const polls = ['poll-1', 'poll-2', 'poll-3'].map((id, n) => job(id, 0, 5 + n));
  const { screen } = await open(t, { schedules: [...polls, job('nightly', -1000, 440), job('morning', -900, 540)] });
  // No AI task yet: the templates are there, and so is what the other scheduler runs next.
  await screen.locator('.sch-template').first().waitFor();
  assert.deepEqual(await screen.locator('.sch-next li span').allTextContents(), ['poll-1', 'nightly', 'morning']);
});

test('older results load on request and stay after a refresh', async (t) => {
  const many = Array.from({ length: 25 }, (_, n) => ran('task:1', `Run ${n}`, 'success',
    { ref: String(n), started_at: new Date(Date.parse(RAN) - n * 36e5).toISOString() }));
  const { page, screen } = await open(t, { schedules: [task(1, 'Daily')], runs: many });
  await screen.getByRole('button', { name: 'Show more' }).click();
  await page.waitForFunction(() => document.querySelectorAll('.sch-results .sch-row').length === 25);
  await page.evaluate(() => window.ConsoleSchedules.load());
  assert.equal(await screen.locator('.sch-results .sch-row').count(), 25);
  assert.equal(await screen.getByRole('button', { name: 'Show more' }).count(), 0);
});

test('a relay without the scheduler says so', async (t) => {
  const { screen } = await open(t, { available: false });
  await screen.getByText('The scheduler is not running here').waitFor();
  assert.equal(await screen.locator('[data-k=create], .sch-template').count(), 0);
});

const filing = (provider, more = {}) => ({ ...task('note-filing', 'File notes'), key: 'routine:note-filing', source: 'routine', standard: true,
  rule: { type: 'interval', seconds: 60 }, state: 'paused', next_run_at: null, provider: { reason: null, version: null, ...provider }, ...more });

for (const [lang, width, words] of [
  ['en', 1280, { group: 'Standard jobs', name: 'File notes', what: /Files the records.*every minute/, needs: /needs Ebi Workspace.*optional.*2\.5 or later/, link: 'About Ebi Workspace',
    old: /2\.4\.0.*Update it to 2\.5 or later/, on: 'Switch on: File notes', off: 'Pause: File notes', blocked: /not under Git/, windows: /does not work on Windows yet/ }],
  ['ja', 390, { group: '標準ジョブ', name: 'ノートの取り込み', what: /記録を.*1分ごとに/, needs: /Ebi Workspace（任意）.*2\.5以降/, link: 'Ebi Workspaceの内容を見る',
    old: /2\.4\.0.*2\.5以降に更新/, on: '有効にする: ノートの取り込み', off: '停止: ノートの取り込み', blocked: /Gitで管理されていないか/, windows: /Windowsではまだ使えません/ }],
]) test(`the note filing job is explained, and switched on once it can be (${lang} ${width})`, async (t) => {
  const { page, screen, writes, db } = await open(t, { lang, width, schedules: [filing({ state: 'missing' })] });
  const group = screen.locator('details', { has: page.getByRole('heading', { name: words.group }) });
  const row = group.locator('.sch-row');
  const show = async (provider, more) => { db.schedules = [filing(provider, more)]; await page.evaluate(() => window.ConsoleSchedules.load()); };
  await row.waitFor();
  assert.match(await row.textContent(), words.what);
  assert.match(await row.textContent(), words.needs);
  const link = row.getByRole('link', { name: words.link });
  assert.equal(await link.getAttribute('href'), await page.evaluate(() => window.ConsoleWorkspace.intro().url));
  assert.equal(await link.getAttribute('rel'), 'noopener noreferrer');
  assert.equal(await row.getByRole('button').count(), 0, 'no switch that cannot work');
  assert.equal(await screen.locator('.sch-attention').count(), 0);
  assert.equal(await page.locator('.nav-schedules .count').textContent(), '');
  assert.ok(await noSideScroll(page));

  await show({ state: 'outdated', version: '2.4.0' });
  assert.match(await row.textContent(), words.old);
  assert.equal(await row.locator('button, a').count(), 0);
  await show({ state: 'outdated', reason: 'platform', version: '2.4.0' });
  assert.match(await row.textContent(), words.windows);
  assert.doesNotMatch(await row.textContent(), words.old, 'an update would not help on Windows');
  await show({ state: 'missing', reason: 'platform' });
  assert.match(await row.textContent(), words.windows);
  await show({ state: 'blocked', reason: 'not_git', version: '2.5.0' });
  assert.match(await row.textContent(), words.blocked);
  assert.equal(await row.getByRole('button').count(), 0);

  await show({ state: 'ready', version: '2.5.0' });
  await row.getByRole('button', { name: words.on }).focus();
  await page.keyboard.press('Enter');
  await row.getByRole('button', { name: words.off }).waitFor();
  assert.notEqual(await page.evaluate(() => document.activeElement.tagName), 'BODY', 'the keyboard keeps its place');
  await row.getByRole('button', { name: words.off }).focus();
  await page.keyboard.press('Space');
  await row.getByRole('button', { name: words.on }).waitFor();
  assert.deepEqual(writes, [['PUT', 'note-filing', { enabled: true }], ['PUT', 'note-filing', { enabled: false }]]);
  assert.ok(await noSideScroll(page));
});

for (const [lang, width, name, why] of [['en', 1280, 'Also bring in new contexts without a review', /AGENTS\.md.*wait for a person/],
  ['ja', 390, '新しいコンテキストも、確認なしで取り込む', /AGENTS\.md.*人の確認待ち/]]) test(`new contexts are the owner's choice (${lang} ${width})`, async (t) => {
  const { page, screen, writes, db } = await open(t, { lang, width, schedules: [filing({ state: 'ready', contexts: false })] });
  const box = screen.getByRole('checkbox', { name });
  assert.equal(await box.isChecked(), false);
  assert.match(await screen.locator('.sch-choice').textContent(), why);
  await box.focus();
  await page.keyboard.press('Space');
  await page.waitForFunction(() => document.querySelector('.sch-choice input').checked);
  assert.equal(await page.evaluate(() => document.activeElement.type), 'checkbox', 'the keyboard keeps its place');
  assert.deepEqual(writes, [['PUT', '/note-filing', { contexts: true }]]);
  assert.ok(await noSideScroll(page));
  await page.addScriptTag({ path: require.resolve('axe-core/axe.min.js') });
  assert.deepEqual(await page.evaluate(async () => (await axe.run('#page-schedules')).violations.map((rule) => rule.id)), []);
  db.schedules = [filing({ state: 'ready', contexts: null })];
  await page.evaluate(() => window.ConsoleSchedules.load());
  await box.waitFor({ state: 'detached' });
});

for (const [lang, width, says, link] of [['en', 1280, /only while the computer.*is awake.*runs once/, 'How to keep it running'],
  ['ja', 390, /起きていて.*1回だけ/, 'つけっぱなしにする方法（英語）']]) test(`the screen says what schedules need to run (${lang} ${width})`, async (t) => {
  for (const schedules of [[], [task(1, 'Morning digest')]]) {
    const { page, screen } = await open(t, { lang, width, schedules });
    const note = screen.locator('.sch-needs');
    await note.waitFor();
    assert.match(await note.textContent(), says);
    const guide = note.getByRole('link', { name: link });
    assert.equal(await guide.getAttribute('href'), 'https://github.com/ebibibi/ebi-agent-chat-relay/blob/main/docs/always-on.md');
    assert.equal(await guide.getAttribute('rel'), 'noopener noreferrer');
    assert.ok(await noSideScroll(page));
  }
});

test('a switched-on job whose product is gone says so and can be switched off', async (t) => {
  const { screen } = await open(t, { schedules: [filing({ state: 'missing' }, { state: 'active', next_run_at: LATER })] });
  const row = screen.locator('.sch-row');
  await row.waitFor();
  assert.match(await row.textContent(), /It is on, but cannot file notes right now/);
  assert.deepEqual(await row.getByRole('button').allTextContents(), ['Pause']);
});

test('a job that stopped being ready in the meantime says so in the reader\'s language', async (t) => {
  const { page, screen } = await open(t, { lang: 'ja', refuse: { PUT: 'This job cannot be used here at the moment.' }, schedules: [filing({ state: 'ready' })] });
  await screen.getByRole('button', { name: '有効にする' }).click();
  await page.getByText('いまは有効にできません').waitFor();
});

for (const width of [1280, 390]) test(`the screen and the form pass accessibility checks at ${width}`, async (t) => {
  const bad = ran('task:7', 'Backup check', 'failed', { error: 'Offline' });
  const { page, screen, form } = await open(t, { width, runs: [bad],
    schedules: [task(7, 'Backup check', { attention: true, last_run: bad }), filing({ state: 'missing' })] });
  await screen.locator('.sch-attention').waitFor();
  await page.addScriptTag({ path: require.resolve('axe-core/axe.min.js') });
  const check = async (root) => assert.deepEqual(await page.evaluate(async (css) => (await axe.run(css)).violations
    .map((rule) => [rule.id, rule.nodes.map((node) => node.target)]), root), []);
  await check('#page-schedules');
  await screen.locator('[data-k=create]').click();
  await form.locator('.sf-preview:not(:empty)').waitFor();
  await check('.schedule-form');
  const radio = await form.locator('.sf-choice input').first().boundingBox();
  assert.ok(radio.width <= 20 && radio.height <= 20, 'the choice is the button, not a giant radio');
});
