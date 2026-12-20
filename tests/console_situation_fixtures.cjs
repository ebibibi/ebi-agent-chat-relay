// Each scenario gets fresh data. The input test mutates cards during a board refresh.
const {staticAsset} = require('./console_static.cjs');

async function openDecisionPanel(browser) {
  const fixture = (id, title, parent_id, status) => ({id, title, parent_id, status, thread_id: id,
    bucket: 'me', running: false, priority: 2, focus: 100, last_activity_at: '2026-11-14T11:00:00Z'});
  const items = [fixture('p', 'サイト公開をまとめる', null, 'waiting'),
    fixture('c', 'データ移行', 'p', 'waiting'), fixture('w', '古い質問のスレッド', 'p', 'waiting')];
  const card = {request_id: 21, id: 'c', thread_id: 'c', item_title: 'データ移行', kind: 'waiting', origin: 'mark',
    reasons: [], since: '2026-11-14T10:00:00Z', place: null, parent_id: 'p',
    card: {title: '移行前に旧データを書き出すか', context: '旧環境を11/17に消す。消すとほぼ戻せない。',
      options: [{label: 'A 消す', effect: '追加作業なし', recommended: true},
        {label: 'B 書き出す', effect: '30分の作業', recommended: false}], deadline: '11/17の削除の前'},
    detail: {about: 'a', now: 'b', ask: 'c', choices: 'd', recommendation: 'e', materials: 'f', deadline: 'g'}};
  const secretary = {decide: [card], decide_more: 0, review: [], review_more: 0, unexplained: [], unexplained_more: 0,
    working: [], working_more: 0, done_today: [], calm: false};
  const page = await browser.newPage({viewport: {width: 1440, height: 900}, locale: 'ja-JP'});
  const errors = [], sent = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('http://console.test/**', async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    const asset = staticAsset(pathname, 'image/svg+xml');
    if (asset) return route.fulfill(asset);
    const id = decodeURIComponent((pathname.match(/\/items\/([^/]+)\//) || [])[1] || '');
    let data = {};
    if (pathname.endsWith('/reply')) { sent.push({id, body: route.request().postDataJSON()}); data = {delivery: 'queued'}; }
    else if (pathname.endsWith('/secretary/events')) return route.fulfill({status: 204, body: ''});
    else if (pathname.endsWith('/situation')) data = {situation: {asks: ['古い書き方の質問'], doing: [], decided: [],
      updated_at: '2026-11-14T11:00:00Z'}, waits: []};
    else if (pathname.endsWith('/board')) data = {items, slots: {}, places: [], secretary};
    else if (pathname.endsWith('/messages')) data = {messages: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.evaluate(() => { localStorage.setItem('lang', 'ja'); localStorage.removeItem('situationHidden'); });
  await page.reload();
  await page.waitForFunction(() => typeof state !== 'undefined' && state.items.length === 3);
  await page.evaluate(() => { setView('tree'); return openItem('p'); });

  const asks = page.locator('#d-side .sit-section.asks');
  await asks.locator('.sec-card').waitFor();
  return {page, asks, errors, sent, items, card, secretary};
}

async function openDeliverables(browser, width, height, {includeHtml = false} = {}) {
  const fixture = (id, title, status, parent_id = null) => ({id, title, parent_id, status, thread_id: id.slice(1),
    bucket: 'me', running: false, priority: 2, focus: 100, last_activity_at: '2026-11-23T09:00:00Z'});
  const items = [fixture('t10', 'ショート動画の企画（親）', 'idle'), fixture('t11', 'ショート動画の試作', 'idle', 't10'),
    fixture('t42', '単独の調査スレッド', 'idle')];
  const cdn = (name) => `https://cdn.discordapp.com/attachments/1/2/${name}?ex=1`;
  const family = {threads: ['10', '11'], unread: [], deliverables: [
    {source: 'declared', thread_id: '10', at: '2026-11-23T08:30:00Z', title: 'PR #77 試作の台本', url: 'https://github.com/o/r/pull/77', kind: 'pr'},
    {source: 'file', thread_id: '11', at: '2026-11-23T08:00:00Z', name: 'short_v2.mp4', url: cdn('short_v2.mp4'), content_type: 'video/mp4', size: 9, title: '試作 v2'},
    {source: 'file', thread_id: '11', at: '2026-11-23T07:00:00Z', name: 'report.md', url: cdn('report.md'), content_type: 'text/markdown', size: 20},
    ...(includeHtml ? [{source: 'file', thread_id: '11', at: '2026-11-23T06:30:00Z', name: 'summary.html', url: cdn('summary.html'), content_type: 'text/html', size: 50}] : []),
    {source: 'file', thread_id: '11', at: '2026-11-23T06:00:00Z', name: 'frame.png', url: cdn('frame.png'), content_type: 'image/png', size: 70},
    {source: 'file', thread_id: '11', at: '2026-11-22T06:00:00Z', name: 'short_v1.mp4', url: cdn('short_v1.mp4'), content_type: 'video/mp4', size: 9, title: '試作 v1', superseded: true},
    ...[1, 2, 3].map((n) => ({source: 'file', thread_id: '11', at: `2026-11-21T0${n}:00:00Z`, name: `shot${n}.png`, url: cdn(`shot${n}.png`), content_type: 'image/png', size: 70})),
    ...[1, 2, 3, 4, 5].map((n) => ({source: 'declared', thread_id: '10', at: `2026-11-23T09:0${n}:00Z`, title: `PR #10${n}`, url: `https://github.com/o/r/pull/10${n}`, kind: 'pr'})),
  ]};
  const single = {threads: ['42'], unread: [], deliverables: [
    {source: 'declared', thread_id: '42', at: '2026-11-23T08:00:00Z', title: '調査メモ', url: '/#note/02_Contexts/x/memo.md', kind: 'note'}]};
  const secretary = {decide: [], decide_more: 0, review: [], review_more: 0, unexplained: [], unexplained_more: 0,
    working: [], working_more: 0, done_today: [], calm: false};
  const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64');
  const page = await browser.newPage({viewport: {width, height}, locale: 'ja-JP'});
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('https://cdn.discordapp.com/**', (route) => {
    const name = new URL(route.request().url()).pathname.split('/').pop();
    const cors = {'Access-Control-Allow-Origin': '*'};
    if (name.endsWith('.png')) return route.fulfill({contentType: 'image/png', headers: cors, body: PNG});
    if (name.endsWith('.md')) return route.fulfill({contentType: 'text/markdown', headers: cors, body: '# 試作の報告\n\n3本作りました。'});
    return route.fulfill({contentType: 'video/mp4', headers: cors, body: Buffer.alloc(16)});
  });
  await page.route('http://console.test/**', async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    const asset = staticAsset(pathname, 'image/svg+xml');
    if (asset) return route.fulfill(asset);
    let data = {};
    if (pathname.endsWith('/secretary/events')) return route.fulfill({status: 204, body: ''});
    else if (pathname.endsWith('/t42/deliverables')) data = single;
    else if (pathname.endsWith('/deliverables')) data = family;
    else if (pathname.endsWith('/situation')) data = {situation: null, waits: []};
    else if (pathname.endsWith('/board')) data = {items, slots: {}, places: [], secretary};
    else if (pathname.endsWith('/messages')) data = {messages: [{id: 1, kind: 'agent', author: 'AI', content: '試作を作りました。', created_at: '2026-11-23T08:00:00Z'}]};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.evaluate(() => { localStorage.setItem('lang', 'ja'); localStorage.removeItem('situationHidden'); });
  await page.reload();
  await page.waitForFunction(() => typeof state !== 'undefined' && state.items.length === 3);
  return {page, errors};
}

module.exports = {openDecisionPanel, openDeliverables};
