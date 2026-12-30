// Fluent: a person's message and an agent's answer differ by shape, not only colour, and the
// folded rows under a thread keep their text centred in the taller phone touch target.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_chat_roles.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

async function open(t, width) {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width,height:844},locale:'ja-JP',isMobile:width<900,hasTouch:width<900});
  page.setDefaultTimeout(8000);
  const context = {path:'Work/Site',name:'Site',kind:'project',context:'Work',file:'status.md',revision:'r1',
    tasks:[],current:'Ready to ship',waiting:[],log:''};
  await routeConsole(page, async (route, {pathname: p}) => {
    let data = {};
    if (p.endsWith('/preview/fluent')) data = {enabled:true,forced:false,chosen:true,store:true};
    else if (p.endsWith('/board')) data = {items:[{id:'t1',thread_id:'1',title:'Work',status:'waiting',bucket:'me',priority:2,
      workspace_path:'Work/Site',workspace_source:'pinned'}],slots:{},places:[]};
    else if (p.endsWith('/workspace/plan')) data = {available:false};
    else if (p.endsWith('/workspace/context')) data = context;
    else if (p.endsWith('/workspace')) data = {available:true,entries:[context]};
    else if (p.endsWith('/items/t1/notes')) data = {notes:[]};
    else if (p.endsWith('/messages')) data = {messages:[
      {id:'m1',kind:'human',author:'me',content:'Can you tell them apart?'},
      {id:'m2',kind:'agent',author:'agent',model:'opus',content:'Yes.'}]};
    return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
  });
  const loaded = page.waitForResponse(r => r.url().endsWith('/workspace'));
  await page.goto('http://console.test/');
  await loaded;
  await page.waitForFunction(() => document.documentElement.classList.contains('preview-fluent'));
  await page.evaluate(() => openItem('t1'));
  await page.locator('.msg.agent').waitFor();
  await page.locator('#d-ws .ws-pane-summary').waitFor();
  await page.locator('#d-notes .tnotes-summary').waitFor();
  return page;
}

const style = (page, sel) => page.locator(sel).first().evaluate(e => {
  const s = getComputedStyle(e);
  return {bg: s.backgroundColor, left: `${s.borderLeftWidth} ${s.borderLeftStyle} ${s.borderLeftColor}`,
    name: getComputedStyle(e.querySelector('.who')).color};
});

test('Fluent: own messages have a yellow bar and no card; answers keep the card', {timeout: 30000}, async t => {
  const page = await open(t, 390);
  const me = await style(page, '.msg.human');
  const ai = await style(page, '.msg.agent');
  assert.equal(me.bg, 'rgba(0, 0, 0, 0)', 'own message has no card fill');
  assert.equal(me.left, '4px solid rgb(255, 210, 128)', 'own message has the yellow bar');
  assert.equal(me.name, 'rgb(255, 210, 128)', 'own name is yellow');
  assert.equal(ai.bg, 'rgb(41, 41, 41)', 'answer keeps the card fill');
  assert.equal(ai.left, '1px solid rgb(73, 73, 73)', 'answer keeps the plain card edge');
  const mask = role => page.locator(`.msg.${role} .who > span:first-child`).first()
    .evaluate(e => getComputedStyle(e, '::before').maskImage);
  const person = await mask('human');
  const bot = await mask('agent');
  assert.match(person, /^url\("data:image\/svg/);
  assert.match(bot, /^url\("data:image\/svg/);
  assert.notEqual(person, bot);
});

test('Fluent phone: folded rows under a thread centre their text vertically', {timeout: 30000}, async t => {
  const page = await open(t, 390);
  for (const sel of ['#d-ws .ws-pane-summary', '#d-notes .tnotes-summary']) {
    const [box, text] = await page.locator(sel).evaluate(e => {
      const b = e.getBoundingClientRect();
      const r = document.createRange(); r.selectNodeContents(e.querySelector('span') || e);
      const tb = r.getBoundingClientRect();
      return [{top: b.top, height: b.height}, {top: tb.top, height: tb.height}];
    });
    assert.ok(box.height >= 44, `${sel} keeps the 44px touch target (${box.height})`);
    const gap = Math.abs((text.top + text.height / 2) - (box.top + box.height / 2));
    assert.ok(gap <= 2, `${sel} text is centred (off by ${gap.toFixed(1)}px)`);
  }
});
