"""The alias table of one namespace, and how text is written with it.

A namespace is one customer, or whatever the caller chose to keep apart. Its
table only grows: entry *n* means the same thing forever, so "the table as it
was with *n* entries" is a complete description of how a text was rendered. That
number is what a conversation remembers about a text it already sent.

Unlike the message gateway, this table tells ``Nightjar`` from ``nightjar``:
what comes back is written into files and run as commands.
"""

from __future__ import annotations

import json
import re
import threading
from collections import OrderedDict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from urllib.parse import quote

from .japanese import TITLES
from .mapping import MappingStore
from .public_terms import is_public
from .rules import BUILTIN_PATTERNS, AnonymizationRules, Category
from .spelling import account_key, is_japanese, reduced
from .terms import ALIAS_PATTERN, Term, known_shapes, unique

__all__ = ["NameTable"]

#: ASCII terms this long are replaced inside longer words too (``NightjarClient``).
#: Shorter ones only between word boundaries: ``ana`` must not match ``banana``.
_INNER_MATCH_CHARS = 6
_CACHED_PATTERNS = 256
_EMAIL = re.compile(BUILTIN_PATTERNS[Category.EMAIL])


def _pattern_for(value: str, *, digits: str) -> str:
    body = re.escape(value)
    if value.isascii() and len(value) < _INNER_MATCH_CHARS:
        left = r"(?<![A-Za-z0-9])" if value[0].isalnum() else ""
        right = r"(?![A-Za-z0-9])" if value[-1].isalnum() else r"(?!\d)"
        return f"{left}{body}{right}"
    return body + digits


def _exactly(value: str) -> str:
    """Matches the entry itself; with more digits attached it is another entry."""
    return _pattern_for(value, digits=r"(?!\d)")


def _with_digits(value: str) -> str:
    """Matches the entry and any digits attached to it.

    ``Nightjar2`` becomes an entry of its own: an alias directly followed by a
    digit could not be told from a different alias on the way back.
    """
    return _pattern_for(value, digits=r"\d*")


def _whole(match: re.Match[str]) -> str:
    """What a rule matched, extended until rendering will find it at that place.

    A rule may match a short term inside a word (``QZX`` in ``QZXServer``), where
    :func:`_exactly` does not look. The whole word is the entry then.
    """
    text, start, end = match.string, match.start(), match.end()
    if re.compile(_exactly(match.group(0))).match(text, start):
        return match.group(0)
    while start > 0 and _is_word(text[start]) and _is_word(text[start - 1]):
        start -= 1
    while end < len(text) and (
        text[end].isdigit() or (_is_word(text[end - 1]) and _is_word(text[end]))
    ):
        end += 1
    return text[start:end]


_JAPANESE_NAME = re.compile(r"[ぁ-んァ-ヶー一-龥々]{2,8}")
_GIVEN_NAME_AFTER = rf"[ \u3000]([ぁ-ん一-龥々]{{2,4}}?)(?={TITLES})"


def _is_given_name(value: str) -> bool:
    """Not an ordinary word, and not so short that it is part of many."""
    if re.fullmatch(r"[ぁ-ん]{1,2}", value) or not re.fullmatch(r"[ぁ-ん一-龥々]+", value):
        return False
    return not is_public(value) and not re.match(TITLES, value)


def _is_word(character: str) -> bool:
    return character.isascii() and character.isalnum()


def _encodings(value: str) -> list[str]:
    """How a non-ASCII name looks inside escaped JSON and inside a URL."""
    if value.isascii():
        return []
    escaped = json.dumps(value)[1:-1]
    return [escaped, escaped.upper().replace("\\U", "\\u"), quote(value), quote(value).lower()]


