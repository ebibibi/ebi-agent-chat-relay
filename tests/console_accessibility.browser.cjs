// npm install --no-save playwright axe-core && node --test tests/console_accessibility.browser.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { launchBrowser } = require('./console_browser.cjs');
const { visitScreens } = require('../scripts/readme_screenshots.cjs');

async function checkScreen(page) {
  const failures = await page.evaluate(async () => {
    const result = await axe.run(document, { runOnly: ['color-contrast', 'color-contrast-enhanced'] });
    return result.violations.flatMap(rule =>
      rule.nodes.map(node => [rule.id, node.target, node.failureSummary]));
  });
  assert.deepEqual(failures, []);
}

test('README Focus, Tree and phone meet standard and enhanced text contrast', async t => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  // The Japanese fixtures translate the English samples in place.
  for (const language of ['en', 'ja']) {
    await visitScreens(browser, language, async (page, name) => {
      await t.test(language + ' ' + name, async () => {
        await page.addScriptTag({ path: require.resolve('axe-core/axe.min.js') });
        await checkScreen(page);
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
