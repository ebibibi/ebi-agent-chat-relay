// Serve the real Console shell and its assets alongside a test's mocked API.
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');

// Some scenarios only serve JS/CSS and treat other assets as HTML or SVG.
function staticAsset(pathname, fallback = 'text/html') {
  if (pathname !== '/' && !pathname.startsWith('/static/')) return null;
  const file = pathname === '/' ? 'index.html' : path.basename(pathname);
  const contentType = pathname === '/' ? 'text/html'
    : file.endsWith('.css') ? 'text/css'
    : file.endsWith('.js') ? 'text/javascript' : fallback;
  return {contentType, body: fs.readFileSync(path.join(root, file))};
}

module.exports = {staticAsset};
