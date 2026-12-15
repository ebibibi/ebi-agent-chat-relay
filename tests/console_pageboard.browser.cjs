// A board page (ADR-0048): data in, the Console's own parts out. Filters, folding, details and
// links to a node work on it, what the person did survives a new board, and nothing in the data
// becomes markup.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_pageboard.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');
const SHOTS = process.env.BOARD_SHOT_DIR;

const hostile = '<img src=x onerror="window.pwned=1">';
const project = (id, title, state, extra = {}) => ({id, title, facets: {state}, ...extra});
const sample = () => ({
  schema: 1, state: 'ready', count: 2,
  facets: [{id: 'state', label: '状態', default: ['active', 'waiting'], values: [
    {id: 'active', label: '進行中', icon: '🟢', tone: 'good'}, {id: 'waiting', label: '待ち', icon: '⏳', tone: 'pending'},
    {id: 'paused', label: '停止', icon: '💤', tone: 'dim'}]}],
  sections: [
    {id: 'numbers', widgets: [
      {type: 'stat', id: 'w0', label: '今月の公開数', value: '7', target: '10', tone: 'attention', bar: {done: 7, total: 10}},
      {type: 'stat', id: 'w1', label: '完了率', value: '62%', previous: '55%', change: '+7', tone: 'good'}]},
    {id: 'tree', title: '企画の進み具合', widgets: [{type: 'tree', id: 'plan', layout: 'cards', nodes: [
      {id: 'p:blog', title: 'ブログ', icon: '📝', tone: 'good', cells: [
        {type: 'bar', done: 2, total: 5, hint: 'マイルストーン'}, {type: 'tally', items: [{icon: '🟢', count: 2, label: '進行中'}]}],
       children: [
        project('f:blog/a', '新しい連載', 'active', {sub: '次: 3本目の下書き', cells: [
          {type: 'chip', text: '要確認 1', tone: 'attention', detail: 'why'}, {type: 'chip', text: 'ノート', url: '/#note/a/b.md'}],
         detail: [{id: 'about', title: '概要', widgets: [{type: 'text', id: 'w0', text: '**連載**の狙い'}]},
           {id: 'why', title: '確認してほしいこと', fold: true, widgets: [{type: 'text', id: 'w0', text: '題名を2案から選ぶ'}]}],
         children: [{id: 'f:blog/a/1', title: '1本目'}]}),
        project('f:blog/b', '過去記事の整理', 'paused'),
        project('f:blog/c', '古い企画', 'paused', {keep: true}),
        {id: 'f:blog/box', title: '保管', children: [project('f:blog/box/z', '終わった企画', 'paused')]}]},
      {id: 'p:video', title: '動画', icon: '🎬', children: [project('f:video/a', hostile, 'waiting')]}]}]},
    {id: 'more', title: '関連', fold: true, widgets: [
      {type: 'links', id: 'w0', items: [{label: '公開ページ', url: 'https://example.com/a'}, {label: 'だめなリンク', url: 'javascript:alert(1)'}]},
      {type: 'map', id: 'w1', unsupported: true}]},
  ],
});

