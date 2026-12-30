// Anonymization (ADR-0056): the line above the capture box, the header button and its window,
// the per-context choice, and what is sent. Desktop and phone widths, fictional data only.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_anonymize.browser.cjs
// Pictures: ANON_SHOT_DIR=/tmp/shots
const {test} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const SHOTS = process.env.ANON_SHOT_DIR;
const OK = {ok:true,code:'',reason:'',fix:''};
const MISSING = {ok:false,code:'not_installed',reason:'This version has no anonymizing relay yet.',fix:'Update the relay.'};
const PI = {ok:false,code:'unsupported_backend',reason:'pi is not supported.',fix:'Use Claude Code or Codex.'};
const task = (text, line) => ({text, line, done:false});
const ENTRIES = [
  {path:'サンプル商事',name:'サンプル商事',kind:'context',context:'サンプル商事',file:'single-actions.md',revision:'a',tasks:[task('見積の返事を確認する',3)]},
  {path:'サンプル商事/サイト更新',name:'サイト更新',kind:'project',context:'サンプル商事',file:'status.md',revision:'b',tasks:[task('原稿を直す',4)]},
  {path:'家のこと',name:'家のこと',kind:'context',context:'家のこと',file:'single-actions.md',revision:'c',tasks:[]},
];

// The server's rules, as far as the screens need them.
async function openConsole(t, {width = 1440, height = 900, workspace = true, relay = OK, scopes = {}} = {}) {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width,height},locale:'ja-JP',hasTouch:width < 700,isMobile:width < 700,deviceScaleFactor:width < 700 ? 2 : 1});
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  const s = {default:false, unplaced:'protect', scopes, relay, posts:[], changes:[], items:{
    t1:{on:true,source:'scope',path:'サンプル商事',late:false}, t2:{on:false,source:'default',path:null,late:false}}};
  const now = new Date().toISOString();
  const items = [
    {id:'t1',thread_id:'1',title:'見積書の文面を整える',status:'waiting',bucket:'me',priority:2,last_activity_at:now,
      ...(workspace ? {workspace_path:'サンプル商事',workspace_source:'pinned'} : {})},
    {id:'t2',thread_id:'2',title:'週末の買い物リスト',status:'waiting',bucket:'me',priority:2,last_activity_at:now,
      ...(workspace ? {workspace_path:'家のこと',workspace_source:'inferred',workspace_reason:'inferred'} : {})},
  ];
  const decide = (p) => {
    for (let parts = (p || '').split('/'); p && parts.length; parts = parts.slice(0, -1)) {
      const at = parts.join('/');
      if (at in s.scopes) return {on:s.scopes[at],source:'scope',path:at,late:false};
    }
    if (!p && s.unplaced === 'protect' && Object.values(s.scopes).some(Boolean)) return {on:true,source:'unplaced',path:null,late:false};
    return {on:s.default,source:'default',path:null,late:false};
  };
  const all = () => ({available:true,default:s.default,unplaced:s.unplaced,scopes:s.scopes,relay:s.relay,
    threads:Object.entries(s.items).filter(([, v]) => v.on).map(([k]) => k.slice(1))});
  await routeConsole(page, async (route, {request:req, url, pathname:p}) => {
    let data = {};
    const item = p.match(/\/anonymize\/items\/(.+)$/)?.[1];
    if (p.endsWith('/board')) data = {items,slots:{},places:[]};
    else if (p.endsWith('/workspace/plan')) data = {available:false,reason:'plugin'};
    else if (p.endsWith('/workspace')) data = {available:workspace,entries:workspace ? ENTRIES : []};
    else if (item) {
      if (req.method() === 'POST') {
        s.changes.push([item, req.postDataJSON()]);
        s.items[item] = {on:req.postDataJSON().value === 'on',source:'person',path:null,late:req.postDataJSON().value === 'on'};
      }
      data = {...s.items[item],relay:s.relay};
    } else if (p.endsWith('/anonymize/preview')) data = {...decide(url.searchParams.get('path')),relay:s.relay};
    else if (p.endsWith('/anonymize')) {
      if (req.method() === 'PATCH') {
        const body = req.postDataJSON(); s.changes.push(body);
        if ('path' in body) {
          s.scopes = {...s.scopes};
          if (body.value === 'inherit') delete s.scopes[body.path]; else s.scopes[body.path] = body.value === 'on';
        } else Object.assign(s, body);
      }
      data = all();
    } else if (p.endsWith('/items') && req.method() === 'POST') {
      s.posts.push(req.postDataJSON());
      data = {item:{id:'c'+s.posts.length,title:'x',bucket:'todo',status:'open',priority:2}};
      if (!s.relay.ok) Object.assign(data, {start_error:'Not started: anonymization is on',anonymize:s.relay});
    } else if (p.endsWith('/messages')) data = {messages:[
      {id:1,kind:'human',author:'あなた',content:'佐藤花子さんへの見積の文面を整えて。',created_at:now},
      {id:2,kind:'agent',author:'agent',is_bot:true,content:'佐藤花子さんへの文面を整えました。',created_at:now},
      ...(s.posted || []).map((content, i) => ({id:3+i,kind:'agent',author:'agent',is_bot:true,content,created_at:now}))]};
    return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.waitForFunction(() => document.getElementById('anonymize-small'));
  await page.evaluate(() => setView('me'));
  await page.locator('.row').first().waitFor();
  t.after(() => assert.deepEqual(errors, []));
  return {page, s};
}
const shot = async (page, name) => {
  if (!SHOTS) return;
  await page.waitForTimeout(250);
  await page.screenshot({path:path.join(SHOTS, `${name}.png`)});
};
const noOverflow = async page => assert.equal(
  await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), true);

