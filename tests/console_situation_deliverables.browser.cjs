// The situation panel lists what a family produced (#1537): files the bot attached in any of
// its threads and what agents declared (a PR), newest first and labelled with their thread.
// A video plays in place and keeps playing through the panel's redraw; a replaced version folds
// away; a document opens in the preview. A thread on its own with deliverables and no request
// still gets the panel, without an empty "needed from you". On a phone it is the panel tab.
// Run: NODE_PATH=<dir with playwright> node tests/console_situation_deliverables.browser.cjs
const { chromium } = require('playwright');
const {openDeliverables} = require('./console_situation_fixtures.cjs');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox', '--autoplay-policy=no-user-gesture-required']});
  for (const [width, height] of [[1440, 900], [390, 844]]) {
    const {page, errors} = await openDeliverables(browser, width, height);

    // A child shows its family's list: the parent's PR and the child's own files.
    await page.evaluate(() => openItem('t11'));
    if (width <= 900) await page.locator('#d-tabs button', {hasText: '現在地'}).first().click();
    const section = page.locator('#d-side .sit-section.deliverables');
    await section.locator('.dlv-row').first().waitFor();
    assert.match(await section.locator('.sit-head').innerText(), /📦 成果物 \(12\)/);
    // Grouped by kind in a fixed order; PRs and links fold by default (#1548).
    const groups = await section.locator('.dlv-group').evaluateAll((n) => n.map((g) => g.dataset.group));
    assert.deepEqual(groups, ['video', 'image', 'doc', 'link']);
    const shown = (group) => section.locator(`.dlv-group[data-group="${group}"] > .sit-list > .dlv-row .dlv-title`).allInnerTexts();
    assert.deepEqual((await shown('video')).map((t) => t.replace(/^\S+\s/, '')), ['試作 v2']);
    // Newest first, three per group, the rest folded.
    assert.deepEqual((await shown('image')).map((t) => t.replace(/^\S+\s/, '')), ['frame.png', 'shot3.png', 'shot2.png']);
    assert.match(await section.locator('.dlv-group[data-group="image"] summary').innerText(), /ほか 1件/);
    const links = section.locator('.dlv-group[data-group="link"] > details');
    assert.equal(await links.evaluate((d) => d.open), false, 'links start folded');
    assert.match(await links.locator('summary').innerText(), /PR・リンク \(6\)/);
    await links.locator('summary').click();
    const prs = (await links.locator('.dlv-row .dlv-title').allInnerTexts()).map((t) => t.replace(/^\S+\s/, ''));
    assert.deepEqual(prs.slice(0, 2), ['PR #105', 'PR #104'], 'newest PR first');
    assert.match(await links.locator('.dlv-row').last().innerText(), /ショート動画の企画（親）/, 'labelled with its thread');
    assert.equal(await section.locator('.dlv-row a[href="https://github.com/o/r/pull/77"]').count(), 1);
    // The replaced version is folded away.
    const fold = section.locator(':scope > .sit-list > li > details.dlv-fold').last();
    assert.match(await fold.locator('summary').innerText(), /置き換え済み（1件）/);
    assert.equal(await fold.locator('.dlv-row').isVisible(), false);
    // An image has a thumbnail.
    await section.locator('.dlv-row[data-kind="image"] .dlv-thumb img').first().waitFor();
    if (process.env.SHOTS) await page.screenshot({path: `${process.env.SHOTS}/deliverables-${width}.png`});
    // A video plays in place and survives a redraw.
    await section.locator('.dlv-row[data-kind="video"]').first().getByRole('button', {name: /再生/}).click();
    const video = section.locator('video.dlv-video');
    await video.waitFor();
    await page.evaluate(() => { document.querySelector('video.dlv-video').dataset.marker = 'kept'; renderDetail(); });
    await page.waitForTimeout(200);
    assert.equal(await page.locator('video.dlv-video[data-marker="kept"]').count(), 1, 'the playing video was not rebuilt');
    // A document opens in the preview.
    await section.locator('.dlv-row', {hasText: 'report.md'}).getByRole('button', {name: /プレビュー/}).click();
    await page.getByText('3本作りました。').waitFor();
    await page.keyboard.press('Escape');

    // A thread on its own with something produced and nothing asked still shows the panel.
    await page.evaluate(() => openItem('t42'));
    if (width <= 900) await page.locator('#d-tabs button', {hasText: '現在地'}).first().click();
    await page.locator('#d-side .sit-section.deliverables .dlv-row').waitFor();
    assert.equal(await page.locator('#d-side .sit-section.asks').count(), 0, 'no empty asks');
    assert.equal(await page.locator('#d-side .dlv-row a[href="/#note/02_Contexts/x/memo.md"]').count(), 1);
    if (process.env.SHOTS) await page.screenshot({path: `${process.env.SHOTS}/deliverables-single-${width}.png`});
    if (width > 900) {
      // Folded with nothing asked: the rail shows 📍 alone, not the text "null".
      await page.locator('#d-side .sit-hide').click();
      await page.locator('#d-side-rail').waitFor();
      assert.equal((await page.locator('#d-side-rail').innerText()).trim(), '📍');
      await page.locator('#d-side-rail').click();
    }
    assert.deepEqual(errors, []);
    await page.close();
  }
  await browser.close();
  console.log('The situation panel lists what the family produced: passed');
})().catch((e) => { console.error(e); process.exit(1); });
