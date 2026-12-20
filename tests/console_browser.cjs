const {chromium} = require('playwright');

async function launchBrowser(t, executablePath) {
  const browser = await chromium.launch({headless: true, executablePath, args: ['--no-sandbox']});
  t.after(() => browser.close());
  return browser;
}

module.exports = {launchBrowser};
