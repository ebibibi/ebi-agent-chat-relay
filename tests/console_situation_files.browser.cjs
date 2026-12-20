// The 🗂️ button under 📍 in the side panel shows only the files the family's threads attached,
// newest first in one list, without PRs or notes; 📄 HTML keeps the HTML documents alone. On a
// phone both are tabs beside 💬 and 📍.
// Run: NODE_PATH=<dir with playwright> node tests/console_situation_files.browser.cjs
const { chromium } = require('playwright');
const {openDeliverables} = require('./console_situation_fixtures.cjs');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required']});
  for (const [width, height] of [[1440, 900], [390, 844]]) {
    const {page, errors} = await openDeliverables(browser, width, height, {includeHtml: true});

    // Folded beside the conversation, a 🗂️ button sits under 📍 and opens the files alone;
    // on a phone the files and the HTML are tabs next to 💬 and 📍.
    await page.evaluate(() => openItem('t11'));
    const tab = (text) => page.locator('#d-tabs button', {hasText: text}).first();
    if (width <= 900) {
      assert.deepEqual(await page.locator('#d-tabs button').allInnerTexts(), ['💬 会話', '📍 現在地', '🗂️ ファイル', '📄 HTML']);
      await tab('ファイル').click();
    } else {
      await page.locator('#d-side .sit-hide').click();
      const rail = await page.locator('#d-side-rail').boundingBox();
      const files = page.locator('#d-side-files');
      await files.waitFor();
      assert.ok((await files.boundingBox()).y > rail.y, 'the files button is below 📍');
      assert.match(await files.innerText(), /8/);
      if (process.env.SHOTS) await page.screenshot({path: `${process.env.SHOTS}/files-rail-${width}.png`});
      await files.click();
    }
    const list = page.locator('#d-side .dlv-files');
    await list.locator('.dlv-row').first().waitFor();
    assert.match(await page.locator('#d-side .sit-title').innerText(), /🗂️ ファイル \(8\)/);
    const titles = async () => (await list.locator('.dlv-row .dlv-title').allInnerTexts()).map((t) => t.replace(/^\S+\s/, ''));
    assert.deepEqual(await titles(), ['試作 v2', 'report.md', 'summary.html', 'frame.png', '試作 v1', 'shot3.png', 'shot2.png', 'shot1.png'], 'files only, newest first');
    assert.equal(await page.locator('#d-side .sit-section.deliverables').count(), 0, 'the situation is not shown');
    assert.equal(await page.locator('#d-side a[href*="/pull/"]').count(), 0, 'no PRs');
    await page.evaluate(() => renderDetail());
    await page.waitForTimeout(200);
    assert.equal(await list.locator('.dlv-row').count(), 8, 'the view survives a redraw');
    if (process.env.SHOTS) await page.screenshot({path: `${process.env.SHOTS}/files-${width}.png`});
    // 📄 HTML keeps the HTML documents alone.
    if (width <= 900) await tab('HTML').click();
    else await page.locator('#d-side .sit-view[data-view="html"]').click();
    await page.locator('#d-side .sit-title', {hasText: '📄 HTML (1)'}).waitFor();
    assert.deepEqual(await titles(), ['summary.html']);
    if (process.env.SHOTS) await page.screenshot({path: `${process.env.SHOTS}/html-${width}.png`});
    // Back to where things stand.
    if (width <= 900) {
      await tab('現在地').click();
      await page.locator('#d-side .sit-section.deliverables').waitFor();
      await tab('会話').click();
      assert.equal(await page.locator('#d-side').isVisible(), false, 'the conversation tab hides the panel');
    } else {
      await page.locator('#d-side .sit-view[data-view="situation"]').click();
      await page.locator('#d-side .sit-section.deliverables').waitFor();
      assert.match(await page.locator('#d-side .sit-title').innerText(), /📍 現在地/);
      // 📍 on the rail always opens where things stand.
      await page.locator('#d-side .sit-view[data-view="files"]').click();
      await page.locator('#d-side .sit-hide').click();
      await page.locator('#d-side-rail').click();
      await page.locator('#d-side .sit-section.deliverables').waitFor();
    }

    // No files, no button: a note is not a file.
    await page.evaluate(() => openItem('t42'));
    await page.locator('#d-side .dlv-row').first().waitFor({state: 'attached'});
    assert.equal(await page.locator('#d-side .sit-view').count(), 0);
    assert.equal(await page.locator('#d-tabs button').count(), width <= 900 ? 2 : 0, 'no file tabs');
    assert.equal(await page.locator('#d-side-files').isVisible(), false);
    assert.deepEqual(errors, []);
    await page.close();
  }
  await browser.close();
  console.log('The files button lists only the files the family attached: passed');
})().catch((e) => { console.error(e); process.exit(1); });
