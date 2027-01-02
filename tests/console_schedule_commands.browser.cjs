// The operator's private jobs on 🗓 Schedules (#2853): seen in groups, controlled by ID and never
// defined here, against a small stateful double of the relay. The jobs are made up.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { launchBrowser } = require('./console_browser.cjs');
const { routeConsole } = require('./console_static.cjs');

const API = '/console/api/schedules', RAN = '2031-05-04T09:00:00+09:00', LATER = '2031-05-05T09:00:00+09:00';
const RUNNING = { state: 'running', host: 'console', since: RAN, last_seen_at: RAN, reason: null, problems: [] };
const ran = (id, name, status, more = {}) => ({ ref: '7', schedule: `command:${id}`, source: 'command', name, status, trigger: 'schedule', started_at: RAN,
  finished_at: RAN, duration_seconds: 4, item_id: null, error: null, summary: null, attempt: 1, exit_code: 0, has_log: true, ...more });
const job = (id, name, group, more = {}) => ({ key: `command:${id}`, source: 'command', id, name, group, file: 'example.toml', once: false, rule: { type: 'daily', time: '09:00' },
  schedules: ['09:00'], state: 'active', running: false, waiting: false, next_run_at: LATER, last_run: null, last_run_at: null, timeout_seconds: 3600, retries: 0, attention: false, ...more });
const failedJob = (id, name, group, more = {}) => job(id, name, group, { attention: true, last_run: ran(id, name, 'failed', { ref: '9', exit_code: 3, error: 'Exit code 3.' }), ...more });

async function open(t, { lang = 'en', width = 1280, schedules = [], engine = RUNNING, problems = [], logs = {}, refuse = null, answer = 'accept', height = 844 } = {}) {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({ viewport: { width, height }, isMobile: width < 900, hasTouch: width < 900, timezoneId: 'Asia/Tokyo' });
  page.setDefaultTimeout(5000);
  const errors = [], writes = [], asked = [], dialogs = [], db = { schedules, logs };
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('dialog', (dialog) => { dialogs.push(dialog.message()); return dialog[answer](); });
  t.after(() => assert.deepEqual(errors, []));
  const change = (id, more) => { db.schedules = db.schedules.map((row) => row.id === id ? { ...row, ...more(row) } : row); };
  await routeConsole(page, async (route, { request, url, pathname }) => {
    const reply = (json, status = 200) => route.fulfill({ json, status });
    if (pathname.startsWith(API)) {
      const method = request.method(), rest = pathname.slice(API.length);
      const attention = db.schedules.filter((row) => row.attention).length;
      const log = rest.match(/^\/commands\/runs\/(\d+)\/log$/), at = rest.match(/^\/commands\/([a-z][\w-]*)(?:\/(run|stop))?$/);
      if (log) { asked.push(log[1]); const text = db.logs[log[1]]; return text === undefined ? reply({ error: 'The log of this run is gone.' }, 404) : reply({ text, truncated: text.startsWith('cut') }); }
      if (method !== 'GET') {
        assert.equal(request.headers()['x-console-request'], '1');
        writes.push([method, rest, request.postDataJSON()]);
        if (refuse) return reply({ error: refuse[1] }, refuse[0]);
      }
      if (at?.[2] === 'run') { change(at[1], (row) => ({ running: true, last_run: ran(row.id, row.name, 'running', { ref: '8', trigger: 'manual', has_log: false }) })); return reply({ ok: true }, 202); }
      if (at?.[2] === 'stop') { change(at[1], (row) => ({ running: false, last_run: { ...row.last_run, status: 'cancelled' } })); return reply({ ok: true }, 202); }
      if (at) { const { enabled } = request.postDataJSON(); change(at[1], () => ({ state: enabled ? 'active' : 'paused', next_run_at: enabled ? LATER : null })); return reply({ ok: true }); }
      if (rest === '/ack') { const { schedule } = request.postDataJSON(); change(schedule.slice(8), () => ({ attention: false })); return reply({ ok: true }); }
      if (rest === '/summary') return reply({ attention });
      if (rest === '/runs') {
        const only = url.searchParams.get('schedule'), source = url.searchParams.get('source');
        return reply({ runs: db.schedules.map((row) => row.last_run).filter((run) => run && (!only || run.schedule === only) && (!source || run.source === source)).slice(0, 20), next: null });
      }
      return reply({ available: true, schedules: db.schedules, attention, problems, command_engine: engine, finished_total: 0, zone: { name: 'JST', offset_minutes: 540 }, now: RAN, backends: ['claude'], can_anonymize: false });
    }
    if (pathname.endsWith('/board')) return reply({ items: [], slots: {}, places: [] });
    if (pathname.endsWith('/usage')) return reply({ now: 1, backends: [] });
    return reply({});
  });
  await page.goto(`http://console.test/?lang=${lang}#schedules`);
  const screen = page.locator('#page-schedules');
  await screen.locator('.sch-filter').waitFor();
  return { page, screen, writes, asked, dialogs, db, log: page.locator('.sch-log-dialog') };
}
const noSideScroll = (page) => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
  [...document.querySelectorAll('#page-schedules, .sch-log-dialog')].every((el) => el.scrollWidth <= el.clientWidth));
