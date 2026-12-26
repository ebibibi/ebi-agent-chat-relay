# Edit draw.io diagrams in the Console

Run a trusted, self-hosted draw.io editor on a separate origin reachable by your browser.
For example, on a development machine:

```sh
docker run -d --restart unless-stopped --name drawio -p 127.0.0.1:8498:8080 jgraph/drawio
```

Set `CONSOLE_DRAWIO_ORIGIN` on the Console server to the origin only, for example
`https://diagrams.example.org` or `http://127.0.0.1:8498` for local testing. Restart
the Console, then enable **Development preview → draw.io diagrams**. No origin
means no switch. The editor receives diagram XML, including for thumbnails.
Only use an editor you trust. Do not share Console authentication cookies with it.

Open a delivered .drawio file in a conversation or its deliverables, or follow a
`/#note/folder/example.drawio` vault link. A request made from a vault link goes to the
thread that is open behind it. The editor's Save button updates the
delivered copy or the existing visible vault file, up to 2 MB. A Discord CDN file
is immutable. Choose **Edit a copy** to import one into Console storage. That
browser remembers the copy. Download the original separately if needed.

From a thread, choose a shape by label and ID or the entire diagram and send
an instruction. The chosen shape stays selected after a save or an update. If it is
gone, the target becomes the whole diagram and the header says so. This is a normal thread reply. The agent needs write access to
the same file. The viewer polls every 2.5 seconds and animates matching SVG
cell IDs on the exported page. Unmatched shapes fade in or out. Grouped shapes,
edge routing and changes to the export crop can make motion approximate.
Reduced motion skips the transition. If someone else saved while you were
editing, local edits stay in the editor. Copy your changes before reopening.
