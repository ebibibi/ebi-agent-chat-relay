// npm install --no-save playwright axe-core && node --test tests/console_accessibility.browser.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { launchBrowser } = require('./console_browser.cjs');
const { visitScreens } = require('../scripts/readme_screenshots.cjs');

// One module per independently reversible change. Run all rules in one pass per fixture.
const fs = require('node:fs');
const checks = fs.readdirSync(__dirname + '/console_a11y')
  .filter(file => file.endsWith('.cjs')).map(file => require('./console_a11y/' + file));
const rules = checks.flatMap(check => check.rules || []);

async function checkScreen(page) {
  const failures = await page.evaluate(async runOnly => {
    const result = await axe.run(document, { runOnly });
    return result.violations.flatMap(rule =>
      rule.nodes.map(node => [rule.id, node.target, node.failureSummary]));
  }, rules);
  assert.deepEqual(failures, []);
  for (const check of checks) await check.screen?.(page);
}

test('README Focus, Tree and phone pass Console accessibility checks', async t => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  // The Japanese fixtures translate the English samples in place.
  for (const language of ['en', 'ja']) {
    await visitScreens(browser, language, async (page, name) => {
      await t.test(language + ' ' + name, async () => {
        await page.addScriptTag({ path: require.resolve('axe-core/axe.min.js') });
        await checkScreen(page);
      });
      await t.test(language + ' Fluent ' + name, async () => {
        let enabled = true;
        await page.route('**/preview/fluent', route => route.fulfill({json: {enabled, store: true}}));
        await page.evaluate(() => ConsoleDevPreview.load());
        await page.waitForSelector('html.preview-fluent');
        await page.evaluate(() => document.fonts.ready);
        await checkScreen(page);
        enabled = false;
        await page.evaluate(() => ConsoleDevPreview.load());
        await page.unroute('**/preview/fluent');
      });
      if (name === 'console-focus.png') {
        await t.test(language + ' selected automatic candidate', async () => {
          await page.evaluate(() => { closeItem(); setView('candidate'); });
          await page.locator('.row.sel .started-auto').first().waitFor();
          await checkScreen(page);
        });
      }
    });
  }
});