for (const [name, width, height] of [['pc', 1440, 900], ['phone', 390, 844]]) {
  test(`before sending: on, why, and only for this one (${name})`, {timeout:30000}, async t => {
    const {page, s} = await openConsole(t, {width, height, scopes:{'サンプル商事':true}});
    const line = page.locator('#anonymize-capture');
    await page.locator('#capture-input').click();
    await line.waitFor();
    // The context is not known yet, so it is on to be safe.
    assert.match(await line.innerText(), /匿名モード: オン[\s\S]*未定/);
    await shot(page, `${name}-1-capture-unplaced`);
    await page.locator('#workspace-capture select').selectOption('サンプル商事/サイト更新');
    await page.waitForFunction(() => /「サンプル商事」の設定/.test(document.getElementById('anonymize-capture').innerText));
    await page.locator('#capture-input').fill('佐藤花子さんへの返信を下書きして');
    await shot(page, `${name}-2-capture-context-on`);
    await noOverflow(page);
    await page.locator('#capture-send').click();
    await page.waitForFunction(() => document.getElementById('capture-input').value === '');
    assert.equal('anonymize' in s.posts[0], false);
    // A choice for one conversation goes with it and is then forgotten.
    await page.locator('#capture-input').click();
    await line.getByRole('button', {name:'変更'}).click();
    const pop = page.locator('.anon-pop');
    await pop.getByRole('group', {name:'次に始める会話'}).getByRole('button', {name:'オフ', exact:true}).click();
    await shot(page, `${name}-3-window-next`);
    await noOverflow(page);
    await pop.getByRole('button', {name:'閉じる'}).click();
    assert.match(await line.innerText(), /匿名モード: オフ[\s\S]*この会話で選択/);
    await page.locator('#capture-input').fill('公開済みの記事を要約して');
    await page.locator('#capture-send').click();
    await page.waitForFunction(() => document.getElementById('capture-input').value === '');
    assert.equal(s.posts[1].anonymize, false);
    await page.waitForFunction(() => /匿名モード: オン/.test(document.getElementById('anonymize-capture').innerText));
  });

  test(`a conversation: on by its context, turned on late, turned off (${name})`, {timeout:30000}, async t => {
    const {page, s} = await openConsole(t, {width, height, scopes:{'サンプル商事':true}});
    // The list marks only protected conversations.
    assert.equal(await page.locator('.row .anon-tag').count(), 1);
    await page.evaluate(() => openItem('t1'));
    const head = page.locator('.anon-head');
    await page.waitForFunction(() => /オン/.test(document.querySelector('.anon-head')?.innerText || ''));
    assert.match(await head.innerText(), /オン · 「サンプル商事」の設定/);
    await shot(page, `${name}-4-conversation-on`);
    await noOverflow(page);
    await page.evaluate(() => openItem('t2'));
    await page.waitForFunction(() => /オフ/.test(document.querySelector('.anon-head')?.innerText || ''));
    await head.click();
    const pop = page.locator('.anon-pop');
    assert.match(await pop.innerText(), /ここまでに送った内容は取り戻せません/);
    await shot(page, `${name}-5-window-before-on`);
    const mine = pop.getByRole('group', {name:'この会話'});
    await mine.getByRole('button', {name:'オン', exact:true}).click();
    await page.waitForFunction(() => /実名のままAIに渡っています/.test(document.querySelector('.anon-pop').innerText));
    assert.deepEqual(s.changes.at(-1), ['t2', {value:'on'}]);
    await shot(page, `${name}-6-window-late`);
    await noOverflow(page);
    // Off asks first; "cancel" changes nothing.
    page.once('dialog', d => d.dismiss());
    await mine.getByRole('button', {name:'オフ', exact:true}).click();
    assert.equal(s.items.t2.on, true);
    page.once('dialog', d => { assert.match(d.message(), /実名のまま/); d.accept(); });
    await mine.getByRole('button', {name:'オフ', exact:true}).click();
    await page.waitForFunction(() => /オフ/.test(document.querySelector('.anon-head')?.innerText || ''));
    assert.deepEqual(s.changes.at(-1), ['t2', {value:'off'}]);
    await page.keyboard.press('Escape');
    assert.equal(await pop.count(), 0);
    assert.equal(await page.locator('.anon-head').count(), 1);
  });

  test(`a context's choice in the Workspace panel (${name})`, {timeout:30000}, async t => {
    const {page, s} = await openConsole(t, {width, height});
    await page.evaluate(() => window.ConsoleWorkspace.open('サンプル商事'));
    const box = page.locator('.anon-scope');
    await box.waitFor();
    assert.match(await box.innerText(), /いま：オフ（全体の初期値）/);
    await box.getByRole('button', {name:'オン', exact:true}).click();
    await page.waitForFunction(() => /いま：オン/.test(document.querySelector('.anon-scope').innerText));
    assert.deepEqual(s.changes.at(-1), {path:'サンプル商事',value:'on'});
    await shot(page, `${name}-7-context-on`);
    await page.locator('.ws-entry', {hasText:'サイト更新'}).click();
    assert.match(await box.innerText(), /いま：オン（「サンプル商事」の設定）/);
    assert.equal(await box.getByRole('button', {name:'継承'}).getAttribute('aria-pressed'), 'true');
    await shot(page, `${name}-8-project-inherits`);
    await noOverflow(page);
    assert.doesNotMatch(await page.locator('.ws-content').innerText(), /null/);
    // Weakening asks first.
    page.once('dialog', d => d.accept());
    await box.getByRole('button', {name:'オフ', exact:true}).click();
    await page.waitForFunction(() => /いま：オフ/.test(document.querySelector('.anon-scope').innerText));
    assert.deepEqual(s.changes.at(-1), {path:'サンプル商事/サイト更新',value:'off'});
  });

  test(`it says why it cannot send (${name})`, {timeout:30000}, async t => {
    const {page, s} = await openConsole(t, {width, height, scopes:{'サンプル商事':true}, relay:MISSING});
    await page.locator('#capture-input').click();
    await page.waitForFunction(() => /匿名化の中継がまだ入っていません/.test(document.getElementById('anonymize-capture').innerText));
    await shot(page, `${name}-9-cannot-send`);
    await noOverflow(page);
    // The refusal itself is in the page's language too, from its code.
    s.relay = PI;
    await page.locator('#capture-input').fill('佐藤花子さんへの返信');
    await page.locator('#capture-send').click();
    await page.getByText('このAIは匿名モードに対応していません').first().waitFor();
  });
}