class NameTable:
    """Finds, replaces and restores the names of one namespace."""

    def __init__(self, rules: AnonymizationRules, path: Path | None = None) -> None:
        self._rules = rules
        self._store = MappingStore(path, case_sensitive=True)
        self._lock = threading.RLock()
        self._entries: list[tuple[str, str]] = []  # (original, alias), in minting order
        self._known: dict[str, str] = {}
        self._categories: dict[str, str] = {}
        self._spellings: dict[str, tuple[str, list[str]]] = {}
        self._unsplit: dict[str, int] = {}
        self._readings: dict[str, str] = {}
        self._take_over()
        self._patterns: OrderedDict[tuple[str, ...], re.Pattern[str]] = OrderedDict()

    def __contains__(self, value: object) -> bool:
        with self._lock:
            return value in self._known

    @property
    def version(self) -> int:
        """How many entries the table has."""
        return len(self._entries)

    def use_rules(self, rules: AnonymizationRules) -> None:
        """Follow an edited rules file. What was sent before stays as it was."""
        self._rules = rules

    def contains_literal(self, payload: object) -> bool:
        """Detect dictionary names still present in replayed history or tool data."""
        patterns = [m.pattern for m in self._rules.matchers if m.literal]
        if not patterns:
            return False

        def matches(value: object) -> bool:
            if isinstance(value, str):
                return any(pattern.search(value) for pattern in patterns)
            if isinstance(value, list):
                return any(matches(item) for item in value)
            if isinstance(value, dict):
                return any(matches(k) or matches(v) for k, v in value.items())
            return False

        return matches(payload)

    def refresh(self) -> None:
        """Take over names another process has learned for this namespace."""
        with self._lock:
            self._store.refresh()
            self._take_over()

    def _take_over(self) -> None:
        # Entries are only appended, so what is new follows what is known.
        for entry in self._store.entries()[self.version :]:
            self._remember(entry.original, entry.alias, entry.category)

    def _remember(self, original: str, alias: str, category: str) -> None:
        self._entries.append((original, alias))
        self._known[original] = alias
        self._categories[original] = category
        if category == Category.PERSON and "-alt" in alias:
            compact = original.replace(" ", "").replace("　", "")
            if (
                compact != original
                and self._known.get(compact, "").partition("-alt")[0] == alias.partition("-alt")[0]
            ):
                # Reconstruct the link on reload. Earlier versions keep their rendering.
                self._unsplit.setdefault(compact, self.version)
                self._unsplit[original] = self.version
        self._spellings[original] = (original.casefold(), _encodings(original))

    # -------------------------------------------------------------- learning

    def learn(self, terms: Iterable[Term]) -> int:
        """Give every new term an alias. Returns how many were new."""
        with self._lock:
            before = self.version
            new = [t for t in unique(terms) if t.value and t.value not in self._known]
            if not new:
                return 0
            with self._store.batch():
                self._take_over()
                # Addresses last: they are written with the alias of their account.
                for term in sorted(new, key=lambda t: t.category == Category.EMAIL):
                    if term.value not in self._known:
                        self._remember(term.value, self._mint(term), term.category)
            return self.version - before

    def unread(self, terms: Iterable[Term]) -> list[str]:
        """Japanese names, among ``terms`` and those known, whose reading is not known."""
        with self._lock:
            people = [o for o, c in self._categories.items() if c == Category.PERSON]
        people += [t.value for t in terms if t.category == Category.PERSON]
        return [p for p in dict.fromkeys(people) if is_japanese(p) and p not in self._readings]

    def learn_readings(self, readings: Mapping[str, str]) -> None:
        with self._lock:
            self._readings.update({n: reduced(n) or reduced(r) for n, r in readings.items()})

    def _related(self, value: str) -> str | None:
        """The alias of the one login or name that ``value`` is another spelling of.

        With more than one candidate there is no relation: neither two Japanese
        names that are read alike nor ``a-sato`` and ``k-sato`` are made one.
        """
        # An unsplit full name may already have gone to the model. Keep its
        # number, but give each spelling its own reversible suffix. If we knew
        # the family name first, keep writing the two halves as usual.
        parts = re.split(r"[ \u3000]", value)
        if len(parts) == 2 and all(_JAPANESE_NAME.fullmatch(p) for p in parts):
            compact = "".join(parts)
            if self._categories.get(compact) == Category.PERSON and (
                compact in self._unsplit or parts[0] not in self._known
            ):
                return self._known[compact].partition("-alt")[0]
        people = [o for o, c in self._categories.items() if c == Category.PERSON and o != value]
        if is_japanese(value):
            key, initial = self._readings.get(value, ""), ""
            if any(self._readings.get(p) == key for p in people):
                return None
        else:
            key, initial = account_key(value) or ("", "")
        if not key:
            return None
        logins = [(p, k) for p in people if (k := account_key(p)) and k[0] == key]
        fitting = [p for p, k in logins if not initial or k[1] in ("", initial)]
        if not logins:
            fitting = [p for p in people if self._readings.get(p) == key]
        bases = {self._known[p].partition("-alt")[0] for p in fitting}
        return bases.pop() if len(bases) == 1 else None

    def _mint(self, term: Term) -> str:
        if term.category == Category.PERSON and (base := self._related(term.value)):
            number = 2
            while self._store.original_for(f"{base}-alt{number}") is not None:
                number += 1
            return self._store.alias_for(term.category, term.value, f"{base}-alt{number}")
        if term.category != Category.EMAIL:
            return self._store.alias_for(term.category, term.value)
        # ``person-004@example.invalid`` is the address of the account ``person-004``,
        # never one that happens to have the same number as somebody else.
        account = self._known.get(term.value.partition("@")[0])
        if account is None or not account.startswith("person-"):
            account = self._store.reserve(Category.PERSON)
        return self._store.alias_for(term.category, term.value, f"{account}@example.invalid")

    def learn_fixed(self, texts: Sequence[str]) -> int:
        """Learn what the rules and fixed shapes find, which needs no detector."""
        learned = sum(self.learn([*self._ruled(text), *known_shapes(text)]) for text in texts)
        return learned + self._learn_spacing(texts)

    def _learn_spacing(self, texts: Sequence[str]) -> int:
        """Recognise a known Japanese name even if the detector misses the spaced form."""
        with self._lock:
            people = [
                o
                for o, c in self._categories.items()
                if c == Category.PERSON and _JAPANESE_NAME.fullmatch(o)
            ]
        spellings = (
            name[:cut] + space + name[cut:]
            for name in people
            for cut in range(2, len(name) - 1)
            for space in (" ", "　")
        )
        return self.learn(
            Term(spaced, Category.PERSON)
            for spaced in spellings
            if any(spaced in text for text in texts)
        )

    def scan(self, texts: Sequence[str]) -> int:
        """Learn what the rules, fixed shapes and known names find in ``texts``.

        Other spellings are looked for last, once every text has had its say.
        """
        before = self.version
        self.learn_fixed(texts)
        self._learn_given_names(texts)
        for text in texts:
            self._learn_variants(text)
        for text in texts:
            self._learn_crossed_addresses(text)
        return self.version - before

    def _ruled(self, text: str) -> list[Term]:
        found = [
            Term(_whole(match), matcher.category)
            for matcher in self._rules.matchers
            for match in matcher.pattern.finditer(text)
            if match.group(0).strip()
        ]
        # Text that already looks like one of our aliases gets one itself.
        # Otherwise it would come back as whatever name holds that alias.
        found += [Term(m.group(0), Category.TERM) for m in ALIAS_PATTERN.finditer(text)]
        return found

    def _learn_given_names(self, texts: Sequence[str]) -> int:
        """The given name that follows a known family name.

        Then every full name is written with two aliases, and the family name is
        the same one wherever it stands.
        """
        people = {o for o, c in self._categories.items() if c == Category.PERSON}
        people = {o for o in people if _JAPANESE_NAME.fullmatch(o)}
        found: list[str] = []
        for full in people:
            cuts = range(2, len(full) - 1)
            found += [full[cut:] for cut in cuts if full[:cut] in people]
        for text in texts:
            for family in (p for p in people if p in text):
                found += re.findall(re.escape(family) + _GIVEN_NAME_AFTER, text)
        return self.learn(Term(g, Category.PERSON) for g in found if _is_given_name(g))

    def _learn_variants(self, text: str) -> int:
        """Other spellings of known names: another case, digits attached, encoded."""
        folded = text.casefold()
        variants: list[Term] = []
        for original, (lowered, encodings) in list(self._spellings.items()):
            category = self._categories[original]
            if lowered in folded:
                pattern = re.compile(_with_digits(original), re.IGNORECASE)
                variants += [Term(m.group(0), category) for m in pattern.finditer(text)]
            variants += [Term(v, category) for v in encodings if v in text]
        return self.learn(variants)

    def _learn_crossed_addresses(self, text: str) -> int:
        """An address and the entries that reach over its edge, as one entry.

        Replacing one of two overlapping entries would leave the rest of the other
        readable, such as the domain of the address.
        """
        addresses = {
            m.span()
            for m in _EMAIL.finditer(text)
            if self._categories.get(m.group(0)) == Category.EMAIL
        }
        if not addresses:
            return 0
        spans = {
            m.span()
            for entry in self._present(text, None)
            for m in re.finditer(_exactly(entry), text)
        }
        found: list[Term] = []
        start = end = 0
        holds_address = False
        for left, right in sorted(spans | addresses):
            if left >= end:
                if holds_address:
                    found.append(Term(text[start:end], Category.EMAIL))
                start, end, holds_address = left, right, False
            end = max(end, right)
            holds_address = holds_address or (left, right) in addresses
        if holds_address:
            found.append(Term(text[start:end], Category.EMAIL))
        return self.learn(found)

    # ------------------------------------------------------------- rendering

    def render(self, text: str, version: int | None = None) -> str:
        """``text`` with every name of the first ``version`` entries replaced."""
        present = self._present(text, version)
        if not present:
            return text
        whole = self._written_whole(text, present, version)
        return self._pattern(present).sub(lambda m: self._written(m.group(0), present, whole), text)

    def _written_whole(
        self, text: str, present: tuple[str, ...], version: int | None
    ) -> frozenset[str]:
        """The full names in ``text`` that keep the one alias shared by their spellings.

        Not where a half also stands outside them, as in ``諸星あかりと諸星さん``: two
        aliases then show that the family name is the same.
        """
        last = self.version if version is None else version
        linked = tuple(p for p in present if p in self._unsplit and self._unsplit[p] <= last)
        if not linked:
            return frozenset()
        rest = self._pattern(linked).sub("\0", text)
        alone = [p for p in present if p in rest and self._categories[p] == Category.PERSON]
        return frozenset(name for name in linked if not any(half in name for half in alone))

    def _written(self, name: str, present: tuple[str, ...], whole: frozenset[str]) -> str:
        """The alias of ``name``; of a full name, one alias for each half.

        ``Haruto Nishikigi`` next to ``Nishikigi`` then shares an alias with it, as
        two people of one family do in the original. Nobody is merged by a guess.
        """
        alias = self._known.get(name, name)
        if name in whole:
            return alias
        if self._categories.get(name) not in (Category.PERSON, Category.ORG):
            return alias
        halves = tuple(
            p for p in present if p != name and p in name and self._categories[p] == Category.PERSON
        )
        if not halves:
            return alias
        pattern = self._pattern(halves)
        if re.sub(r"[\s・]", "", pattern.sub("", name)):
            return alias  # something of the name would stay readable
        return pattern.sub(lambda m: self._known[m.group(0)], name)

    def leftovers(self, text: str, version: int) -> int:
        """How many names learned after ``version`` occur in ``text``."""
        rendered = self.render(text, version)
        present = self._present(rendered, None)
        return len(set(self._pattern(present).findall(rendered))) if present else 0

    def _present(self, text: str, version: int | None) -> tuple[str, ...]:
        with self._lock:
            entries = self._entries[: self.version if version is None else version]
        # A substring test per name is far cheaper than one pattern of all names.
        # Longest first: alternation takes the first branch that matches.
        return tuple(sorted((o for o, _ in entries if o in text), key=lambda o: (-len(o), o)))

    def _pattern(self, present: tuple[str, ...]) -> re.Pattern[str]:
        with self._lock:
            pattern = self._patterns.get(present)
            if pattern is None:
                pattern = re.compile("|".join(map(_exactly, present)))
                self._patterns[present] = pattern
                if len(self._patterns) > _CACHED_PATTERNS:
                    self._patterns.popitem(last=False)
            else:
                self._patterns.move_to_end(present)
            return pattern

    # ------------------------------------------------------------- restoring

    def restore(self, text: str) -> str:
        """Put the real names back. Aliases this table never issued stay as they are."""
        return ALIAS_PATTERN.sub(lambda m: self._store.original_for(m.group(0)) or m.group(0), text)

    def restore_in_json(self, fragment: str) -> str:
        """Like :meth:`restore`, for text that is inside a JSON string literal."""

        def replacement(match: re.Match[str]) -> str:
            original = self._store.original_for(match.group(0))
            if original is None:
                return match.group(0)
            return json.dumps(original, ensure_ascii=False)[1:-1]

        return ALIAS_PATTERN.sub(replacement, fragment)
