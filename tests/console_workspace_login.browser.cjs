// The Workspace nav button must appear after signing in, without a page reload.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_workspace_login.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {staticAsset} = require('./console_static.cjs');

test('Workspace nav shows up after a 401 at startup once the user signs in', {timeout: 30000}, async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width:1440,height:900},locale:'ja-JP'});
  let signedIn = false;
  // Capture the sign-in callback instead of driving the passkey dialog.
  await page.addInitScript(() => {
    let auth;
    Object.defineProperty(window, 'ConsoleAuth', {configurable:true, get:() => auth,
      set:x => { auth = {...x, showLogin:done => { window.__signedIn = done; }}; }});
  });
  await page.route('http://console.test/**', async route => {
    const p = new URL(route.request().url()).pathname;
    const asset = staticAsset(p);
    if (asset) return route.fulfill(asset);
    if (!signedIn) return route.fulfill({status:401,contentType:'application/json',body:'{"error":"unauthorized"}'});
    let data = {};
    if (p.endsWith('/board')) data = {items:[],slots:{},places:[]};
    else if (p.endsWith('/workspace')) data = {available:true,entries:[]};
    return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.waitForFunction(() => typeof window.__signedIn === 'function');
  assert.equal(await page.locator('.nav-workspace').count(), 0);
  signedIn = true;
  await page.evaluate(() => window.__signedIn());
  await page.locator('.nav-workspace').waitFor({timeout: 5000});
  assert.match(await page.locator('.nav-workspace').innerText(), /Ebi Workspace/);
});
