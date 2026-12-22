const {chromium} = require('playwright');

function startBrowser({executablePath, args = []} = {}) {
  return chromium.launch({headless: true, executablePath, args: ['--no-sandbox', ...args]});
}

async function launchBrowser(t, executablePath) {
  const browser = await startBrowser({executablePath});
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

module.exports = {launchBrowser, runBrowser};
