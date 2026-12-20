// Serve the real Console shell and its assets alongside a test's mocked API.
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');

function serveStatic(route, pathname) {
  const file = pathname === '/' ? 'index.html' : path.basename(pathname);
  const contentType = pathname === '/' ? 'text/html'
    : file.endsWith('.css') ? 'text/css'
    : file.endsWith('.js') ? 'text/javascript' : 'image/svg+xml';
  return route.fulfill({contentType, body: fs.readFileSync(path.join(root, file))});
}

module.exports = {serveStatic};