// What _refuse_turn stores: tests/test_anonymize_turns.py holds the same text.
const REFUSED = '**Anonymization**\nNot started: anonymization is on for this conversation, but it cannot run. No model. Download it. (code: models_missing)';
test('a refusal inside a conversation is worded in the language of the page', {timeout:30000}, async t => {
  const {page, s} = await openConsole(t, {width:390, height:844});
  s.posted = [REFUSED, REFUSED.replace('models_missing', 'something_new')];
  await page.locator('.row').first().click();
  const known = page.getByText('実名を見つけるモデルが入っていません。サーバーで ccdb anonymize install を実行してください。');
  await known.waitFor();
  assert.equal(await known.count(), 1);
  assert.equal(await page.getByText('Not started:').count(), 1);
  await noOverflow(page);
  await shot(page, 'phone-10-refused-in-conversation');
});

test('without Ebi Workspace: the default and one conversation at a time', {timeout:30000}, async t => {
  const {page, s} = await openConsole(t, {workspace:false});
  s.items.t1 = {on:false,source:'default',path:null,late:false};
  await page.evaluate(() => window.ConsoleAnonymize.load());
  // Nothing is on: one small button, no line.
  const small = page.locator('#anonymize-small');
  await small.waitFor();
  await page.waitForFunction(() => document.getElementById('anonymize-capture').hidden);
  await small.click();
  const pop = page.locator('.anon-pop');
  assert.equal(await pop.locator('select').count(), 0);
  await pop.getByRole('group', {name:'設定のない会話'}).getByRole('button', {name:'オン', exact:true}).click();
  await page.waitForFunction(() => /全体の初期値/.test(document.getElementById('anonymize-capture').innerText));
  assert.deepEqual(s.changes.at(-1), {default:true});
  await shot(page, 'pc-10-without-workspace');
});

