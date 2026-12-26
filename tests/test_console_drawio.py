"""Draw.io is opt-in and only edits existing authorized diagrams."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.work_repo import WorkItemRepository
from tests.console_http import console_api, console_http
from tests.panel_clients import AUTH, TOKEN, WRITE

API = "/console/api"
XML = '<mxGraphModel><root><mxCell id="0"/></root></mxGraphModel>'


@pytest.mark.parametrize(
    "origin",
    ["", "https://host; script-src *", "https://user@host", "https://host/path", "http://remote"],
)
async def test_no_editor(monkeypatch, origin):
    from claude_discord.console.drawio import editor_origin

    monkeypatch.setenv("CONSOLE_DRAWIO_ORIGIN", origin)
    assert not editor_origin()


async def test_off_without_editor(tmp_path, monkeypatch):
    monkeypatch.delenv("CONSOLE_DRAWIO_ORIGIN", raising=False)
    work = WorkItemRepository(str(tmp_path / "db"))
    await work.init_db()
    server = ConsoleServer(
        console_api(), work, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0
    )
    async with console_http(server) as client:
        res = await client.get(API + "/preview/drawio", headers=AUTH)
        assert res.status == 404
        res = await client.get(API + "/preview/boards", headers=AUTH)
        assert "frame-src 'self';" in res.headers["Content-Security-Policy"]
        res = await client.get(API + "/drawio", params={"path": "a.drawio"}, headers=AUTH)
        assert res.status == 404


async def test_diagram(tmp_path, monkeypatch):
    monkeypatch.setenv("CONSOLE_DRAWIO_ORIGIN", "https://editor.example:8443")
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    (tmp_path / "02_Contexts").mkdir()
    work = WorkItemRepository(str(tmp_path / "db"))
    await work.init_db()
    api = console_api()
    settings = SimpleNamespace(get=AsyncMock(return_value=None), set=AsyncMock())
    api.components = SimpleNamespace(backend_settings=SimpleNamespace(repo=settings))
    server = ConsoleServer(api, work, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    file = tmp_path / "a.drawio"
    file.write_text(XML)
    (tmp_path / "link.drawio").symlink_to(file)
    url = API + "/drawio"
    async with console_http(server) as client:
        res = await client.get(API + "/preview/drawio", headers=AUTH)
        assert not (await res.json())["enabled"]
        assert (
            "frame-src 'self' https://editor.example:8443;"
            in res.headers["Content-Security-Policy"]
        )
        assert (await client.get(url, headers=AUTH)).status == 404
        settings.get.return_value = "on"
        for path in ["../a.drawio", "link.drawio", "db", "/a.drawio"]:
            assert (await client.get(url, params={"path": path}, headers=AUTH)).status == 404
        res = await client.get(url, params={"path": file.name}, headers=AUTH)
        data = await res.json()
        body = {"path": file.name, "revision": data["revision"], "xml": XML.replace("0", "1")}
        assert (await client.post(url, headers=AUTH, json=body)).status == 403
        assert (await client.post(url, headers=WRITE, json=body)).status == 200
        assert file.read_text() == body["xml"]
        assert (await client.post(url, headers=WRITE, json=body)).status == 409
        for invalid in ["<html/>", "<mxfile>", "<!DOCTYPE x><mxfile/>"]:
            res = await client.post(url, headers=WRITE, json={**body, "xml": invalid})
            assert res.status == 400
        token = "a" * 32
        files = tmp_path / "files"
        folder = files / "42" / token
        folder.mkdir(parents=True)
        server.sessions = SimpleNamespace(frontend=SimpleNamespace(files_dir=files))
        attachment = folder / "test.drawio"
        attachment.write_text(XML)
        ref = f"{API}/files/42/{token}/test.drawio"
        data = await (await client.get(url, params={"path": ref}, headers=AUTH)).json()
        assert data["file"] == str(attachment)
        large = XML.replace("<root>", "<root>" + " " * 70000)
        body = {"path": ref, "revision": data["revision"], "xml": large}
        assert (await client.post(url, headers=WRITE, json=body)).status == 200
        assert attachment.read_text() == large
        attachment.unlink()
        attachment.symlink_to(file)
        assert (await client.get(url, params={"path": ref}, headers=AUTH)).status == 404
