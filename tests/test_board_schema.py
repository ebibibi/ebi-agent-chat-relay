"""What a board may hold (ADR-0048): checked and copied, so only known shapes reach a browser."""

from __future__ import annotations

from typing import Any

import pytest

from claude_discord.database import board_schema as bs


def board(*widgets: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"schema": 1, "sections": [{"id": "main", "widgets": list(widgets)}], **extra}


def tree(*nodes: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"type": "tree", "nodes": list(nodes), **extra}


def first(checked: bs.CheckedBoard) -> dict[str, Any]:
    return checked.body["sections"][0]["widgets"][0]


def refused(body: Any) -> str:
    with pytest.raises(bs.BoardError) as error:
        bs.check_board(body)
    return str(error.value)


def test_a_small_board_gets_its_defaults() -> None:
    checked = bs.check_board(board({"type": "stat", "label": "Sales", "value": 3}))

    assert checked.body["state"] == "ready"
    assert checked.warnings == ()
    assert first(checked) == {"type": "stat", "id": "w0", "label": "Sales", "value": "3"}


def test_every_data_widget_and_cell_is_kept() -> None:
    node = {
        "id": "p:work",
        "title": "Work",
        "icon": "🧭",
        "tone": "good",
        "sub": "next: ship",
        "keep": True,
        "open": True,
        "facets": {"state": "active"},
        "cells": [
            {"type": "chip", "text": "2 waiting", "tone": "attention", "detail": "why"},
            {"type": "chip", "text": "note", "url": "/#note/a/b.md"},
            {"type": "stat", "label": "Sales", "value": "1", "target": "10"},
            {"type": "bar", "done": 2, "total": 5, "hint": "milestones"},
            {"type": "tally", "items": [{"icon": "💤", "count": 2, "label": "paused"}]},
        ],
        "detail": [{"id": "why", "title": "Why", "widgets": [{"type": "text", "text": "**b**"}]}],
        "children": [{"id": "f:a/日本語 b", "title": "Child"}],
    }
    body = board(
        tree(node, layout="cards", title="Goals", empty="none"),
        {"type": "links", "items": [{"label": "Docs", "url": "https://example.com/a?b=1"}]},
        {"type": "stat", "label": "Rate", "value": "62%", "bar": {"done": 62, "total": 100}},
        facets=[{"id": "state", "label": "State", "values": [{"id": "active", "label": "On"}]}],
        count=4,
    )
    checked = bs.check_board(body)

    kept = first(checked)["nodes"][0]
    assert kept["cells"] == node["cells"]
    assert kept["children"] == node["children"]
    assert kept["detail"][0]["widgets"][0] == {"type": "text", "id": "w0", "text": "**b**"}
    assert checked.count == 4
    # Checking what was checked changes nothing.
    assert bs.check_board(checked.body).body == checked.body


def test_an_unknown_widget_is_marked_and_its_content_dropped() -> None:
    checked = bs.check_board(board({"type": "hologram", "secret": "<script>"}))

    assert first(checked) == {"type": "hologram", "id": "w0", "unsupported": True}
    assert "hologram" in checked.warnings[0]
    assert bs.check_board(checked.body).body == checked.body


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "data:text/html,x",
        "//example.com",
        "/console/api/items",
        "https://",
        "https://example.com/a b",
        "https://example.com/\njavascript:x",
        "/#",
        "ftp://example.com",
        " ",
    ],
)
def test_a_link_is_http_or_a_console_link(url: str) -> None:
    assert "url" in refused(board({"type": "links", "items": [{"label": "x", "url": url}]}))


@pytest.mark.parametrize("url", ["#focus/abc", "/#focus/abc", "/#page/sales/p:a"])
def test_console_links_are_kept_in_one_form(url: str) -> None:
    checked = bs.check_board(board({"type": "links", "items": [{"label": "x", "url": url}]}))
    assert first(checked)["items"][0]["url"] == "/" + url.lstrip("/")