async function open(browser, viewport, {hash = '', board = sample(), pages, start = 1} = {}) {
  const page = await browser.newPage({viewport, locale: 'ja-JP'});
  const server = {board, version: start, gets: [], fail: false, notes: 0,
    pages: pages || (() => [{slug: 'posts', title: '投稿待ち', open_count: 1, kind: 'list', board_version: ''},
      {slug: 'plan', title: '🗂 企画ボード', open_count: 2, kind: 'board', board_version: `v/${server.version}`}])};
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('http://console.test/**', async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    let data = {};
    if (p.endsWith('/pages/plan/board')) {
      server.gets.push(url.search);
      if (server.fail) return route.fulfill({status: 500, contentType: 'application/json', body: '{"error":"boom"}'});
      const sig = `s${server.version}`;
      data = url.searchParams.get('since') === sig ? {unchanged: true, sig}
        : {page: {slug: 'plan', title: '🗂 企画ボード'}, board: server.board, updated_at: new Date().toISOString(), sig};
    } else if (p.endsWith('/board')) data = {items: [], slots: {}, places: [], pages: server.pages()};
    else if (p.endsWith('/workspace')) data = {available: true, entries: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto(`http://console.test/${hash}`);
  return {page, server, errors};
}
const shot = async (page, name) => { if (SHOTS) await page.screenshot({path: path.join(SHOTS, name)}); };
const node = (page, id) => page.locator(`[data-node="${id}"]`);
async function withBrowser(t) {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  return browser;
}

test('A board opens from the menu and is drawn from data only', {timeout: 60000}, async (t) => {
  const browser = await withBrowser(t);
  const {page, server, errors} = await open(browser, {width: 1280, height: 900});
  const entry = page.locator('.nav-page', {hasText: '企画ボード'});
  await entry.click();
  await node(page, 'p:blog').waitFor();
  assert.equal(await page.evaluate(() => location.hash), '#page/plan');
  assert.equal(await page.locator('#view-title').textContent(), '🗂 企画ボード');
  assert.match(await entry.getAttribute('class'), /active/);
  assert.equal(await page.locator('#list').isVisible(), false);
  assert.equal(await page.locator('#goals-dash').isVisible(), false);

  assert.match(await page.locator('.pb-stat').first().innerText(), /今月の公開数\s+7\s+目標 10/);
  assert.equal(await node(page, 'f:video/a').locator('.pb-name').textContent(), hostile);
  assert.equal(await page.evaluate(() => window.pwned), undefined);
  assert.equal(await page.locator('#page-board img').count(), 0);
  // The first level of a card is in sight; deeper ones wait for a tap.
  assert.equal(await node(page, 'f:blog/a').count(), 1);
  assert.equal(await node(page, 'f:blog/a/1').count(), 0);
  await shot(page, 'board-desktop.png');

  // A folded section, an unsafe link and a part this Console does not know.
  await page.getByRole('button', {name: '関連'}).click();
  assert.equal(await page.locator('.pb-links a').count(), 1);
  assert.equal(await page.locator('.pb-links a').getAttribute('rel'), 'noopener noreferrer');
  assert.match(await page.locator('.pb-unsupported').textContent(), /map/);

  // The board is fetched once: the page list says whether it was written again.
  await page.evaluate(() => refresh());
  await page.evaluate(() => refresh());
  assert.equal(server.gets.length, 1);
  // Leaving brings the other views back as they were.
  await page.evaluate(() => setView('focus'));
  assert.equal(await page.locator('#page-board').isVisible(), false);
  assert.equal(await page.locator('#list').isVisible(), true);
  assert.equal(await page.locator('#capture').isVisible(), true);
  assert.deepEqual(errors, []);
});

test('Filters fold what they take away, and say so', {timeout: 60000}, async (t) => {
  const browser = await withBrowser(t);
  const {page, errors} = await open(browser, {width: 1280, height: 900}, {hash: '#page/plan'});
  await node(page, 'p:blog').waitFor();
  // Paused is off by default: one is folded, the kept one stays, and a folder of paused ones goes.
  assert.equal(await node(page, 'f:blog/b').count(), 0);
  assert.equal(await node(page, 'f:blog/c').count(), 1);
  assert.equal(await node(page, 'f:blog/box').count(), 0);
  assert.match(await page.locator('.pb-notice').innerText(), /絞り込みで 2 件を隠しています（💤 停止 2）/);
  assert.match(await page.locator('.pb-toggle', {hasText: '停止'}).innerText(), /停止\s*3/);

  await page.locator('.pb-more').click();
  assert.match(await node(page, 'f:blog/b').getAttribute('class'), /off/);
  assert.equal(await page.evaluate(() => document.activeElement.dataset.focus), 'more:p:blog');
  await page.locator('.pb-more').click();
  assert.equal(await node(page, 'f:blog/b').count(), 0);

  await page.locator('.pb-toggle', {hasText: '待ち'}).click();
  assert.equal(await node(page, 'f:video/a').count(), 0);
  assert.equal(await node(page, 'p:video').count(), 1, 'a card itself stays');
  await page.reload();
  await node(page, 'p:blog').waitFor();
  assert.equal(await node(page, 'f:video/a').count(), 0, 'the choice is remembered');
  await page.getByRole('button', {name: 'すべて表示'}).click();
  for (const id of ['f:video/a', 'f:blog/b', 'f:blog/box']) assert.equal(await node(page, id).count(), 1);
  assert.equal(await page.locator('.pb-notice').count(), 0);
  assert.deepEqual(errors, []);
});

test('A new board keeps what is open, the focus, the scroll and the parts that did not change', {timeout: 60000}, async (t) => {
  const browser = await withBrowser(t);
  const long = sample();
  long.sections[1].widgets[0].nodes[1].children = Array.from({length: 60}, (_, n) => project(`f:v${n}`, `動画 ${n}`, 'active'));
  const {page, server, errors} = await open(browser, {width: 1280, height: 700}, {hash: '#page/plan', board: long});
  const toggle = node(page, 'f:blog/a').locator('.pb-node');
  await toggle.click();
  await node(page, 'f:blog/a/1').waitFor();
  await page.evaluate(() => {
    const box = document.querySelector('#page-board');
    box.scrollTop = 180;
    document.querySelector('[data-node="f:v3"]').kept = true;
    document.querySelector('[data-node="f:blog/a"] .pb-node').focus({preventScroll: true});
  });
  server.board = structuredClone(long);
  server.board.sections[1].widgets[0].nodes[0].children[0].title = '新しい連載（改題）';
  server.board.sections[1].widgets[0].nodes[1].children.splice(1, 1);
  server.version = 2;
  await page.evaluate(() => refresh());
  await page.getByText('新しい連載（改題）').waitFor();
  assert.equal(server.gets[1], '?since=s1');
  const after = await page.evaluate(() => ({top: document.querySelector('#page-board').scrollTop,
    kept: document.querySelector('[data-node="f:v3"]').kept, focus: document.activeElement.dataset.focus}));
  assert.deepEqual(after, {top: 180, kept: true, focus: 'node:f:blog/a'});
  assert.equal(await node(page, 'f:blog/a/1').count(), 1);
  assert.equal(await node(page, 'f:v1').count(), 0);
  assert.deepEqual(errors, []);
});

test('A chip opens the details at its part, and a link goes to a node', {timeout: 60000}, async (t) => {
  const browser = await withBrowser(t);
  const {page, errors} = await open(browser, {width: 1280, height: 900}, {hash: `#page/plan/${encodeURIComponent('f:blog/box/z')}`});
  // The node is filtered out, inside a closed folder: the link brings it in sight.
  await node(page, 'f:blog/box/z').waitFor();
  assert.match(await node(page, 'f:blog/box/z').getAttribute('class'), /pb-mark/);

  await page.getByRole('button', {name: '要確認 1'}).click();
  const detail = page.locator('[data-detail="f:blog/a"]');
  await detail.getByText('題名を2案から選ぶ').waitFor();
  assert.equal(await detail.locator('strong').textContent(), '連載');
  await shot(page, 'board-detail.png');
  await page.getByRole('button', {name: '詳細: 新しい連載'}).click();
  assert.equal(await detail.count(), 0);

  await page.evaluate(() => { location.hash = '#page/plan/nothing'; });
  await page.getByText('その項目は、このページにありません').waitFor();
  // A link in the Console's own text opens the board in place, without a new tab.
  await page.evaluate(() => { setView('focus'); const a = document.createElement('a'); a.href = '/#page/plan/f%3Ablog%2Fa%2F1'; a.textContent = 'go'; document.body.prepend(a); a.click(); });
  await node(page, 'f:blog/a/1').waitFor();
  assert.deepEqual(errors, []);
});

test('A missing, empty or failing board says so and recovers', {timeout: 60000}, async (t) => {
  const browser = await withBrowser(t);
  const {page, server, errors} = await open(browser, {width: 1280, height: 900}, {hash: '#page/other'});
  await page.getByText('このページは見つかりません').waitFor();
  server.fail = true;
  await page.evaluate(() => { location.hash = '#page/plan'; });
  await page.getByText('新しい内容を読み込めませんでした: boom').waitFor();
  server.fail = false;
  await page.getByRole('button', {name: 'もう一度'}).click();
  await node(page, 'p:blog').waitFor();
  assert.equal(await page.locator('.pb-note').count(), 0);

  server.board = {schema: 1, state: 'error', message: '集計元に接続できません', sections: []};
  server.version = 2;
  await page.evaluate(() => refresh());
  await page.getByText('集計元に接続できません').waitFor();
  server.board = null;
  server.version = 3;
  await page.evaluate(() => refresh());
  await page.getByText('まだ内容がありません').waitFor();
  assert.deepEqual(errors, []);
});

test('It fits a phone, and English', {timeout: 60000}, async (t) => {
  const browser = await withBrowser(t);
  const {page, errors} = await open(browser, {width: 390, height: 844}, {hash: '#page/plan'});
  await node(page, 'p:blog').waitFor();
  await page.getByRole('button', {name: '要確認 1'}).click();
  const width = await page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.querySelector('#page-board').scrollWidth));
  assert.ok(width <= 390, `no sideways scroll (${width})`);
  await page.evaluate(() => { document.querySelector('#page-board').scrollTop = 0; });
  await shot(page, 'board-phone.png');
  await page.evaluate(() => localStorage.setItem('lang', 'en'));
  await page.reload();
  await page.getByRole('button', {name: 'Show all'}).waitFor();
  assert.deepEqual(errors, []);
});
