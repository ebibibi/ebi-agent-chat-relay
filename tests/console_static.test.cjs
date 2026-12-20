const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {staticAsset} = require('./console_static.cjs');

test('Console fixtures leave the API and non-static routes to the scenario', () => {
  for (const url of ['/api/board', '/static', '/else/static/app.js', '/app.js']) {
    assert.equal(staticAsset(url), null);
  }
});

test('Console fixtures serve real files with the MIME fallback used by each scenario', () => {
  for (const [url, file, type, fallback] of [
    ['/', 'index.html', 'text/html', 'image/svg+xml'],
    ['/static/app.js', 'app.js', 'text/javascript', 'image/svg+xml'],
    ['/static/sub/app.css', 'app.css', 'text/css', 'text/javascript'],
    ['/static/html-frame.html', 'html-frame.html', 'text/html'],
    ['/static/icon.svg', 'icon.svg', 'text/html'],
    ['/static/icon.svg', 'icon.svg', 'image/svg+xml', 'image/svg+xml'],
    ['/static/icon.svg', 'icon.svg', 'text/javascript', 'text/javascript'],
  ]) {
    assert.deepEqual(staticAsset(url, fallback), {
      contentType: type,
      body: fs.readFileSync(path.resolve(__dirname, '../claude_discord/console/static', file)),
    });
  }
});
