// The secretary: always in the menu (ADR-0036, no display-mode switch), the decision home,
// answering from a card, and the trial records.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_secretary.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const ago = (minutes) => new Date(Date.now() - minutes * 60000).toISOString().replace(/\.\d+Z$/, 'Z');
const row = (id, title, status, bucket, extra = {}) =>
  ({id, thread_id: id.slice(1), title, status, bucket, priority: 2, tags: [], last_activity_at: ago(30), ...extra});
const items = [
  row('t1', 'Release 5.3', 'waiting', 'me', {focus: 220}),
  row('t2', 'Customer form', 'action', 'me', {focus: 120}),
  row('t3', 'Docs sync', 'running', 'ai', {running: true}),
  row('t4', 'Weekly digest', 'candidate', 'candidate'),
  row('t5', 'Old thread', 'waiting', 'me', {focus: 90}),
];
const detail = {about: 'Release 5.3 of the relay.', now: 'CI is green and the notes are drafted.',
  ask: 'Merge PR 12 and publish?', choices: 'A merge now / B wait', recommendation: 'A: nothing is pending.',
  materials: '| check | result |\n|---|---|\n| CI | **green** |', deadline: 'Today; otherwise Monday.'};
const card = (requestId, id, kind, title, options, extra = {}) => ({request_id: requestId, id, thread_id: id.slice(1),
  item_title: items.find((i) => i.id === id).title, kind, origin: 'mark', reasons: [], since: ago(90), place: null,
  parent_id: null, detail, card: {title, context: 'The relay ships a release; it can be rolled back in a minute.',
    options, deadline: 'Today 18:00'}, ...extra});
const secretary = {
  decide: [
    card(11, 't1', 'waiting', 'Publish release 5.3 now?', [
      {label: 'A Merge', effect: 'Ships today; can be rolled back', recommended: true},
      {label: 'B Wait', effect: 'Ships Monday with the next batch', recommended: false}], {reasons: ['priority']}),
    card(12, 't2', 'action', 'Approve the customer form in the portal', [
      {label: 'Done', effect: 'The agent sends the form', recommended: false}],
      {reasons: ['auth', 'due', 'leverage', 'action'], rank: {due_at: '2026-12-10T09:00:00Z', ai_minutes: 120}}),
    card(13, 't1', 'waiting', 'Third question', [
      {label: 'Yes', effect: 'Go', recommended: true}, {label: 'No', effect: 'Stop', recommended: false}],
      {files: [{name: 'plan.md', url: '/console/files/plan.md'},
        {name: 'archive.zip', url: '/console/files/archive.zip'},
        {name: 'image.png', url: '/console/files/image.png'},
        {name: 'data.csv', url: '/console/files/data.csv'}]}),
    card(14, 't1', 'waiting', 'Fourth question', [
      {label: 'Yes', effect: 'Go', recommended: true}, {label: 'No', effect: 'Stop', recommended: false}]),
  ],
  decide_more: 0, review: [], review_more: 0,
  unexplained: [{id: 't5', title: 'Old thread', status: 'waiting', since: ago(600)}], unexplained_more: 0,
  working: [{id: 't3', title: 'Docs sync', since: ago(3)}], working_more: 0,
  done_today: [{id:'t6', title:'Closed report', candidate:false, since:ago(30)}, {id: 't4', title: 'Weekly digest', since: ago(60), candidate: true}], calm: false,
};