const fold = (screen, name) => screen.locator('.sch-commands details', { has: screen.page().getByRole('heading', { name, level: 4 }) });

for (const [lang, width, w] of [
  ['en', 1280, { run: 'Run once now', stop: 'Stop this run', pause: 'Pause', resume: 'Resume', log: 'Show log', sure: /^Stop “Example export”\?/, by: /Only when you run it/ }],
  ['ja', 390, { run: '今すぐ1回', stop: '実行を止める', pause: '一時停止', resume: '再開', log: 'ログを見る', sure: /^「Example export」の実行を止めますか？/, by: /手で動かすときだけ/ }],
]) test(`a job is run, followed, stopped, paused and resumed with the keyboard (${lang} ${width})`, async (t) => {
  const { page, screen, writes, dialogs, db, log } = await open(t, { lang, width, logs: { 8: 'begun\n' }, schedules: [job('export', 'Example export', 'Exports', { schedules: [], rule: { type: 'external', text: [] }, next_run_at: null })] });
  const row = screen.locator('.sch-commands .sch-row'), press = (text) => row.getByRole('button', { name: `${text}: Example export` }).press('Enter');
  assert.match(await row.textContent(), w.by);
  await press(w.run);
  await press(w.log);
  await log.locator('.sch-log', { hasText: 'begun' }).waitFor();
  assert.ok(await log.locator('.sch-log').evaluate((el) => el === document.activeElement));
  db.logs[8] = 'begun\nhalfway\n';
  await log.locator('.sch-log', { hasText: 'halfway' }).waitFor({ timeout: 8000 }); // it follows a run by itself
  assert.ok(await noSideScroll(page));
  await page.keyboard.press('Escape');
  await log.waitFor({ state: 'detached' });
  assert.equal(await page.evaluate(() => document.activeElement.dataset.k), 'log-command:export');
  await press(w.stop);
  await row.getByRole('button', { name: `${w.run}: Example export` }).waitFor();
  assert.match(dialogs[0], w.sure);
  await press(w.pause);
  await press(w.resume);
  await row.getByRole('button', { name: `${w.pause}: Example export` }).waitFor();
  // By ID, and nothing else: no command, path or time ever leaves the screen.
  assert.deepEqual(writes, [['POST', '/commands/export/run', {}], ['POST', '/commands/export/stop', {}],
    ['PATCH', '/commands/export', { enabled: false }], ['PATCH', '/commands/export', { enabled: true }]]);
});

test('a run is not stopped when the question is declined', async (t) => {
  const { screen, writes, dialogs } = await open(t, { answer: 'dismiss', schedules: [job('export', 'Example export', null, { running: true, last_run: ran('export', 'Example export', 'running') })] });
  await screen.getByRole('button', { name: 'Stop this run: Example export' }).click();
  assert.equal(dialogs.length, 1);
  assert.deepEqual(writes, []);
});

for (const [lang, width] of [['en', 1280], ['ja', 390]]) test(`a hundred and fifty jobs stay in groups and a failure stands out (${lang} ${width})`, async (t) => {
  const many = Array.from({ length: 150 }, (_, n) => job(`job-${n}`, `Example ${n}`, n < 6 ? null : `Group ${n % 6}`));
  many[140] = failedJob('job-140', 'Example 140', 'Group 2');
  many[20] = { ...many[20], running: true, last_run: ran('job-20', 'Example 20', 'running') };
  many[26] = { ...many[26], state: 'paused' };
  const { page, screen } = await open(t, { lang, width, schedules: many });
  const ja = lang === 'ja', headings = await screen.locator('.sch-commands h4').allTextContents();
  assert.deepEqual(headings.map((text) => text.replace(/ \(\d+\)$/, '')), ['Group 0', 'Group 1', 'Group 2', 'Group 3', 'Group 4', 'Group 5', ja ? 'グループなし' : 'No group']);
  assert.equal(await screen.locator('.sch-commands details[open]').count(), 0);
  const group = fold(screen, 'Group 2');
  assert.match(await group.locator('summary').textContent(), ja ? /前回失敗 1.*実行中 1.*一時停止 1/ : /1 failed last time.*1 running.*1 paused/);
  await group.locator('summary').press('Enter');
  assert.match(await group.locator('.sch-row').first().textContent(), /Example 140/);
  assert.match(await group.locator('.sch-row').nth(1).textContent(), /Example 8/); // 8 before 14, 20 …
  assert.match(await screen.locator('.sch-attention').textContent(), ja ? /終了コード 3/ : /Exit code 3/);
  await screen.locator('.sch-attention button').last().click();
  await screen.locator('.sch-attention').waitFor({ state: 'detached' });
  assert.ok(await group.evaluate((el) => el.open)); // a refresh leaves it as it was
  assert.ok(await noSideScroll(page));
});

