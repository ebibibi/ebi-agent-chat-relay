// Social destinations: ordered languages and instructions per network, at phone and desktop width.
const {runBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const assert = require('node:assert/strict');
runBrowser(async browser => {
  for (const width of [390, 1440]) {
    const page = await browser.newPage({viewport:{width,height:844},locale:'ja-JP'});
    const errors = [], bodies = [], confirmed = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('dialog', d => {confirmed.push(d.message()); return d.accept();});
    await routeConsole(page, async (route, {pathname}) => {
      if (pathname === '/console/api/items' && route.request().method() === 'POST') {
        bodies.push(route.request().postDataJSON());
        return route.fulfill({status:201,contentType:'application/json',body:JSON.stringify({item:{id:'c1',title:'t',bucket:'todo'}})});
      }
      return route.fulfill({contentType:'application/json',body:JSON.stringify(pathname.endsWith('/board')?{items:[],slots:{},places:[]}:{})});
    }, 'text/javascript');
    await page.goto('http://console.test/#focus');
    // Settings saved by the earlier version of this dialog.
    await page.evaluate(() => {
      localStorage.setItem('lang','ja');
      localStorage.setItem('socialTargets','X,LinkedIn');
      localStorage.setItem('socialLanguage:LinkedIn','en');
    });
    await page.reload();
    // On a phone the capture options fold until the box is used.
    const open = async () => {
      const input = page.locator('#capture-input');
      await input.focus(); await input.blur();
      await page.locator('#social-edit').click();
    };
    const dialog = page.locator('.social-dialog');
    const language = dialog.getByLabel('LinkedIn の投稿言語');
    const note = dialog.getByLabel('LinkedIn への指示', {exact:true});
    await open();
    assert.equal(await language.inputValue(),'en','the saved choice carries over');
    assert.equal(await note.isVisible(),false,'unused instructions stay folded');
    await language.selectOption({label:'英語 → 日本語'});
    await dialog.getByRole('button',{name:'LinkedIn への指示を書く'}).click();
    assert.ok(await note.evaluate(el => el === document.activeElement));
    await note.fill('英語と日本語の間に区切り線を入れる');
    const bounds = await dialog.boundingBox();
    assert.ok(bounds.x >= 0 && bounds.x+bounds.width <= width,'the dialog fits the screen');
    assert.equal(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth),true,'no sideways scroll');
    if (process.env.SHOT_DIR) await page.screenshot({path:`${process.env.SHOT_DIR}/social-${width}.png`});
    await dialog.getByRole('button',{name:'保存'}).click();
    await open();
    assert.equal(await language.inputValue(),'en+ja');
    assert.equal(await note.isVisible(),true,'saved instructions are shown');
    await language.selectOption('');
    await dialog.getByRole('button',{name:'キャンセル'}).click();
    await page.locator('#capture-input').fill('新しい記事を公開しました');
    await page.locator('#capture-social').check();
    await page.locator('#capture-send').click();
    await page.waitForFunction(() => !document.querySelector('#capture-social').checked);
    const row = 'LinkedIn: 英語 → 日本語（この順で1つの投稿にまとめる）／指示: 英語と日本語の間に区切り線を入れる';
    assert.ok(confirmed[0].includes(row),'cancel kept the saved choice and the confirmation shows it');
    assert.ok(bodies[0].note.includes(row));
    assert.deepEqual(errors,[]);
    await page.close();
  }
  return 'social destinations: ok';
});