async function open(t, storage = {}, hash = '#secretary', home = secretary) {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport: {width: 1280, height: 900}, locale: 'ja-JP'});
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const posted = [];
  const fetched = [];
  await routeConsole(page, async (route, {request: req, pathname: p}) => {
    if (p.endsWith('.md')) { fetched.push(p); return route.fulfill({contentType: 'text/markdown', body: '# The plan\n\nLong draft.'}); }
    if (req.method() === 'POST') posted.push({path: p, body: req.postDataJSON()});
    let data = {};
    if (p.endsWith('/board')) data = {items, slots: {}, places: [], views: [], secretary: home};
    else if (p.endsWith('/messages')) data = {messages: []};
    else if (p.endsWith('/workspace/plan')) data = {available: false};
    else if (p.endsWith('/workspace')) data = {available: false, entries: []};
    else if (p.endsWith('/secretary/events')) return route.fulfill({status: 204, body: ''});
    else if (p.endsWith('/reply')) data = {status: 'delivered'};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.addInitScript((s) => { for (const [k, v] of Object.entries(s)) localStorage.setItem(k, v); }, storage);
  await page.goto(`http://console.test/${hash}`);
  await page.waitForFunction(() => state.items.length === 5);
  return {page, posted, errors, fetched};
}

test('one display mode: goals is the home, the secretary sits before Focus, no switch', {timeout: 30000}, async (t) => {
  const {page, errors} = await open(t, {}, '');
  assert.equal(await page.evaluate(() => state.view), 'goals');
  assert.equal(await page.locator('.mode-switch').count(), 0);
  const nav = await page.locator('#nav-views > button').allInnerTexts();
  assert.match(nav[0], /目標/);
  assert.match(nav[2], /今やること/);
  assert.match(nav[1], /🗂 秘書/);
  assert.deepEqual(errors, []);
});

test('a saved display mode (classic, secretary or the retired canvas) is forgotten', {timeout: 30000}, async (t) => {
  for (const mode of ['canvas', 'classic', 'secretary']) {
    const {page, errors} = await open(t, {consoleMode: mode}, '');
    assert.equal(await page.evaluate(() => localStorage.getItem('consoleMode')), null);
    assert.equal(await page.evaluate(() => state.view), 'goals');
    assert.equal(await page.locator('#canvas').count(), 0);
    assert.equal(await page.evaluate(() => typeof window.ConsoleCanvas), 'undefined');
    assert.deepEqual(errors, []);
  }
});

test('the secretary home answers from a card and records the trial', {timeout: 30000}, async (t) => {
  const {page, posted, errors} = await open(t, {}, '#focus');
  await page.locator('#nav-views > button', {hasText: '秘書'}).click();
  await page.waitForFunction(() => location.hash === '#secretary');
  assert.equal(await page.locator('#view-title').innerText(), '🗂 秘書');
  const cards = page.locator('.sec-decide .sec-card');
  assert.equal(await cards.count(), 3);  // the first three; the rest one click away
  const first = await cards.first().innerText();
  assert.match(first, /Publish release 5\.3 now\?/);
  assert.match(first, /何の話：The relay ships a release/);
  assert.match(first, /A Merge.*おすすめ/s);
  assert.match(first, /期限：Today 18:00/);
  // Why the card ranks here (ADR-0041): a sign-in wait, its due date, the agent time it unblocks.
  const second = await cards.nth(1).locator('.sec-meta').innerText();
  assert.match(second, /🔑 認証待ち/);
  assert.match(second, /期限 12\/10/);
  assert.match(second, /解除後 AI 約2時間/);
  assert.match(await page.locator('.sec-unexplained').innerText(), /Old thread/);
  assert.match(await page.locator('.sec-working').innerText(), /Docs sync/);
  assert.match(await page.locator('.sec-done').innerText(), /Weekly digest/);
  assert.match(await page.locator('.sec-done').innerText(), /Closed report/);
  await page.evaluate(() => setHideDone(true));
  assert.doesNotMatch(await page.locator('.sec-done').innerText(), /Closed report/);
  assert.match(await page.locator('.sec-done').innerText(), /Weekly digest/);
  await page.evaluate(() => setHideDone(false));
  assert.equal(await page.locator('#empty').isHidden(), true);
  await page.locator('.sec-decide').getByRole('button', {name: 'ほか 1 件を表示'}).click();
  assert.equal(await cards.count(), 4);

  // The folded detail renders the seven parts, Markdown included.
  await cards.first().locator('summary').click();
  assert.match(await cards.first().locator('.sec-detail').innerText(), /6\. 判断材料/);
  assert.equal(await cards.first().locator('.sec-detail table').count(), 1);

  // One click answers: the question restated, the choice, and the request it closes.
  await cards.first().getByRole('button', {name: 'A Merge'}).first().click();  // also repeated under the open detail
  await page.locator('.sec-card.sent').waitFor();
  const reply = posted.find((p) => p.path.endsWith('/items/t1/reply'));
  // The choice rides along (#1946): the relay writes the full answer from the stored card.
  assert.deepEqual(reply.body, {text: '「Publish release 5.3 now?」への回答: A Merge — Ships today; can be rolled back',
    request_id: 11, choice: {options: [0], value: '', comment: ''}});
  const answer = posted.find((p) => p.path.endsWith('/secretary/events') && p.body.kind === 'answer');
  assert.equal(answer.body.item_id, 't1');
  assert.equal(answer.body.mode, 'secretary');
  assert.ok(answer.body.waited_seconds >= 5300);

  // An answer of one's own goes the same way.
  await cards.nth(1).getByRole('button', {name: '✏️ 別の答え'}).click();
  await cards.nth(1).locator('textarea').fill('承認しました');
  await cards.nth(1).getByRole('button', {name: '送る'}).click();
  await page.waitForFunction(() => document.querySelectorAll('.sec-card.sent').length === 2);
  assert.deepEqual(posted.find((p) => p.path.endsWith('/items/t2/reply')).body,
    {text: '「Approve the customer form in the portal」への回答: 承認しました', request_id: 12});

  // The original thread is one click away, and opening it is recorded.
  await cards.nth(1).getByRole('button', {name: /Customer form/}).click();
  await page.waitForFunction(() => state.open === 't2');
  assert.ok(posted.some((p) => p.path.endsWith('/secretary/events') && p.body.kind === 'open' && p.body.item_id === 't2'));
  assert.deepEqual(errors, []);
});

test('a mobile preview decision needs no attachment or thread visit', async (t) => {
  const decision = card(41, 't1', 'waiting', '資料プレビューを本番に反映しますか？', [
    {label: 'マージして本番に反映', effect: '変更を反映します', recommended: true},
    {label: '保留', effect: '下書きにします'}], {material: 'none', detail: {}});
  const review = {...decision, kind: 'review', request_id: 42};
  const {page, posted, errors} = await open(t, {}, '#secretary', {...secretary, decide: [decision], review: [review]});
  await page.setViewportSize({width: 390, height: 844});
  await page.locator('.sec-decide .sec-card').waitFor();
  assert.equal(await page.locator('.sec-decide .no-material').count(), 0);
  assert.equal(await page.locator('.sec-review .no-material').count(), 1);
  await page.locator('.sec-decide').getByRole('button', {name: /マージして本番に反映/}).click();
  await page.locator('.sec-card.sent').waitFor();
  const replies = posted.filter(p => p.path.endsWith('/items/t1/reply'));
  assert.equal(replies.length, 1);
  assert.equal(replies[0].body.request_id, 41);
  assert.deepEqual(replies[0].body.choice.options, [0]);
  assert.equal(await page.evaluate(() => state.view), 'secretary');
  assert.deepEqual(errors, []);
});

test('preview a fourth attachment without leaving the secretary card', async (t) => {
  const {page, errors} = await open(t);
  await page.route('**/files/data.csv', route => route.fulfill({contentType: 'text/csv', body: 'a,b\n1,2'}));
  const files = page.locator('.sec-decide .sec-card').nth(2).locator('.sec-files');
  const preview = files.getByRole('button', {name: /プレビュー/});
  assert.equal(await preview.count(), 2);
  assert.equal(await files.getByRole('link', {name: 'archive.zip'}).count(), 1);
  await preview.last().click();
  await page.locator('.pv-table td', {hasText: '2'}).waitFor();
  await page.locator('.pv-panel [aria-label="close"]').click();
  await preview.first().click();
  await page.locator('.pv-doc h1', {hasText: 'The plan'}).waitFor();
  await page.keyboard.press('Escape');
  await files.waitFor();
  assert.deepEqual(errors, []);
});

test('a delivered file starts folded and stays as the person left it', {timeout: 30000}, async (t) => {
  const {page, errors, fetched} = await open(t, {});
  const file = page.locator('.sec-decide .sec-card').nth(2).locator('details.sec-file');
  assert.equal(await file.evaluate((el) => el.open), false);
  assert.deepEqual(fetched, [], 'a folded file is not read yet');
  await file.locator('summary').click();
  await file.locator('.md', {hasText: 'Long draft.'}).waitFor();
  // The preview arriving and a board refresh redraw the card: it stays unfolded.
  await page.evaluate(async () => { state.boardSig = ''; await refresh(); });
  assert.equal(await file.evaluate((el) => el.open), true);
  await file.locator('summary').click();
  await page.evaluate(async () => { state.boardSig = ''; await refresh(); });
  assert.equal(await file.evaluate((el) => el.open), false);
  assert.deepEqual(errors, []);
});

test('answering a card far down the list goes back to the top', {timeout: 30000}, async (t) => {
  const {page, errors} = await open(t, {});
  await page.setViewportSize({width: 1280, height: 420});
  const cards = page.locator('.sec-decide .sec-card');
  await cards.nth(2).locator('.sec-detail summary').click();  // a long card: its detail unfolded
  const list = page.locator('#list');
  await cards.nth(2).getByRole('button', {name: 'Yes'}).first().scrollIntoViewIfNeeded();
  assert.ok(await list.evaluate((el) => el.scrollTop) > 100, 'the list must be scrolled down first');
  await cards.nth(2).getByRole('button', {name: 'Yes'}).first().click();
  await page.locator('.sec-card.sent').waitFor();
  assert.equal(await list.evaluate((el) => el.scrollTop), 0);
  // The board refresh after the answer does not put the old position back.
  await page.waitForTimeout(300);
  assert.equal(await list.evaluate((el) => el.scrollTop), 0);
  assert.deepEqual(errors, []);
});

test('an answer of one\'s own carries a pasted image', {timeout: 30000}, async (t) => {
  const {page, posted, errors} = await open(t, {});
  const uploads = [];
  await page.route('http://console.test/console/api/uploads', (route) => {
    uploads.push(route.request().headers()['content-type']);
    return route.fulfill({contentType: 'application/json', body: JSON.stringify({url: '/console/files/shot.png'})});
  });
  const card = page.locator('.sec-decide .sec-card').nth(1);
  await card.getByRole('button', {name: '✏️ 別の答え'}).click();
  const box = card.locator('textarea');
  await box.fill('この画面です');
  // A screenshot pasted from the clipboard, as Ctrl+V delivers it.
  await box.evaluate((el) => {
    const png = Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='), (c) => c.charCodeAt(0));
    const data = new DataTransfer();
    data.items.add(new File([png], 'image.png', {type: 'image/png'}));
    el.dispatchEvent(new ClipboardEvent('paste', {clipboardData: data, bubbles: true, cancelable: true}));
  });
  await card.locator('.paste-tray img').waitFor();
  await page.waitForFunction(() => !document.querySelector('.sec-card .paste-item.busy'));
  assert.deepEqual(uploads, ['image/png']);
  assert.equal(await box.inputValue(), 'この画面です');  // the text stays; the image waits above it
  assert.equal(await card.getByRole('button', {name: 'ファイルを添付'}).count(), 1);
  await card.getByRole('button', {name: '送る'}).click();
  await page.waitForFunction(() => document.querySelectorAll('.sec-card.sent').length === 1);
  assert.deepEqual(posted.find((p) => p.path.endsWith('/items/t2/reply')).body,
    {text: '「Approve the customer form in the portal」への回答: この画面です', request_id: 12,
      files: ['/console/files/shot.png']});
  assert.deepEqual(errors, []);
});

test('an image alone is an answer too', {timeout: 30000}, async (t) => {
  const {page, posted, errors} = await open(t, {});
  await page.route('http://console.test/console/api/uploads', (route) =>
    route.fulfill({contentType: 'application/json', body: JSON.stringify({url: '/console/files/a.png'})}));
  const card = page.locator('.sec-decide .sec-card').nth(1);
  await card.getByRole('button', {name: '✏️ 別の答え'}).click();
  await card.locator('input[type=file]').setInputFiles({name: 'a.png', mimeType: 'image/png',
    buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', 'base64')});
  await page.waitForFunction(() => document.querySelector('.sec-card .paste-item:not(.busy)'));
  await card.getByRole('button', {name: '送る'}).click();
  await page.waitForFunction(() => document.querySelectorAll('.sec-card.sent').length === 1);
  assert.deepEqual(posted.find((p) => p.path.endsWith('/items/t2/reply')).body,
    {text: '「Approve the customer form in the portal」への回答: （添付ファイル 1 件）', request_id: 12,
      files: ['/console/files/a.png']});
  assert.deepEqual(errors, []);
});

test('a link to the secretary opens it, and Focus is one tap away', {timeout: 30000}, async (t) => {
  const {page} = await open(t, {view: 'me'});
  assert.equal(await page.evaluate(() => state.view), 'secretary');
  await page.locator('#nav-views > button', {hasText: '今やること'}).click();
  await page.waitForFunction(() => state.view === 'focus');
  assert.equal(await page.locator('.sec-block').count(), 0);
});

for (const width of [1440, 390]) test(`dismiss removes just one card without replying (${width}px)`, {timeout:30000}, async t => {
  const {page, posted} = await open(t, {});
  await page.setViewportSize({width,height:900});
  await page.locator('.sec-card').first().waitFor();
  let removed = false;
  await page.route('**/items/t1/decisions/11', route => {
    assert.equal(route.request().method(), 'DELETE'); removed = true;
    return route.fulfill({contentType:'application/json',body:'{"closed":1}'});
  });
  await page.route(url => url.pathname === '/console/api/board', route => route.fulfill({contentType:'application/json',body:JSON.stringify({items,slots:{},places:[],views:[],
    secretary:{...secretary,decide:secretary.decide.filter(c => !removed || c.request_id !== 11)}})}));
  await page.locator('.sec-card').filter({hasText:'Publish release 5.3 now?'}).getByRole('button',{name:'消す',exact:true}).click();
  await page.waitForFunction(() => !document.querySelector('.sec-title')?.textContent.includes('Publish release'));
  assert.equal(await page.locator('.sec-card').filter({hasText:'Third question'}).count(), 1);
  assert.equal(posted.filter(p => p.path.endsWith('/reply')).length, 0);
  // The same card renderer supplies a thread's situation panel.
  await page.reload();
  await page.evaluate(() => openItem('t1'));
  if (width <= 900) await page.locator('#d-tabs .sit-tab').last().click();
  await page.locator('#d-side .sec-card').first().waitFor();
  assert.ok(await page.locator('#d-side .sec-card').getByRole('button',{name:'消す',exact:true}).count() > 0);
});

for (const width of [1440,390]) test(`hold and restore one unanswered card (${width}px)`,{timeout:30000},async t=>{
  const {page,posted}=await open(t,{});
  await page.setViewportSize({width,height:900});
  await page.locator('.sec-card').first().waitFor();
  let deferred=false;
  await page.route('**/items/t1/decisions/11/defer',route=>{
    assert.equal(route.request().method(),'POST');
    deferred=route.request().postDataJSON().deferred;
    return route.fulfill({contentType:'application/json',body:'{"changed":1}'});
  });
  await page.route(url => url.pathname === '/console/api/board',route=>route.fulfill({contentType:'application/json',body:JSON.stringify({items,slots:{},places:[],views:[],
    secretary:{...secretary,decide:secretary.decide.filter(c=>!deferred||c.request_id!==11),
      deferred:deferred?[{...secretary.decide[0],deferred_at:ago(0)}]:[]}})}));
  await page.locator('.sec-decide .sec-card').filter({hasText:'Publish release 5.3 now?'}).getByRole('button',{name:'保留',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('.sec-later'));
  assert.equal(await page.locator('.sec-decide .sec-card').filter({hasText:'Publish release 5.3 now?'}).count(),0);
  assert.equal(await page.locator('.sec-decide .sec-card').filter({hasText:'Third question'}).count(),1);
  await page.reload();
  // Open by default and the last block of the home: put off, not hidden.
  assert.equal(await page.locator('.sec-later > details').evaluate((d)=>d.open),true);
  assert.equal(await page.locator('#list > li').last().evaluate((li)=>li.classList.contains('sec-later')),true);
  const later=page.locator('.sec-later .sec-card');
  await later.waitFor();
  assert.match(await page.locator('.sec-later summary').first().innerText(),/保留 · 1/);
  assert.equal(await later.getByRole('button',{name:'後回し',exact:true}).count(),0);
  assert.match(await later.innerText(),/Publish release 5.3 now/);
  assert.equal(await later.getByRole('button',{name:'A Merge',exact:true}).count(),0);
  assert.equal(await page.evaluate(()=>ConsoleSecretary.cardsFor(new Set(['1'])).some(c=>c.request_id===11)),false);
  await later.getByRole('button',{name:'戻す',exact:true}).click();
  await page.waitForFunction(()=>!document.querySelector('.sec-later'));
  assert.equal(await page.locator('.sec-decide .sec-card').filter({hasText:'Publish release 5.3 now?'}).count(),1);
  assert.equal(posted.filter(p=>p.path.endsWith('/reply')).length,0);
});

for (const width of [1440,390]) test(`Later only moves a card to the end of its list (${width}px)`,{timeout:30000},async t=>{
  const {page,posted}=await open(t,{});
  await page.setViewportSize({width,height:900});
  await page.locator('.sec-decide .sec-card').first().waitFor();
  const ids=()=>page.locator('.sec-decide .sec-card').evaluateAll(els=>els.map(e=>e.dataset.requestId));
  const before=await ids();
  let moved=false;
  await page.route('**/items/t1/decisions/11/later',route=>{
    assert.equal(route.request().method(),'POST'); moved=true;
    return route.fulfill({contentType:'application/json',body:'{"changed":1}'});
  });
  await page.route(url=>url.pathname==='/console/api/board',route=>{
    const rest=secretary.decide.filter(c=>c.request_id!==11), own=secretary.decide.filter(c=>c.request_id===11);
    return route.fulfill({contentType:'application/json',body:JSON.stringify({items,slots:{},places:[],views:[],
      secretary:{...secretary,decide:moved?[...rest,...own]:secretary.decide}})});
  });
  assert.equal(before[0],'11');
  await page.locator('.sec-card[data-request-id="11"]').getByRole('button',{name:'後回し',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('.sec-decide .sec-card')?.dataset.requestId!=='11');
  const more=page.locator('.sec-decide > .guide-link');
  if (await more.count()) await more.click();
  assert.equal((await ids()).at(-1),'11');
  assert.equal(await page.locator('.sec-later').count(),0);
  assert.ok(await page.getByText('一覧の最後に回しました').count()>0);
  assert.equal(posted.filter(p=>p.path.endsWith('/reply')).length,0);
});

// -- the card's own controls (#1946) ---------------------------------------------------
async function openWith(t, cards) {
  const saved = secretary.decide;
  secretary.decide = cards;
  t.after(() => { secretary.decide = saved; });
  const opened = await open(t);
  await opened.page.locator('.sec-decide .sec-card').first().waitFor();
  return opened;
}
const replyOf = (posted) => posted.find((p) => p.path.endsWith('/reply'));

test('a note typed beside the buttons goes with the tap', {timeout: 30000}, async (t) => {
  const {page, posted, errors} = await openWith(t, [card(21, 't1', 'waiting', 'Publish release 5.3 now?', [
    {label: 'A Merge', effect: 'Ships today', recommended: true}, {label: 'B Wait', effect: 'Monday'}])]);
  const c = page.locator('.sec-card').first();
  await c.locator('.sec-comment').fill('but tag it 5.3.1');
  await c.getByRole('button', {name: 'A Merge'}).click();
  await page.locator('.sec-card.sent').waitFor();
  assert.deepEqual(replyOf(posted).body.choice, {options: [0], value: '', comment: 'but tag it 5.3.1'});
  assert.match(replyOf(posted).body.text, /ひとこと: but tag it 5\.3\.1/);
  assert.deepEqual(errors, []);
});

test('a choice that asks for a value opens a field instead of sending', {timeout: 30000}, async (t) => {
  const {page, posted, errors} = await openWith(t, [card(22, 't1', 'waiting', 'Which day for the visit?', [
    {label: 'Mon 1/4', effect: 'Reply with Monday', recommended: true},
    {label: 'Another day', effect: 'Reply with the day you enter', input: 'date'}])]);
  const c = page.locator('.sec-card').first();
  await c.getByRole('button', {name: /Another day/}).click();
  assert.equal(replyOf(posted), undefined, 'nothing is sent before the value');
  const field = c.locator('.sec-value');
  assert.equal(await field.getAttribute('type'), 'date');
  await c.locator('.sec-value-row').getByRole('button', {name: '送る'}).click();
  assert.equal(replyOf(posted), undefined, 'an empty value is not sent');
  await field.fill('2027-01-06');
  await c.locator('.sec-value-row').getByRole('button', {name: '送る'}).click();
  await page.locator('.sec-card.sent').waitFor();
  assert.deepEqual(replyOf(posted).body.choice, {options: [1], value: '2027-01-06', comment: ''});
  assert.deepEqual(errors, []);
});

// #1963: type=number reported "" for 5,000円 or full-width digits, so Send never sent, and the
// option's effect as placeholder looked like a prefilled answer.
test('a choice that asks for a number takes the amount as typed', {timeout: 30000}, async (t) => {
  const {page, posted, errors} = await openWith(t, [card(25, 't1', 'waiting', 'Add a minimum price?', [
    {label: 'Same as 03', effect: 'Rewrite article 9 with the minimum price you enter', recommended: true,
      input: 'number'},
    {label: 'Keep as is', effect: 'Leave article 9'}])]);
  const c = page.locator('.sec-card').first();
  await c.getByRole('button', {name: /Same as 03/}).click();
  const field = c.locator('.sec-value');
  assert.equal(await field.getAttribute('type'), 'text');
  assert.equal(await field.getAttribute('inputmode'), 'decimal');
  assert.doesNotMatch(await field.getAttribute('placeholder'), /article 9/, 'the effect is not the placeholder');
  await field.fill('5,000円');
  await c.locator('.sec-value-row').getByRole('button', {name: '送る'}).click();
  await page.locator('.sec-card.sent').waitFor();
  assert.deepEqual(replyOf(posted).body.choice, {options: [0], value: '5,000円', comment: ''});
  assert.deepEqual(errors, []);
});

// A note already typed beside the buttons is the value a text or number choice asks for:
// one tap sends it, instead of opening a second field to type the same thing again.
test('a note typed first is the value a choice asks for', {timeout: 30000}, async (t) => {
  const {page, posted, errors} = await openWith(t, [card(26, 't1', 'waiting', 'Who reviews it?', [
    {label: 'Me', effect: 'I review it', recommended: true},
    {label: 'Someone else', effect: 'Ask the person you name', input: 'text'}])]);
  const c = page.locator('.sec-card').first();
  await c.locator('.sec-comment').fill('Sato in legal');
  await c.getByRole('button', {name: /Someone else/}).click();
  await page.locator('.sec-card.sent').waitFor();
  assert.deepEqual(replyOf(posted).body.choice, {options: [1], value: 'Sato in legal', comment: ''});
  assert.equal(await c.locator('.sec-value').count(), 0, 'no second field was opened');
  assert.deepEqual(errors, []);
});

test('a note that is not a number still opens the number field', {timeout: 30000}, async (t) => {
  const {page, posted, errors} = await openWith(t, [card(27, 't1', 'waiting', 'Add a minimum price?', [
    {label: 'Same as 03', effect: 'Rewrite article 9', recommended: true, input: 'number'},
    {label: 'Keep as is', effect: 'Leave article 9'}])]);
  const c = page.locator('.sec-card').first();
  await c.locator('.sec-comment').fill('ask finance first');
  await c.getByRole('button', {name: /Same as 03/}).click();
  assert.equal(replyOf(posted), undefined, 'nothing sent without an amount');
  await c.locator('.sec-value').fill('3,000');
  await c.locator('.sec-value-row').getByRole('button', {name: '送る'}).click();
  await page.locator('.sec-card.sent').waitFor();
  assert.deepEqual(replyOf(posted).body.choice, {options: [0], value: '3,000', comment: 'ask finance first'});
  assert.deepEqual(errors, []);
});

test('only a note that is a number is sent as the number', {timeout: 60000}, async (t) => {
  for (const [note, sent] of [['¥3,000', true], ['３０００円', true], ['3rd floor first', false], ['ask 3 people first', false]]) {
    const {page, posted, errors} = await openWith(t, [card(28, 't1', 'waiting', 'Add a minimum price?', [
      {label: 'Same as 03', effect: 'Rewrite article 9', recommended: true, input: 'number'}])]);
    const c = page.locator('.sec-card').first();
    await c.locator('.sec-comment').fill(note);
    await c.getByRole('button', {name: /Same as 03/}).click();
    if (sent) {
      await page.locator('.sec-card.sent').waitFor();
      assert.deepEqual(replyOf(posted).body.choice, {options: [0], value: note, comment: ''});
    } else {
      await c.locator('.sec-value').waitFor();
      assert.equal(replyOf(posted), undefined, `"${note}" is a note, not an amount`);
    }
    assert.deepEqual(errors, []);
  }
});

const MULTI = [{label: 'Draft A', effect: 'Publish A', recommended: true}, {label: 'Draft B', effect: 'Publish B'},
  {label: 'Draft C', effect: 'Publish C', recommended: true}, {label: 'Draft D', effect: 'Publish D'}];
test('a multi-select card sends the checked boxes', {timeout: 30000}, async (t) => {
  const {page, posted, errors} = await openWith(t, [card(23, 't1', 'waiting', 'Which drafts to publish?', MULTI,
    {card: {title: 'Which drafts to publish?', context: 'Four drafts are ready; each can be unpublished.',
      type: 'multi', deadline: 'Friday', options: MULTI}})]);
  const c = page.locator('.sec-card').first();
  assert.equal(await c.locator('.sec-checks input:checked').count(), 2, 'recommended boxes start checked');
  await c.locator('.sec-checks label', {hasText: 'Draft C'}).click();
  await c.locator('.sec-checks label', {hasText: 'Draft D'}).click();
  await c.getByRole('button', {name: 'チェックしたものを送る'}).click();
  await page.locator('.sec-card.sent').waitFor();
  assert.deepEqual(replyOf(posted).body.choice.options, [0, 3]);
  assert.deepEqual(errors, []);
});

test('an input card takes a value, with suggestions one tap away', {timeout: 30000}, async (t) => {
  const {page, posted, errors} = await openWith(t, [card(24, 't1', 'waiting', 'Which tax year to check?', [],
    {card: {title: 'Which tax year to check?', context: 'The agent reads the books for one year only.',
      type: 'input', input: {kind: 'number', suggestions: ['2025', '2026']}, deadline: 'This week', options: []}})]);
  const c = page.locator('.sec-card').first();
  assert.equal(await c.locator('.sec-options').count(), 0);
  await c.getByRole('button', {name: '2026'}).click();
  assert.equal(await c.locator('.sec-value').inputValue(), '2026');
  await c.locator('.sec-value').press('Enter');
  await page.locator('.sec-card.sent').waitFor();
  assert.deepEqual(replyOf(posted).body.choice, {options: [], value: '2026', comment: ''});
  assert.deepEqual(errors, []);
});

test('the controls repeat under the unfolded detail and share what was typed', {timeout: 30000}, async (t) => {
  const {page, posted, errors} = await openWith(t, [card(25, 't1', 'waiting', 'Publish release 5.3 now?', [
    {label: 'A Merge', effect: 'Ships today', recommended: true}, {label: 'B Wait', effect: 'Monday'}])]);
  const c = page.locator('.sec-card').first();
  assert.equal(await c.locator('.sec-controls-below').count(), 0, 'folded: drawn once');
  await c.locator('.sec-detail summary').click();
  const below = c.locator('.sec-controls-below');
  await below.waitFor();
  await below.locator('.sec-comment').fill('after reading: tag 5.3.1');
  assert.equal(await c.locator('.sec-comment').first().inputValue(), 'after reading: tag 5.3.1');
  await below.getByRole('button', {name: 'A Merge'}).click();
  await page.locator('.sec-card.sent').waitFor();
  assert.deepEqual(replyOf(posted).body.choice, {options: [0], value: '', comment: 'after reading: tag 5.3.1'});
  assert.deepEqual(errors, []);
});

test('an answer of one\'s own is written under the unfolded detail, where its button was tapped', {timeout: 30000}, async (t) => {
  const long = {...detail, materials: Array.from({length: 80}, (_, i) => `Paragraph ${i + 1} of the draft.`).join('\n\n')};
  const {page, posted, errors} = await openWith(t, [card(26, 't1', 'waiting', 'Publish release 5.3 now?', [
    {label: 'A Merge', effect: 'Ships today', recommended: true}, {label: 'B Wait', effect: 'Monday'}], {detail: long})]);
  await page.setViewportSize({width: 390, height: 800});
  const c = page.locator('.sec-card').first();
  const own = (root) => root.getByRole('button', {name: '✏️ 別の答え'});
  await c.locator('.sec-detail summary').click();
  const below = c.locator('.sec-controls-below');
  await own(below).click();
  const box = below.locator('.sec-reply');
  await box.waitFor();
  assert.equal(await c.locator('.sec-reply').count(), 1, 'one box, next to the tapped button');
  assert.ok(await box.evaluate((el) => {
    const r = el.getBoundingClientRect();
    return document.activeElement === el && r.top >= 0 && r.bottom <= innerHeight;
  }), 'ready to type in, without scrolling');
  assert.equal(await own(below).getAttribute('aria-expanded'), 'true');
  assert.equal(await own(c).first().getAttribute('aria-expanded'), 'false');

  // The draft follows the box: to the top when the detail is folded or the top button is tapped.
  await box.fill('split it in two');
  await c.locator('.sec-detail summary').click();
  await below.waitFor({state: 'detached'});
  assert.equal(await c.locator('.sec-reply').inputValue(), 'split it in two');
  await c.locator('.sec-detail summary').click();
  await own(c).first().click();
  assert.equal(await below.locator('.sec-reply').count(), 0);
  assert.equal(await c.locator('.sec-reply').inputValue(), 'split it in two');
  await own(below).click();
  assert.equal(await box.inputValue(), 'split it in two');

  await below.getByRole('button', {name: '送る', exact: true}).click();
  await page.locator('.sec-card.sent').waitFor();
  assert.deepEqual(replyOf(posted).body, {text: '「Publish release 5.3 now?」への回答: split it in two', request_id: 26});
  assert.deepEqual(errors, []);
});
