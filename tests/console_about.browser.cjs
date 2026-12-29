// About: version, links, Ebi Workspace and the author, in both languages at phone and desktop width.
const {runBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const assert = require('node:assert/strict');
runBrowser(async browser => {
  for (const [lang, width, connected] of [['ja', 390, false], ['ja', 1440, true], ['en', 390, true], ['en', 1440, false]]) {
    const ja = lang === 'ja';
    const page = await browser.newPage({viewport: {width, height: 844}, locale: ja ? 'ja-JP' : 'en-US'});
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await routeConsole(page, (route, {pathname}) => {
      const body = pathname.endsWith('/board') ? {items: [], slots: {}, places: []}
        : pathname.endsWith('/me') ? {identity: 'me', ui: {}, version: '6.7.8'}
        : pathname.endsWith('/workspace') ? {available: connected, entries: []} : {};
      return route.fulfill({contentType: 'application/json', body: JSON.stringify(body)});
    }, 'text/javascript');
    await page.goto('http://console.test/#focus');
    await page.evaluate(value => localStorage.setItem('lang', value), lang);
    await page.reload();
    if (width < 900) await page.locator('#nav-toggle').click();
    await page.locator('.nav-workspace').waitFor();
    await page.locator('#nav-settings-toggle').click();
    await page.locator('.nav-about').click();
    const dialog = page.locator('.about-dialog');
    await dialog.getByText('6.7.8', {exact: true}).waitFor();
    const text = await dialog.innerText();
    assert.match(text, ja ? /胡田昌彦/ : /Masahiko Ebisuda/);
    assert.match(text, ja ? /買い切りの有料プラグイン/ : /paid, one-time-purchase plugin/);
    assert.match(text, connected ? (ja ? /接続済み/ : /Connected to this Console/) : (ja ? /無くてもすべて使えます/ : /works without/));
    const links = await dialog.locator('a').evaluateAll(all => all.map(a => ({href: a.href, rel: a.rel, target: a.target})));
    assert.ok(links.every(a => a.href.startsWith('https://') && a.rel.includes('noopener') && a.target === '_blank'));
    for (const part of ['github.com/ebibibi/ebi-agent-chat-relay', '/releases', '/issues/new', 'note.com/ebibibi', 'youtube.com/@ebibibi', 'ebisuda.net']) {
      assert.ok(links.some(a => a.href.includes(part)), part);
    }
    const box = await dialog.boundingBox();
    assert.ok(box.x >= 0 && box.x + box.width <= width);
    assert.ok(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth), 'no sideways scroll');
    if (process.env.SHOT_DIR) await page.screenshot({path: `${process.env.SHOT_DIR}/about-${lang}-${width}.png`});
    await page.keyboard.press('Escape');
    await dialog.waitFor({state: 'detached'});
    assert.deepEqual(errors, []);
    await page.close();
  }
  return 'About shows the version, links, Ebi Workspace and the author';
});