test('many failures at once leave the rest of the screen in reach', async (t) => {
  const { screen } = await open(t, { schedules: Array.from({ length: 30 }, (_, n) => failedJob(`job-${n}`, `Example ${n}`, 'Group')) });
  assert.match(await screen.locator('.sch-attention h2').textContent(), /30 failures to check/);
  assert.equal(await screen.locator('.sch-attention .sch-row').count(), 5);
  await screen.getByRole('button', { name: 'Show 25 more' }).click();
  assert.equal(await screen.locator('.sch-attention .sch-row').count(), 30);
});

const REASON = 'ccdb jobs serve is not running, so no private job starts. Start it again, or set CCDB_JOBS_HOST=console and restart the Console.';
for (const [lang, width, w] of [
  ['en', 1280, { stopped: /not running at the moment.*Start it again/, pause: 'Pause', own: /A process of its own/ }],
  ['ja', 390, { stopped: /いま動いていません.*もう一度起動するか/, pause: '一時停止', own: /別のプロセス（ccdb jobs serve）/ }],
]) test(`a stopped engine and one in its own process are explained (${lang} ${width})`, async (t) => {
  const row = job('export', 'Example export', null), stopped = { ...RUNNING, host: 'process', state: 'stopped', since: null, reason: REASON };
  const { screen, page } = await open(t, { lang, width, schedules: [row], engine: stopped, problems: [REASON] });
  assert.equal(await screen.locator('.sch-problem').count(), 1); // told once, not twice
  assert.match(await screen.locator('.sch-problem').textContent(), w.stopped);
  // Nothing could start, so there is nothing to press; pausing works without an engine.
  assert.deepEqual(await screen.locator('.sch-commands .sch-actions button').allTextContents(), [w.pause]);
  assert.ok(await noSideScroll(page));
  const other = await open(t, { lang, width, schedules: [row], engine: { ...RUNNING, host: 'process' } });
  assert.match(await other.screen.locator('.sch-commands').textContent(), w.own);
  assert.equal(await other.screen.locator('.sch-problem').count(), 0);
});

test('a skipped time is shown beside the last real run, and an engine about to end starts nothing', async (t) => {
  const row = job('a', 'Example', null, { last_run: ran('a', 'Example', 'success'), last_run_at: RAN, skipped_at: '2031-05-04T10:00:00+09:00' });
  const { screen } = await open(t, { schedules: [row, { ...row, id: 'b', key: 'command:b', name: 'Older', skipped_at: '2031-05-04T08:00:00+09:00' }], engine: { ...RUNNING, stopping: true } });
  const rows = screen.locator('.sch-commands .sch-row');
  assert.match(await rows.first().textContent(), /Finished.*Skipped/);
  assert.doesNotMatch(await rows.nth(1).textContent(), /Skipped/); // it has run since
  assert.match(await screen.locator('.sch-commands .sch-problem').textContent(), /about to end/);
  assert.equal(await screen.getByRole('button', { name: /^Run once now/ }).count(), 0);
});

test('a broken file is named with its mistake, beside other news', async (t) => {
  const problems = [{ file: 'a.toml', message: 'job a: unknown setting colour', kept: true }, { file: 'b.toml', message: 'not UTF-8 text', kept: false }];
  const { screen } = await open(t, { schedules: [job('a', 'Example', null)], engine: { ...RUNNING, problems },
    problems: ['a.toml: job a: unknown setting colour (The last valid version stays in force.)', 'b.toml: not UTF-8 text', 'Something else.'] });
  const boxes = await screen.locator('.sch-problem').allTextContents();
  assert.equal(boxes.length, 2);
  assert.match(boxes[0], /2 files.*a\.toml job a: unknown setting colour.*last valid version stays.*b\.toml not UTF-8 text.*do not run/);
  assert.equal(boxes[1], 'Something else.');
});

