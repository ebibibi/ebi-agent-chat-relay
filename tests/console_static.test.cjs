const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {staticAsset, routeConsole} = require('./console_static.cjs');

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

test('Console routing serves assets first and forwards other requests with the full URL', async () => {
  let dispatch;
  const page = {
    route(pattern, listener) {
      assert.equal(pattern, 'http://console.test/**');
      dispatch = listener;
      return Promise.resolve('registered');
    },
  };
  const send = path => {
    const request = {url: () => 'http://console.test' + path};
    return dispatch({request: () => request, fulfill: asset => asset.contentType});
  };
  const handle = (route, {request, url, pathname}) => {
    assert.equal(request, route.request());
    assert.equal(url.href, request.url());
    assert.equal(pathname, '/api/board');
    return url.searchParams.get('view');
  };
  assert.equal(await routeConsole(page, handle), 'registered');
  assert.equal(await send('/static/icon.svg?v=1'), 'text/html');
  assert.equal(await send('/api/board?view=all'), 'all');
  await routeConsole(page, handle, 'image/svg+xml');
  assert.equal(await send('/static/icon.svg?v=2'), 'image/svg+xml');
});
