from datetime import date

import pytest

from claude_discord.console import goal_monthly as gm


def test_monthly(tmp_path, monkeypatch):
    monkeypatch.setenv(gm.ENV, str(tmp_path / "data.db"))
    p = dict(goal="a", metric="Sales", unit="JPY", sources=["A", "B"], target=100)
    record = dict(source="A", through="2020-10-10", observed="2020-10-11", value=40)
    gm.register(p, [record, record])
    gm.register(p, [dict(record, value=1, observed="2020-10-10")])

    def view():
        return gm.read(lambda ja, en: en, date(2020, 10, 11))["a"]

    w = view()
    assert w["value"] == "40 JPY (partial)" and "B" in w["hint"] and "change" not in w
    gm.register(p, [dict(record, source="B", value=0)])
    assert "60" in view()["change"]
    assert view()["history"][-1]["parts"] == [40, 0]
    for bad in [dict(record, value=-2), dict(record, source="C"), dict(record, through="bad")]:
        with pytest.raises(ValueError):
            gm.register(p, [bad])
    with pytest.raises(ValueError):
        gm.register(dict(p, unit="USD"), [record])


def test_workspace_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = gm.workspace_db(tmp_path / "one")
    path.parent.mkdir()
    monkeypatch.setenv(gm.ENV, str(path))
    gm.register(dict(goal="g", metric="Hours", unit="h", sources=["A"]), [])
    monkeypatch.delenv(gm.ENV)
    assert gm.read(lambda a, b: b, root=tmp_path / "two") == {}
    assert gm.read(lambda a, b: b, root=tmp_path / "one")["g"]["value"] == "—"
