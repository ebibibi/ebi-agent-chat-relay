"""Names that identify nobody: products, protocols and ordinary words.

A detector trained to find company names reports ``Azure`` and ``GitHub`` too.
Replacing them hides nothing and takes the subject out of the question, so they
are never minted from a detector report. A term in the operator's own rules file
is always replaced, whether or not it is listed here.

``vocabulary/public-names.txt`` is compared case-insensitively. ``vocabulary/common-words.txt``
holds lower-case words found in the prose of at least eight modules of Python's
standard library, and is compared in lower case only: ``Baker`` can be a person,
``baker`` in running text is not. Japanese words are in :mod:`.japanese`.
"""

from __future__ import annotations

import re
from pathlib import Path

from .japanese import is_ordinary

__all__ = ["is_public"]

_DATA = Path(__file__).with_name("vocabulary")
_PUBLIC = frozenset((_DATA / "public-names.txt").read_text(encoding="utf-8").split())
_COMMON = frozenset((_DATA / "common-words.txt").read_text(encoding="utf-8").split())
_SEPARATORS = re.compile(r"[\s/_\-.,:()+&]+")
_VERSION = re.compile(r"[vV]?\d[\d.]*[a-zA-Z]?")


def is_public(value: str) -> bool:
    """Whether ``value`` is a public name, or a phrase made only of public words."""
    stripped = value.strip()
    if stripped.casefold() in _PUBLIC or is_ordinary(stripped):
        return True
    words = [w for w in _SEPARATORS.split(stripped) if w]
    # "Contents of" is a phrase; "Open House" may be a company.
    if any(w in _COMMON for w in words):
        words = [w.casefold() if w.casefold() in _COMMON else w for w in words]
    return bool(words) and all(
        w.casefold() in _PUBLIC or w in _COMMON or _VERSION.fullmatch(w) for w in words
    )
