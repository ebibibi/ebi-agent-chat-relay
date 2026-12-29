# Comment on a delivered HTML file

**HTML comments is off by default.** Turn on **Development preview → HTML comments**
in the Console. Choose **Comments** beside an agent's HTML attachment in the conversation
or in Deliverables. This view runs scripts. Use **Preview** for the scriptless view.

## Ask for a change

1. Choose **Select text** and highlight up to 1,000 characters, or choose **Pick element**
   and click a chart, image or table cell. Check the quote shown in the Console before sending.
2. Write a request such as “Add units to both axes” and choose **Send** (Ctrl/Cmd+Enter).
   Each comment or reply can contain up to 10,000 characters. The Console saves it and
   sends the request to the conversation that delivered the file. **Thread** opens that
   conversation in a new tab. If you see **Saved, but not delivered to AI**, the comment
   is on file. Check the conversation before sending a follow-up.
3. **AI's turn** means a reply is due. The agent receives the delivered file path and
   instructions to edit it in place and reply on the comment. **Your turn** appears
   when the agent replies. Click a comment to return to its location. On small screens,
   use **Comments** to show or hide the list.
4. Choose **Resolve** when satisfied. Only a person can resolve a comment. Replying to a
   resolved comment reopens it and sends the new request to the agent.

The open view checks for updates about every 2.5 seconds. When the HTML bytes change,
the document runs again. The Console keeps your draft and its quote and restores your
approximate scroll position. Changes to an image alone do not trigger a reload.
Comments belong to the delivered file URL. Sending a new attachment creates a separate review.

For repeated text, the Console compares up to 64 characters on either side and uses the
previous offset to break ties. A missing quote appears under **Lost their place**.
For elements, a stable unique HTML ID works best. If a positional selector now points
to different text, the Console looks for a unique match by tag and text. Ambiguous moves
go under **Lost their place** too. An identical replacement in the same slot is
indistinguishable from the original. Check highlights after reordering duplicate rows or
charts without text.

## Prepare a file

Use an agent-delivered `.html` or `.htm` file up to 10 MiB. Larger files return HTTP 413
and open only in the script-free 👁 preview. The whole document is reloaded after each
rewrite, so large files open more slowly, especially on phones.
Invalid UTF-8 bytes display as replacement characters. Only thread-owned Console files
qualify. Uploads and imported attachments use the shared key `0` and have no owning agent
for this workflow. Discord CDN links and vault files are also excluded.

Embed assets or deliver images alongside the HTML in the same conversation. The Console
matches relative `<img src>` and inline CSS `url(...)` references by unique filename
(PNG, JPEG, GIF, WebP or SVG). Duplicate filenames and symlinks are skipped. Each source
image may be up to 2 MiB. The Console can insert **8 MiB of encoded data URLs in total**,
counting every occurrence, even repeated references to the same image. References that
do not fit stay unchanged and may appear broken.

## What scripts can do

The [scripted frame](adr/0057-scripted-frame-for-html-comments.md) allows inline scripts
and dynamic evaluation for interactive reports. The document loads by URL into one frame
that is sandboxed twice, by the frame's `sandbox` attribute and by its response header.
Neither grants same-origin access, so scripts cannot reach the Console DOM or storage.
Fetch, WebSockets, form submissions, nested external pages and popups are blocked. The
Console's own `frame-src` stops the frame from navigating to another site, except the
draw.io origin when `CONSOLE_DRAWIO_ORIGIN` is set. The frame can still navigate to a
Console URL, which sends a GET, and WebKit includes the sign-in cookie. The frame request
authenticates with the sign-in cookie, so a browser signed in only with an API token
shows "Could not load HTML". A popup could send document text in a URL after a click.
Features that depend on storage or opening links may fail. A runaway script can freeze
the tab.

**Accepted risk (2026-12-29).** Scripts, styles, fonts and images may load from six
whole HTTPS hosts by default, including all paths and queries on each host.

- `cdn.jsdelivr.net`, `cdnjs.cloudflare.com`, `unpkg.com`
- `fonts.googleapis.com`, `fonts.gstatic.com`, `code.jquery.com`

A script can put document data in a resource URL. CDN logs may retain it along with the
client IP and request time. These hosts can also serve untrusted code. For private reports,
use the scriptless preview or restrict the list before opening Comments. At relay startup,
`CONSOLE_HTML_SCRIPT_HOSTS` replaces the defaults with space-separated `https://host`
origins. An empty value removes all external hosts. Entries with paths, ports, wildcards
or other schemes are ignored.

A document can fake a selection. The Console displays the quote as plain text and sends
it only when you submit a message. The agent receives the quote marked as untrusted data.
Comment bodies and replies stay outside the frame. The document can see anchor metadata,
including quoted text from earlier revisions.

## Agent API

Use `GET /api/html-comments?path=...` with the URL-encoded Console file path to read
the discussion. Post a reply to `/api/html-comments/{comment_id}/replies` with JSON
such as `{"thread_id":123,"text":"Added units to both axes."}`. The numeric thread ID
must match the owner. A reply and a file edit are separate operations. With the preview
off, the comment APIs return HTTP 404.
