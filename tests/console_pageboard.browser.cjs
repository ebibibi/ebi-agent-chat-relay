// A board page (ADR-0048): data in, the Console's own parts out. Filters, folding, details and
// links to a node work on it, what the person did survives a new board, and nothing in the data
// becomes markup.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_pageboard.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const path = require('node:path');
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
  await routeConsole(page, async (route, {url, pathname: p}) => {
    let data = {};
    if (p.endsWith('/pages/plan/board')) {
      server.gets.push(url.search);
      if (server.fail) return route.fulfill({status: 500, contentType: 'application/json', body: '{"error":"boom"}'});
      const sig = `s${server.version}`;
      data = url.searchParams.get('since') === sig ? {unchanged: true, sig}
        : {page: {slug: 'plan', title: '🗂 企画ボード'}, board: server.board, updated_at: new Date().toISOString(), sig};
    } else if (p.endsWith('/board')) data = {items: server.items || [], secretary: server.secretary, slots: {}, places: [], pages: server.pages()};
    else if (p.endsWith('/workspace')) data = {available: true, entries: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.addInitScript(()=>localStorage.setItem('notify','0'));
  await page.goto(`http://console.test/${hash}`);
  return {page, server, errors};
}
const shot = async (page, name) => { if (SHOTS) await page.screenshot({path: path.join(SHOTS, name)}); };
const node = (page, id) => page.locator(`[data-node="${id}"]`);

test('A board opens from the menu and is drawn from data only', {timeout: 60000}, async (t) => {
  const browser = await launchBrowser(t);
  const {page, server, errors} = await open(browser, {width: 1280, height: 900});
  const entry = page.locator('.nav-page', {hasText: '企画ボード'});
  await entry.click();
  await node(page, 'p:blog').waitFor();
  assert.equal(await page.evaluate(() => location.hash), '#page/plan');
  assert.equal(await page.locator('#view-title').textContent(), '🗂 企画ボード');
  assert.match(await entry.getAttribute('class'), /active/);
  assert.equal(await page.locator('#list').isVisible(), false);
  assert.equal(await page.locator('#page-board').isVisible(), true);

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
  const browser = await launchBrowser(t);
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
  const browser = await launchBrowser(t);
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
  const browser = await launchBrowser(t);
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
  const browser = await launchBrowser(t);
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
  const browser = await launchBrowser(t);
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

test('Live board keeps typing, answers cards and dispatches declared values', async t => {
  const browser = await launchBrowser(t);
  for (const width of [1280,390]) {
    const board = sample();
    board.sections[1].widgets[0].nodes.pop();
    board.actions = [{id:'save', label:'担当を更新', kind:'queue', token:'r1', form:[
      {id:'team',type:'search',label:'担当チーム',options:['編集部','広報'],required:true},
      {id:'memo',type:'text',label:'申し送り'}]}];
    board.sections.splice(1,0,{id:'work',title:'今週の作業',widgets:[
      {type:'threads',style:'line',id:'live',ids:['1','2']},
      {type:'decisions',id:'cards',ids:['1']},
      {type:'form',id:'edit',action:'save'},
      {type:'ask',id:'ask',title:'AI に依頼'}]});
    const {page,server,errors} = await open(browser,{width,height:900},{board,hash:'#page/plan'});
    page.setDefaultTimeout(3500);
    const calls=[];
    await page.route('**/api/pages/plan/actions*', route => {
      calls.push(route.request().postDataJSON());
      return route.fulfill({json:{key:'abc'}});
    });
    await page.route('**/api/pages/plan/actions/abc', route => route.fulfill({json:{effects:[
      {type:'panel',widgets:[{id:'ack',type:'text',text:'更新しました'}]}]}}));
    server.items=['新連載のタイトル案','図版を制作中'].map((title,i)=>({id:'t'+(i+1),thread_id:String(i+1),
      title,status:i?'running':'waiting',running:!!i,bucket:i?'ai':'me',priority:2,tags:[],last_activity_at:new Date().toISOString()}));
    server.secretary={review:[],decide:[{id:'t1',request_id:10,thread_id:'1',kind:'waiting',item_title:server.items[0].title,
      detail:{},reasons:[],origin:'mark',card:{title:'連載のタイトルを決めてください',context:'初回の原稿で使います。',deadline:'金曜日',
      options:[{label:'街を歩く',effect:'短い題名を採用します',recommended:true},{label:'路地裏の風景',effect:'写真を中心にします'}]}}]};
    await page.evaluate(()=>refresh());
    const box=page.locator('#page-board');
    await box.locator('.sec-title').waitFor();
    await box.getByLabel('担当チーム',{exact:true}).fill('編集部');
    const memo=box.getByLabel('申し送り');
    await memo.fill('初校までに確認');
    server.items[1].title='図版を確認中';
    server.version++;
    await page.evaluate(()=>refresh());
    await box.getByText(/図版を確認中/).first().waitFor();
    assert.equal(await memo.evaluate(e=>e===document.activeElement),true);
    assert.equal(await memo.inputValue(),'初校までに確認');
    assert.equal(await box.evaluate(e=>e.scrollWidth<=e.clientWidth+1),true);
    await shot(page,'live-'+width+'.png');
    if(width===390){ await box.evaluate(el=>el.scrollTop=el.scrollHeight); await shot(page,'live-390-form.png'); }
    await box.getByRole('button',{name:'担当を更新'}).click();
    await page.locator('dialog').getByText('更新しました').waitFor();
    await page.locator('dialog button').first().click();
    const reply = page.waitForRequest('**/items/t1/reply');
    await box.getByRole('button',{name:'街を歩く'}).first().click();
    assert.equal((await reply).postDataJSON().request_id,10);
    await box.locator('.sec-card.sent').waitFor();
    const request=page.waitForRequest('**/api/items');
    await page.route('**/api/items',route=>route.fulfill({json:{item:{id:'t9',thread_id:'9'}}}));
    await box.getByLabel('依頼内容').fill('図版の案を出して');
    await box.getByText('スレッドを開始').click();
    assert.equal((await request).postDataJSON().start,true);
    assert.deepEqual(calls,[{id:'save',token:'r1',values:{team:'編集部',memo:'初校までに確認'}}]);
    assert.deepEqual(errors,[]);
    await page.close();
  }
});

test('Only explicit confirmation runs a privileged operation; placements have a separate route',async t=>{
  const browser=await launchBrowser(t);
  const board={schema:1,state:'ready',actions:[{id:'check',kind:'start',prompt:'Read the draft',label:'Inspect',token:'v1'}],
    sections:[{id:'one',widgets:[{id:'buttons',type:'buttons',actions:['check']},{id:'rows',type:'threads',style:'full',ids:['1']}]}]};
  const pages=()=>[{slug:'plan',kind:'board',title:'Plan',board_version:'v1',targets:{a:'Design',b:'Build'},
    placements:{t1:{node:'a',reason:'chosen',token:'rev'}}}];
  const {page,server,errors}=await open(browser,{width:1280,height:900},{hash:'#page/plan',board,pages});
  page.setDefaultTimeout(4000);
  server.items=[{id:'t1',thread_id:'1',title:'Draft',bucket:'ai',status:'running',priority:2,tags:[]}];
  await page.evaluate(()=>refresh());
  const calls=[];
  await page.route('**/api/**',route=>{
    const r=route.request();
    if(r.method()!=='POST') return route.fallback();
    calls.push([r.url(),r.postDataJSON()]);
    return route.fulfill({json:{operation:board.actions[0],item:{thread_id:'2'}}});
  });
  await page.locator('#page-board .row select.pb-place').selectOption('b');
  await page.waitForFunction(()=>document.querySelector('.pb-place')?.disabled===false);
  assert.deepEqual(calls.find(([url])=>url.endsWith('/place'))[1],{item:'t1',node:'b',token:'rev'});
  for(const accept of [false,true]) {
    page.once('dialog',d=>{assert.match(d.message(),/Read the draft/);return accept?d.accept():d.dismiss();});
    const b=page.getByRole('button',{name:'Inspect'});
    await b.click();
    await page.waitForFunction(()=>!document.querySelector('.pb-buttons button').disabled);
    assert.equal(calls.filter(([url])=>url.endsWith('/api/items')).length,Number(accept));
  }
  assert.deepEqual(errors,[]);
});

test('A keyboard shortcut opens the board; home is opt-in and a stale action reloads without retry',async t=>{
  const browser=await launchBrowser(t);
  const board=sample();
  board.actions=[{id:'x',token:'v1',kind:'queue',label:'Save'}];
  board.sections.unshift({id:'control',widgets:[{id:'btn',type:'buttons',actions:['x']}]});
  const {page,server,errors}=await open(browser,{width:1280,height:900},{board});
  page.setDefaultTimeout(4000);
  await page.locator('.nav-page').first().waitFor();
  await page.keyboard.press('g');
  await page.keyboard.press('1');
  await page.locator('.pb-home').click();
  await page.goto('http://console.test/');
  await page.locator('.pb-home[aria-pressed=true]').waitFor();
  let clicks=0;
  await page.route('**/api/pages/plan/actions',route=>{
    clicks++;
    server.board.actions[0].label='Retry';
    server.board.actions[0].token='v2';
    server.version++;
    return route.fulfill({status:409,json:{error:'stale action'}});
  });
  await page.getByRole('button',{name:'Save',exact:true}).click();
  await page.getByRole('button',{name:'Retry',exact:true}).waitFor();
  assert.equal(clicks,1);
  assert.deepEqual(errors,[]);
});

test('Finish includes descendants and offers undo',async t=>{
  const browser=await launchBrowser(t);
  const action={id:'finish',kind:'finish',ids:['1'],label:'Finish group',token:'r1'};
  const board={schema:1,state:'ready',actions:[action],sections:[{id:'main',widgets:[
    {id:'rows',type:'threads',style:'line',ids:['1']},{id:'b',type:'buttons',actions:['finish']}]}]};
  const {page,server}=await open(browser,{width:390,height:900},{hash:'#page/plan',board});
  page.setDefaultTimeout(4000);
  server.items=['Parent','Child'].map((title,i)=>({id:'t'+(i+1),thread_id:String(i+1),title,parent_id:i?'t1':null,
      bucket:'ai',status:'running',priority:2,tags:[]}));
  await page.evaluate(()=>refresh());
  await page.locator('.pb-threads summary').click();
  await page.locator('.pb-threads').getByText('Child').waitFor();
  const calls=[];
  await page.route('**/api/**',route=>{
    const r=route.request();
    if(r.method()!=='POST') return route.fallback();
    const path=new URL(r.url()).pathname;
    calls.push(path);
    return route.fulfill({json:path.endsWith('/actions')?{operation:action}:{}});
  });
  page.once('dialog',d=>{assert.match(d.message(),/Child/);return d.accept();});
  await page.getByRole('button',{name:'Finish group'}).click();
  const handoff = page.locator('.handoff-dialog');
  await handoff.getByRole('heading', {name:'Child'}).waitFor();
  await handoff.getByRole('button', {name:'確認して完了'}).click();
  await page.locator('.toast.undo').waitFor();
  const reopened=page.waitForResponse('**/items/t1/reopen');
  await page.locator('.toast.undo button.btn').click();
  await page.waitForFunction(()=>document.querySelector('.toast.undo')===null);
  await reopened;
  assert.deepEqual(calls.filter(p=>p.includes('/items/')).map(p=>p.split('/items/')[1]),['t2/done','t1/done','t2/reopen','t1/reopen']);
});

// Opening the Console must not wait for every finished item there ever was (#2531).
async function openHome(t, sections, view = {viewport: {width: 1280, height: 900}}) {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({...view, locale: 'ja-JP'});
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, []));
  const item = (n, extra) => ({id: `t${n}`, thread_id: `${n}`, title: `thread ${n}`, status: 'waiting', bucket: 'me', priority: 2, tags: [], ...extra});
  const old = item(9, {title: 'finished long ago', status: 'done', bucket: 'done'});
  const ctl = {page, asked: [], placements: {t1: {node: 'n', reason: '', token: null}}, pagesSig: 'p1'};
  await routeConsole(page, async (route, {url, pathname: p}) => {
    let data = {};
    if (p.endsWith('/pages/goals-preview/board')) data = {board: {schema: 1, sections}, updated_at: new Date().toISOString(), sig: 'g1'};
    else if (p.endsWith('/console/api/board')) {
      ctl.asked.push({done: url.searchParams.get('done'), pages: url.searchParams.get('pages')});
      const all = url.searchParams.get('done') === 'all';
      const kept = url.searchParams.get('pages') === ctl.pagesSig;
      const goals = {slug: 'goals-preview', title: 'Goals', kind: 'board', pull: true, open_count: 0, board_version: '1',
        ...(kept ? {kept: true} : {targets: {n: 'Node'}, placements: ctl.placements})};
      data = {items: all ? [item(1), old] : [item(1)], done_scope: all ? 'all' : 'recent', sig: `${all}-${ctl.asked.length}`,
        slots: {}, places: [], pages: [goals], pages_sig: ctl.pagesSig};
    } else if (p.endsWith('/workspace')) data = {available: true, entries: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.addInitScript(() => localStorage.setItem('notify', '0'));
  await page.goto('http://console.test/');
  await page.getByText('Home goals').waitFor();
  return ctl;
}
const home = (widgets) => [{id: 's', title: 'Home goals', widgets: [{type: 'text', id: 'w0', text: 'one'}, ...widgets]}];

test('The home view asks for recent items only', {timeout: 60000}, async (t) => {
  const c = await openHome(t, home([]));
  await c.page.evaluate(() => refresh());
  assert.deepEqual([...new Set(c.asked.map((a) => a.done))], [null]);
});

test('A board that lists threads is drawn first and gets the old finished ones after', {timeout: 60000}, async (t) => {
  const c = await openHome(t, home([{type: 'threads', id: 'w', style: 'line', ids: ['1', '9']}]));
  await c.page.waitForFunction(() => state.byId.has('t9'));
  assert.equal(c.asked[0].done, null, 'the first answer does not wait for the history');
  assert.equal(c.asked.at(-1).done, 'all');
});

test('Placements this browser holds are kept, and replaced when they change', {timeout: 60000}, async (t) => {
  const c = await openHome(t, home([]));
  const placed = () => c.page.evaluate(() => Object.keys(ConsoleBoards.pages()[0].placements));
  await c.page.evaluate(() => refresh());
  assert.deepEqual(c.asked.slice(-1)[0].pages, 'p1');
  assert.deepEqual(await placed(), ['t1']);
  c.placements = {t2: {node: 'n', reason: '', token: null}};
  c.pagesSig = 'p2';
  await c.page.evaluate(() => refresh());
  assert.deepEqual(await placed(), ['t2']);
  await c.page.evaluate(() => refresh());
  assert.deepEqual(await placed(), ['t2']);
});

test('An answer dropped for another refresh does not claim the placements it brought', {timeout: 60000}, async (t) => {
  const c = await openHome(t, home([]));
  const placed = () => c.page.evaluate(() => Object.keys(ConsoleBoards.pages()[0].placements));
  assert.deepEqual(await placed(), ['t1']);
  c.placements = {t2: {node: 'n', reason: '', token: null}};
  c.pagesSig = 'p2';
  // The open item is not in the recent answer, so that answer is dropped and all are asked for.
  await c.page.evaluate(() => { state.open = 'gone'; return refresh(); });
  assert.deepEqual(c.asked.slice(-2).map((q) => q.pages), ['p1', 'p1']);
  assert.deepEqual(await placed(), ['t2']);
});

// The header scrolls sideways, so a column flex may shrink it to nothing: a long board then
// squeezed ☰ out of reach and a phone had no way to leave the goals screen.
test('phone: a long board leaves the header whole, and its menu opens another view', {timeout: 60000}, async (t) => {
  const long = Array.from({length: 80}, (_, i) => ({type: 'text', id: `l${i}`, text: `line ${i}`}));
  const {page} = await openHome(t, home(long), {viewport: {width: 412, height: 844}, isMobile: true, hasTouch: true});
  const size = await page.locator('.list-head').evaluate((e) => ({shown: e.clientHeight, needed: e.scrollHeight}));
  assert.ok(size.shown >= size.needed, `the header shows ${size.shown}px of ${size.needed}px`);
  assert.ok(await page.locator('#page-board').evaluate((e) => e.scrollHeight > e.clientHeight), 'the board scrolls itself');
  await page.locator('#nav-toggle').tap();
  await page.locator('#nav-views button:visible').filter({hasText: await page.evaluate(() => T.ai)}).first().tap();
  await page.waitForFunction(() => !document.querySelector('.list-pane').classList.contains('board-view'));
});
