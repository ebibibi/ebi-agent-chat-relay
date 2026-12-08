// Video ideas: the 🎬 tag in the menu lists threads with their recording notes; a row opens the thread.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_video.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');

test('the video tag lists ideas with their notes and opens the source thread', {timeout: 30000}, async t => {
  const browser = await chromium.launch({headless:true,executablePath:process.env.CONSOLE_TEST_CHROMIUM,args:['--no-sandbox']});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width:1440,height:900},locale:'ja-JP'});
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  const idea = {title:'Copilot の既定が変わった', points:['何が変わったか','影響する人','戻し方'], tag_by:'ai'};
  const items = [
    {id:'t1', thread_id:'1', title:'調査スレッド', status:'idle', bucket:'idle', priority:2,
     tags:['video-idea'], tags_by_ai:['video-idea'], video_idea:idea},
    {id:'t2', thread_id:'2', title:'Plain', status:'waiting', bucket:'me', priority:2, tags:[]},
  ];
  await page.route('http://console.test/**', async route => {
    const p = new URL(route.request().url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body:fs.readFileSync(path.join(root,file)),contentType:
        file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html'});
    }
    let data = {};
    if (p.endsWith('/board')) data = {items,slots:{},places:[],views:[]};
    else if (p.endsWith('/workspace/plan')) data = {available:false};
    else if (p.endsWith('/workspace')) data = {available:false,entries:[]};
    else if (p.includes('/messages')) data = {messages:[]};
    return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.waitForFunction(() => state.items.length === 2);
  const nav = page.locator('.nav-views-tags');
  assert.match(await nav.innerText(), /🎬 動画撮影ネタ\s*1/);
  await nav.getByText('🎬 動画撮影ネタ').click();
  await page.waitForFunction(() => document.getElementById('view-title').textContent === '🎬 動画撮影ネタ');
  assert.equal(await page.evaluate(() => location.hash), '#tag:video-idea');
  const row = page.locator('#list .row');
  assert.equal(await row.count(), 1);
  const text = await row.innerText();
  assert.match(text, /🎬 Copilot の既定が変わった/);
  assert.match(text, /何が変わったか[\s\S]*影響する人[\s\S]*戻し方/);
  assert.equal(await row.locator('.video-tag.ai').count(), 1);
  await row.click();
  await page.waitForFunction(() => state.open === 't1');
  assert.deepEqual(errors, []);
});
