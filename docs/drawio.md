# Edit draw.io diagrams in the Console

Run a trusted, self-hosted draw.io editor on a separate origin reachable by your browser.
For example, on a development machine:

```sh
docker run -d --restart unless-stopped --name drawio -p 127.0.0.1:8498:8080 jgraph/drawio
```

Set `CONSOLE_DRAWIO_ORIGIN` on the Console server to the origin only, for example
`https://diagrams.example.org` or `http://127.0.0.1:8498` for local testing. Restart
the Console, then enable **Development preview → draw.io diagrams**. No origin
means no switch. An origin with a path, or `http://` on a host other than
`localhost` or `127.0.0.1`, is ignored as if it were not set.

The editor, thumbnails and transitions use draw.io's dark theme to match the
Console. The editor receives diagram XML, including for thumbnails.
Only use an editor you trust. Do not share Console authentication cookies with it.

Open a delivered .drawio file in a conversation or its deliverables, or follow a
`/#note/folder/example.drawio` vault link. A request made from a vault link goes to the
thread that is open behind it. The editor's Save button updates the
delivered copy or the existing visible vault file, up to 2 MB. A Discord CDN file
is immutable. Choose **Edit a copy** to import one into Console storage. That
browser remembers the copy. Download the original separately if needed.

From a thread, choose a shape by label and ID or the entire diagram and send
an instruction. The chosen shape stays selected after a save or an update. If it is
gone, the target becomes the whole diagram and the header says so. Ctrl/Cmd+Enter sends and Enter
adds a line. This is a normal thread reply. The agent needs write access to
the same file. The viewer polls every 2.5 seconds and animates matching SVG
cell IDs on the exported page. Unmatched shapes fade in or out. Grouped shapes,
edge routing and changes to the export crop can make motion approximate.
Reduced motion skips the transition. If someone else saved while you were
editing, local edits stay in the editor. Copy your changes before reopening.

Sending opens the thread to the right of the diagram (over it on a screen 900 px wide or
narrower), so you can read the answer and reply without closing the editor. **Thread** in the
header folds it away and back. It is the Console's own thread pane, and it returns to its place
when you close the diagram. A popped-out thread window shows only its own thread there.

## Shape libraries shown on first open

The Console does not choose shape libraries; configure the editor container.
Mount a folder with a configuration file and any custom libraries into the
webapp, then point `DRAWIO_CONFIG_FILE` at the file:

```sh
docker run -d --restart unless-stopped --name drawio -p 127.0.0.1:8498:8080 \
  -v /srv/drawio-libs:/usr/local/tomcat/webapps/draw/custom:ro \
  -e DRAWIO_CONFIG_FILE=/usr/local/tomcat/webapps/draw/custom/config.json \
  jgraph/drawio
```

```json
{
  "version": "1",
  "defaultLibraries": "general;aws4;azure2;office;dynamics365;my-icons",
  "libraries": [{"title": {"main": "My icons"}, "entries": [{"id": "my-icons",
    "title": {"main": "My icons"},
    "libs": [{"title": {"main": "My icons"}, "expand": true,
              "url": "https://diagrams.example.org/custom/my-icons.xml"}]}]}]
}
```

Use absolute library URLs: a relative URL is fetched through the editor's
`/proxy` and fails. The editor prefetches configured URL libraries on every
open, so keep large ones out of the configuration and open them from
File > Open Library from > URL. Change `version` when you change the defaults,
or browsers keep the libraries they saved earlier. Nothing here adds outside
requests: built-in libraries ship with the image and custom ones come from the
editor's own origin.