test('phone: the small button is an icon, and the capture options never sit under the buttons', {timeout:30000}, async t => {
  const {page, s} = await openConsole(t, {width:390, height:844, workspace:false});
  s.items.t1 = {on:false,source:'default',path:null,late:false};
  await page.evaluate(() => window.ConsoleAnonymize.load());
  await page.locator('#capture-input').click();
  await page.locator('#capture-input').fill('https://example.com/a-fairly-long-address/');
  const small = page.getByRole('button', {name:'匿名モード: オフ'});
  await small.waitFor();
  assert.equal((await small.textContent()).trim(), '🛡️');
  const overlaps = await page.evaluate(() => {
    const box = (el) => el.getBoundingClientRect();
    const options = [...document.querySelectorAll('.capture .capture-options .autostart')].map(box);
    const buttons = [...document.querySelector('.capture .capture-actions').children]
      .filter((el) => !el.classList.contains('capture-options') && el.offsetParent).map(box);
    return options.some((o) => buttons.some((b) => o.left < b.right && b.left < o.right && o.top < b.bottom && b.top < o.bottom));
  });
  assert.equal(overlaps, false);
  // 📎, 🌙 and 🛡️ sit side by side: one size of box and of glyph.
  const sizes = await page.evaluate(() => ['.capture .attach', '.capture .night', '#anonymize-small'].map((q) => {
    const el = document.querySelector(q);
    const r = el.getBoundingClientRect();
    return `${Math.round(r.width)}x${Math.round(r.height)} ${getComputedStyle(el).fontSize}`;
  }));
  assert.deepEqual(new Set(sizes).size, 1, sizes.join(' / '));
  await noOverflow(page);
  await shot(page, 'phone-11-capture-row');
});
