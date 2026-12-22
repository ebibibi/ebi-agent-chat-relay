"""The DOM's own insertion methods print a ``null`` argument as text; only ``h()`` drops it."""

from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "claude_discord/console/static"
CALL = re.compile(r"\.(?:append|prepend|replaceChildren|before|after|replaceWith)\(")
MAYBE_NULL = re.compile(r"\? null\b|: null\b")


def own_arguments(source: str, start: int) -> str:
    """The text of a call's arguments, without anything inside their own brackets."""
    depth, text = 1, []
    for char in source[start:]:
        depth += (char in "([{") - (char in ")]}")
        if depth == 0:
            break
        if depth == 1:
            text.append(char)
    return "".join(text)


def test_null_never_reaches_the_page_as_text() -> None:
    sample = 'box.append(h("p", {}, a ? b : null),\n  c ? h("i") : null);'
    assert MAYBE_NULL.search(own_arguments(sample, sample.index("(") + 1))
    assert not MAYBE_NULL.search(own_arguments("x.append(h(a ? b : null));", 9))
    found = [
        f"{path.name}:{source.count(chr(10), 0, call.start()) + 1}"
        for path in sorted(STATIC.glob("*.js"))
        if not path.name.startswith("vendor-")
        for source in [path.read_text(encoding="utf-8")]
        for call in CALL.finditer(source)
        if MAYBE_NULL.search(own_arguments(source, call.end()))
    ]
    assert not found, f"pass ...[…].filter(Boolean) instead: {found}"
