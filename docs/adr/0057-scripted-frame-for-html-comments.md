# ADR-0057: Run interactive HTML reviews in a separate sandbox

- Status: accepted
- Date: 2026-12-29

## Context

A reviewer needs to point to a chart that only exists after the report runs JavaScript.
The ordinary HTML preview disables scripts. Running a delivered document in the Console's
origin would expose the conversation and authenticated controls to the document.

## Decision

Choose option A. Keep the scriptless preview intact and add a separate **Comments** view
behind **Development preview → HTML comments**, off by default. Require a thread-owned
HTML delivery. Exclude uploads, imported attachments, external links and vault files.

Serve the document from `GET /console/api/html-comments/view` into one frame. The
frame's `sandbox` attribute and the response's sandbox policy grant only `allow-scripts`.
The server inserts the overlay script before the page's own scripts. An overlay reports selections and draws highlights. The Console
owns the composer, conversation link, replies and resolve action. Store discussions in
relay SQLite by delivered path and route requests to the owning conversation. The agent
edits the same file and replies via the control plane.

**Revised 2026-12-29.** The first version served a wrapper page with the sandbox header
and nested the document in a sandboxed `srcdoc` frame inside it. On an iPhone, iOS Safari
left that nested frame blank over HTTPS, while the scriptless preview rendered. The
document now loads by URL into a single frame and carries the sandbox policy in its own
response header. Without the wrapper's `frame-src 'none'`, the Console page's `frame-src`
now limits where the document can navigate its frame: the Console itself, plus the draw.io
origin when one is configured. A navigation to a Console URL is a GET. Chromium and Firefox
omit the Strict sign-in cookie on it, but WebKit sends it. Console API GETs must therefore
stay free of side effects.

## Browser spike

The prototype used a Console-like parent with a Strict SameSite cookie. Chromium, Firefox
and WebKit gave the same results in these tests.

| Probe | Observed result |
| --- | --- |
| Load Chart.js from jsDelivr and draw a chart | Rendered |
| Read parent or top-level DOM | SecurityError |
| Read cookies or local storage | Denied or empty cookie |
| Console API GET and POST with CSRF header | Zero requests reached the server |
| External fetch and WebSocket | Blocked by connect-src |
| Submit a form | Blocked |
| Navigate the top page | Blocked |
| Navigate the document frame to an external URL | Blocked by frame-src |
| Image beacon to an unlisted host | Blocked by img-src |
| Open an external URL after a click | Worked with allow-popups, blocked without it |
| Forge a selection message | Delivered and indistinguishable from a real selection |

Omit popup permission because a clicked URL can carry document contents. Treat every
selection as untrusted even when the source window matches. Validate its shape and size,
show a plain-text quote, require a person to write and send a message, and fence the
quote as data in the agent prompt. The document receives anchors and status for drawing
highlights. It never receives comment bodies or replies.

## Consequences

On 2026-12-29 we approved six whole HTTPS hosts for scripts, styles, images and fonts
and accepted the residual CDN-log leak risk. They are `cdn.jsdelivr.net`,
`cdnjs.cloudflare.com`, `unpkg.com`, `fonts.googleapis.com`, `fonts.gstatic.com` and
`code.jquery.com`. This supports common chart libraries and fonts without pinning
package versions. Even with `connect-src 'none'`, resource paths and queries can carry
document text into CDN logs. Providers can observe IP addresses and timestamps, and
allowed hosts can serve arbitrary code. Operators can narrow or clear the list with
`CONSOLE_HTML_SCRIPT_HOSTS`. The sandbox cannot prevent a script from hanging the tab.

The [review guide](../html-comments.md) covers the image budget and the limits of moving
highlights across revisions. A saved comment survives a failed delivery or a lost anchor.

## Alternatives considered

- **B. Separate server and port.** A dedicated origin adds isolation, but every installation
  would need another service and deployment configuration. Revisit if the frame boundary
  proves inadequate.
- **C. JSON beside the HTML.** Agents could reply by editing a file directly. Concurrent
  edits by a reviewer and an agent could overwrite each other. SQLite transactions and
  an explicit reply endpoint keep both contributions.
