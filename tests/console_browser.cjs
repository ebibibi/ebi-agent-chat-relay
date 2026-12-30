const {chromium} = require('playwright');

// scrollbars: draw them taking room as on Windows; Playwright hides them by default.
function startBrowser({executablePath, args = [], scrollbars = false} = {}) {
  return chromium.launch({headless: true, executablePath, args: ['--no-sandbox', ...args],
    ignoreDefaultArgs: scrollbars ? ['--hide-scrollbars'] : []});
}

async function launchBrowser(t, executablePath, options = {}) {
  const browser = await startBrowser({executablePath, ...options});
  t.after(() => browser.close());
  return browser;
}

// Standalone scenarios return their success message. Print it only after cleanup.
async function runBrowser(scenario, options) {
  try {
    const browser = await startBrowser(options);
    let message;
    try {
      message = await scenario(browser);
    } finally {
      await browser.close();
    }
    console.log(message);
  } catch (error) {
    console.error(error);
    process.exit(1);
  }
}

// boundingBox() returns null when a redraw replaces the node between finding and measuring it.
// This does both in one step in the page, and waits until the element is drawn.
async function stableBox(page, selector) {
  const box = await page.waitForFunction((css) => {
    const rect = document.querySelector(css)?.getBoundingClientRect();
    return rect?.width ? {x: rect.x, y: rect.y, width: rect.width, height: rect.height} : null;
  }, selector);
  return box.jsonValue();
}

module.exports = {launchBrowser, runBrowser, stableBox};