test('a log is text, whatever the command printed', async (t) => {
  const nasty = 'cut\n\u001b[31mred\u001b[0m <img src=x onerror="document.title=\'owned\'"><script>document.title="owned"</script>';
  const { page, screen, log } = await open(t, { logs: { 9: nasty }, schedules: [failedJob('a', 'Example', null)] });
  await screen.locator('.sch-attention').getByRole('button', { name: 'Show log: Example' }).click();
  await log.locator('.sch-log', { hasText: 'red <img' }).waitFor();
  assert.equal(await log.locator('.sch-log *').count(), 0);
  assert.notEqual(await page.title(), 'owned');
  assert.match(await log.textContent(), /only the end is shown/);
});

test('a log that is gone and a refused request are told in the screen language', async (t) => {
  const { page, screen, log } = await open(t, { lang: 'ja', refuse: [409, 'It is already running or waiting to run.'], schedules: [failedJob('a', 'Example', null)] });
  await screen.locator('.sch-commands').getByRole('button', { name: 'ログを見る: Example' }).click();
  await log.locator('.sch-log', { hasText: 'もう残っていません' }).waitFor();
  await log.getByRole('button', { name: '閉じる' }).click();
  await screen.locator('.sch-commands').getByRole('button', { name: '今すぐ1回: Example' }).click();
  await page.getByText('すでに実行中か、順番待ちです。').waitFor();
});

test('every form of a schedule reads in Japanese', async (t) => {
  const { page } = await open(t, { lang: 'ja' });
  const say = (...schedules) => page.evaluate((all) => window.ConsoleScheduleCommands.timing({ schedules: all, rule: { type: 'external' } }), schedules);
  assert.equal(await say('21:30 on mon, 1st, last day, at least 3 days after a success, from 2031-01-31, until 2031-02-28, up to 10 min later, skipped when more than 60 min late, and when the engine starts'),
    '月曜・1日・月末 21:30（成功から3日以上あける、2031-01-31から、2031-02-28まで、最大10分遅らせる、60分を超えて遅れたら見送る、起動時にも動かす）');
  assert.equal(await say('every 45 min on sat', 'when the engine starts'), '土曜の45分ごと / 動かす処理の起動時');
  assert.equal(await say('some later form'), 'some later form');
});

test('results can be narrowed to private jobs', async (t) => {
  const task = { ...job('1', 'Digest', null), key: 'task:1', source: 'task', last_run: { ...ran('1', 'Digest', 'success'), schedule: 'task:1', source: 'task', has_log: undefined } };
  const { page, screen } = await open(t, { schedules: [task, failedJob('a', 'Example', null)] });
  assert.equal(await screen.locator('.sch-results .sch-row').count(), 2);
  await screen.locator('.sch-filter').getByRole('button', { name: 'Private jobs' }).click();
  await page.waitForFunction(() => document.querySelectorAll('.sch-results .sch-row').length === 1);
  assert.ok(await screen.locator('.sch-results').getByRole('button', { name: 'Show log: Example' }).isVisible());
});

test('without private jobs nothing about them is on the screen', async (t) => {
  const unused = { state: 'unused', host: null, since: null, last_seen_at: null, reason: null, problems: [] };
  const { screen } = await open(t, { engine: unused });
  assert.equal(await screen.locator('.sch-commands, .sch-problem').count(), 0);
  assert.doesNotMatch(await screen.textContent(), /[Pp]rivate job|ccdb jobs/);
});

for (const [lang, width] of [['en', 1280], ['ja', 390]]) test(`axe finds nothing on the list, the news and the log (${lang} ${width})`, async (t) => {
  const { page, screen, log } = await open(t, { lang, width, logs: { 9: 'made up output\n'.repeat(200) }, engine: { ...RUNNING, problems: Array.from({ length: 5 }, (_, n) => ({ file: `f${n}.toml`, message: 'not UTF-8 text', kept: n > 2 })) },
    schedules: [failedJob('a', 'Example A', 'Group'), job('b', 'Example B', 'Group', { running: true, last_run: ran('b', 'Example B', 'running') }), job('c', 'Example C', null, { waiting: true }), job('d', 'Example D', null, { state: 'paused' })] });
  await page.evaluate(fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8'));
  const check = async (where) => assert.deepEqual(await page.evaluate(async (css) => (await axe.run(css)).violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' ')}`), where), []);
  await screen.locator('.sch-engine summary').click();
  await check('#page-schedules');
  await screen.locator('.sch-attention').getByRole('button', { name: /Example A/ }).first().click();
  await log.locator('.sch-log', { hasText: 'made up' }).waitFor();
  await check('.sch-log-dialog');
  assert.ok(await noSideScroll(page));
});