@pytest.mark.parametrize(
    ("body", "says"),
    [
        ([], "JSON object"),
        ({"sections": []}, "schema"),
        ({"schema": 2, "sections": []}, "schema"),
        ({"schema": True, "sections": []}, "schema"),
        ({"schema": 1, "sections": {}}, "sections must be a list"),
        (board(state="busy"), "state"),
        (board(extra=1), "unknown fields: extra"),
        (board(count=-1), "count"),
        (board({"type": "stat", "label": "x", "value": float("nan")}), "value"),
        (board({"type": "stat", "label": "x", "value": True}), "value"),
        (board({"type": "stat", "label": "x", "value": "1", "tone": "pink"}), "tone"),
        (board({"type": ["stat"]}), "type"),
        (board({"type": "text", "text": "x" * 10_001}), "at most 10000"),
        (board({"type": "text", "id": "a", "text": "x"}, {"type": "text", "id": "a"}), "'a'"),
        (board(tree({"id": "a", "title": "A"}, {"id": "a", "title": "B"})), "'a'"),
        (board(tree({"id": "a"})), "title is required"),
        (board(tree({"id": "a\n", "title": "A"})), "id"),
        (board(tree({"id": "a", "title": "A", "facets": {"state": "x"}})), "state"),
        (board(tree({"id": "a", "title": "A", "cells": [{"type": "chip"}]})), "text is required"),
        (
            board(tree({"id": "a", "title": "A", "cells": [{"type": "bar", "done": 3}]})),
            "total",
        ),
        (
            board(
                tree(
                    {
                        "id": "a",
                        "title": "A",
                        "cells": [{"type": "chip", "text": "x", "detail": "no"}],
                    }
                )
            ),
            "detail",
        ),
        (board(tree(layout="grid")), "layout"),
    ],
)
def test_a_wrong_board_says_what_to_fix(body: Any, says: str) -> None:
    assert says in refused(body)


def test_the_error_names_the_place() -> None:
    message = refused(board(tree({"id": "a", "title": "A", "children": [{"id": "b"}]})))
    assert message.startswith("sections[0].widgets[0].nodes[0].children[0]")


def test_node_ids_are_unique_inside_details_too() -> None:
    inner = tree({"id": "a", "title": "again"})
    node = {"id": "a", "title": "A", "detail": [{"id": "d", "widgets": [inner]}]}
    assert "'a'" in refused(board(tree(node)))


def test_size_limits() -> None:
    many = [{"id": str(n), "title": "x"} for n in range(bs.MAX_NODES + 1)]
    assert str(bs.MAX_NODES) in refused(board(tree(*many)))

    deep: dict[str, Any] = {"id": "leaf", "title": "x"}
    for level in range(bs.MAX_DEPTH):
        deep = {"id": str(level), "title": "x", "children": [deep]}
    assert "deep" in refused(board(tree(deep)))

    big = [{"id": str(n), "title": "x" * 200, "sub": "y" * 500, "cells": []} for n in range(1500)]
    assert "bytes" in refused(board(tree(*big)))


def test_a_real_sized_board_fits() -> None:
    nodes = [
        {
            "id": f"p:{top}",
            "title": f"Goal {top}",
            "children": [
                {
                    "id": f"f:{top}/{n}",
                    "title": f"Project {n}",
                    "sub": "next step " * 6,
                    "cells": [{"type": "bar", "done": 1, "total": 4}],
                }
                for n in range(100)
            ],
        }
        for top in range(9)
    ]
    assert bs.check_board(board(tree(*nodes, layout="cards"))).warnings == ()


def test_the_input_is_not_changed() -> None:
    body = board({"type": "links", "items": [{"label": "x", "url": "#focus/a"}]})
    bs.check_board(body)
    assert body["sections"][0]["widgets"][0]["items"][0]["url"] == "#focus/a"


def test_facet_defaults_must_be_values_of_the_facet() -> None:
    facet = {"id": "s", "label": "S", "values": [{"id": "a", "label": "A"}], "default": ["b"]}
    assert "default" in refused(board(facets=[facet]))


@pytest.mark.parametrize("ids", [[], ["none"], ["g12345678", "g12345679"], [42]])
def test_goal_choices_require_one_valid_id_per_label(ids):
    with pytest.raises(bs.BoardError, match="invalid goal choices"):
        bs.form_field(
            dict(id="target", type="choice", label="Goal", options=["Launch"], goal_ids=ids)
        )
