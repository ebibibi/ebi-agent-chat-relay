"""From what a detector or a pattern reports to the terms the table replaces.

A detector returns raw spans: too long, too short, a public product name, or a
full name when the next sentence uses only the family name. This module decides
which literal strings become entries in the mapping table. It never rewrites
text, and it calls no model.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from .public_terms import is_public
from .rules import BUILTIN_PATTERNS, Category

__all__ = ["ALIAS_PATTERN", "Term", "known_shapes", "refine"]

MIN_CHARS = 2
MIN_ASCII_CHARS = 3
MAX_CHARS = 60

#: Everything the mapping table can hand out, as it appears in text.
ALIAS_PATTERN = re.compile(
    r"person-\d{3,}@example\.invalid"
    r"|example-\d{3,}\.invalid"
    # Not ``host-203`` when an address alias follows ``host-``.
    r"|(?:org|person|host|project|term|ipv4)-(?!(?:203\.0\.113|198\.51\.100|192\.0\.2)\.\d)\d{3,}"
    r"|(?:203\.0\.113|198\.51\.100|192\.0\.2)\.\d{1,3}(?!\d)",
    re.IGNORECASE,
)

_CATEGORIES = frozenset(
    {
        Category.ORG,
        Category.PERSON,
        Category.HOST,
        Category.DOMAIN,
        Category.EMAIL,
        Category.IPV4,
        Category.PROJECT,
        Category.TERM,
    }
)

# Quotes, slashes and control characters end a term: they are escaped differently
# in every place a term is written to, and none belongs to a name.
_BREAKS = re.compile(r"[\\/\"'`<>{}\[\]|;=*\x00-\x1f\u3000「」『』【】]+")
# What surrounds names in logs and listings. It separates; it never swallows what
# follows, because that may be the name.
_BETWEEN_COLUMNS = re.compile(
    r"(?<![A-Za-z0-9])[\d-]{2,}T\d[\d:.]*Z?(?![A-Za-z0-9])"  # a time stamp, or part of one
    r"|(?:^|(?<=\s))[dlrwxsStT-]*-[dlrwxsStT-]*[.+@]?\s+\d+\s+"  # mode and link count
    r"|\s+\d+\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}\s+[\d:]{4,5}\s*"
)
_COMPANY_FORM = re.compile(
    r"^(?:株式会社|有限会社|合同会社|一般社団法人|\(株\)|（株）|㈱)\s*"
    r"|\s*(?:株式会社|有限会社|合同会社|\(株\)|（株）|㈱|御中|"
    r",?\s*(?:Inc|Ltd|LLC|Corp|Corporation|Co|K\.?K|GmbH|PLC)\.?)$",
    re.IGNORECASE,
)
_HONORIFIC = re.compile(r"\s*(?:さん|さま|様|氏|君|くん|先生|部長|課長|係長|主任|社長)$")
_HONORIFIC_AFTER = r"\s?(?:さん|さま|様|氏|君|くん|先生|部長|課長|係長|主任|社長)"
_FILE_NAME = re.compile(
    r"\.(?:py|js|ts|tsx|jsx|md|json|jsonl|ya?ml|toml|txt|csv|sh|ps1|html?|css|sql|log|lock|cfg|ini"
    r"|png|jpe?g|svg|pdf|docx|xlsx|pptx|vsdx|zip|gz)$",
    re.IGNORECASE,
)
_NOT_A_NAME = re.compile(
    r"[\W\d_]+"  # digits and punctuation only: dates, counts, versions
    r"|(?:0x[0-9a-f]+|[0-9a-f]{7,})(?:-[0-9a-f]{4,})*"  # hashes and identifiers
    r"|\$\{?\w+\}?|%\w+%?|--?[a-z][a-z-]*"  # variables and options
    r"|(?-i:[dl-]?(?:[r-][w-][xsStT-]){1,3}r?)",  # file modes
    re.IGNORECASE,
)
_WORD = re.compile(r"[A-Za-z0-9]")
_CLAUSE = re.compile(r"[一-龥ァ-ヶぁ-ん][はがをも][一-龥ァ-ヶぁ-ん]")
_LONGEST_JAPANESE_NAME = 14
_IDENTIFIER = re.compile(r"_?[a-zA-Z0-9]+(?:_[a-zA-Z0-9]+){2,}|_[a-zA-Z0-9]+")
_ALIAS_WORDS = frozenset({"org", "person", "host", "project", "term", "example", "invalid", "ipv4"})
_PUBLIC_MAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "outlook.com",
        "outlook.jp",
        "hotmail.com",
        "live.com",
        "yahoo.com",
        "yahoo.co.jp",
        "icloud.com",
        "users.noreply.github.com",
        "anthropic.com",
        "example.com",
        "example.org",
        "example.net",
    }
)
_GENERIC_LABELS = frozenset(
    {"mail", "corp", "local", "intra", "internal", "prod", "test", "example", "onmicrosoft"}
)
_LOCAL_ACCOUNTS = frozenset(
    {"public", "shared", "default", "root", "runner", "ubuntu", "ec2-user", "administrator"}
)


@dataclass(frozen=True)
class Term:
    """A literal string to hide, and the category its alias comes from."""

    value: str
    category: str


def _category(raw: str) -> str:
    return raw if raw in _CATEGORIES else Category.TERM


def refine(value: str, category: str, context: str) -> Iterator[Term]:
    """The terms to hide for one reported span found in ``context``.

    Yields the span itself and the shorter forms people use for the same thing:
    a company without its legal form, each half of a full name, the domain of an
    address. Yields nothing for a public name.
    """
    category = _category(category)
    parts = [p for column in _BETWEEN_COLUMNS.split(value) for p in _BREAKS.split(column)]
    for part in parts:
        whole = _whole_words(part.strip().strip(".,:()（）、。・@#"), context)
        for form in _forms(_without_sentence(whole), category):
            if _acceptable(form) and form.value in context:
                yield form
            elif form.category == Category.PERSON and len(form.value) == 1:
                yield from _single_character_name(form.value, context)


def _whole_words(value: str, context: str) -> str:
    """``value`` extended to the word it was cut from (``uto`` in ``Haruto``).

    Tokenizers cut words, and a fragment as a term would match inside others.
    """
    if not value:
        return value
    pattern = re.escape(value)
    if _WORD.match(value[0]):
        pattern = r"[A-Za-z0-9]*" + pattern
    if _WORD.match(value[-1]):
        pattern += r"[A-Za-z0-9]*"
    spans = [match.group(0) for match in re.finditer(pattern, context)]
    return value if not spans or value in spans else spans[0]


def _without_sentence(value: str) -> str:
    """Drop the Japanese sentence a span ran into: ``Nightjarで`` is ``Nightjar``."""
    match = re.match(r"([A-Za-z0-9ァ-ヶー_-]{2,})[はがをにでもとの](?:$|(?=.{6,}))", value)
    if match:
        return match.group(1)
    match = re.fullmatch(r"(.+[A-Za-z0-9一-龥ァ-ヶー])[はがをにでもとの]", value)
    if match and len(match.group(1)) > 2:
        return match.group(1)
    if len(value) > _LONGEST_JAPANESE_NAME and _CLAUSE.search(value):
        return ""
    return value


def _forms(value: str, category: str) -> Iterator[Term]:
    if not value:
        return
    yield Term(value, category)
    if category == Category.EMAIL or re.fullmatch(BUILTIN_PATTERNS[Category.EMAIL], value):
        local, _, domain = value.partition("@")
        yield Term(local, Category.PERSON)
        yield from _domain_forms(domain)
        return
    if category in (Category.DOMAIN, Category.HOST) and "." in value:
        yield from _domain_forms(value)
    bare = _HONORIFIC.sub("", _COMPANY_FORM.sub("", value)).strip()
    if bare != value:
        yield Term(bare, category)
    if category == Category.PERSON and re.search(r"\s", bare):
        for half in bare.split():
            yield Term(half.strip(".,"), category)


def _domain_forms(domain: str) -> Iterator[Term]:
    folded = domain.casefold().strip(".")
    if not folded or folded in _PUBLIC_MAIL_DOMAINS:
        return
    yield Term(domain, Category.DOMAIN)
    for label in domain.split(".")[:-1]:
        if len(label) >= 4 and label.casefold() not in _GENERIC_LABELS:
            yield Term(label, Category.DOMAIN)


def _acceptable(term: Term) -> bool:
    value = term.value
    if not MIN_CHARS <= len(value) <= MAX_CHARS:
        return False
    if value.isascii() and len(value) < MIN_ASCII_CHARS:
        return False
    if value.casefold() in _ALIAS_WORDS or ALIAS_PATTERN.search(value):
        return False
    if _IDENTIFIER.fullmatch(value) and term.category in (Category.DOMAIN, Category.PROJECT):
        return False  # a variable or function name, the detector's usual mistake
    if _FILE_NAME.search(value) or _NOT_A_NAME.fullmatch(value):
        # An address is digits and punctuation too, and is reported by a pattern.
        return bool(re.fullmatch(BUILTIN_PATTERNS[Category.IPV4], value))
    return not is_public(value)


def _single_character_name(value: str, context: str) -> Iterator[Term]:
    """A one-character family name is hidden together with the title that follows it.

    On its own it is also an ordinary word, and replacing every occurrence would
    make the text unreadable.
    """
    if value.isascii():
        return
    for match in re.finditer(re.escape(value) + _HONORIFIC_AFTER, context):
        yield Term(match.group(0), Category.PERSON)


# --------------------------------------------------------------- fixed shapes

_ADDRESS = re.compile(BUILTIN_PATTERNS[Category.IPV4])
_EMAIL = re.compile(BUILTIN_PATTERNS[Category.EMAIL])
# Loopback, masks, the cloud metadata address and public resolvers.
_LOCAL_ADDRESS = re.compile(
    r"127\.|255\.|(?:0\.0\.0\.0|169\.254\.169\.254|1\.1\.1\.1|8\.8\.[48]\.[48])$"
)
_SHAPES: tuple[tuple[re.Pattern[str], str], ...] = (
    # A tenant, an internal zone, and the resource names in cloud endpoints.
    (re.compile(r"\b([a-z0-9-]{3,})(?:\.mail)?\.onmicrosoft\.com\b", re.I), Category.DOMAIN),
    (re.compile(r"\b([a-z0-9-]{3,})(?:-my)?\.sharepoint\.com\b", re.I), Category.DOMAIN),
    (
        re.compile(r"\b((?:[a-z0-9-]+\.)+(?:local|lan|corp|internal|intra|example))\b", re.I),
        Category.DOMAIN,
    ),
    (
        re.compile(
            r"\b([a-z0-9-]{3,})\.(?:vault\.azure\.net|azurewebsites\.net|database\.windows\.net"
            r"|(?:blob|file|queue|table|dfs)\.core\.windows\.net|azurecr\.io)\b",
            re.I,
        ),
        Category.HOST,
    ),
    # hkfs01, tk-web-02, SalesDC1201: a role and a number after a prefix.
    (
        re.compile(
            r"(?<![\w.-])([a-z][a-z0-9-]{0,24}?(?:srv|svr|sv|dc|fs|web|db|sql|jump|vm|fw|sw|nas|vpn"
            r"|ap|app|bastion|gw|rt|mail|node|pc|nb|wks|hv|esx|esxi|ad|dns|ns|print|file|batch|bk"
            r"|prod|stg|dev)-?\d{2,4})(?![\w-])",
            re.I,
        ),
        Category.HOST,
    ),
    # \\server\share, C:\Users\name and /home/name
    (re.compile(r"(?<![\\\w])\\\\{1,3}([A-Za-z0-9][\w.-]{1,62})\\"), Category.HOST),
    (re.compile(r"[\\/](?:Users|home)[\\/]{1,2}([A-Za-z0-9][\w.-]{1,40})"), Category.PERSON),
    # Japanese phone numbers
    (re.compile(r"(?<![\d-])(0\d{1,4}-\d{1,4}-\d{3,4})(?![\d-])"), Category.TERM),
)


def known_shapes(text: str) -> Iterator[Term]:
    """Terms recognisable by form alone: addresses, tenants, share and home paths."""
    for match in _ADDRESS.finditer(text):
        if not _LOCAL_ADDRESS.match(match.group(0)):
            yield Term(match.group(0), Category.IPV4)
    for match in _EMAIL.finditer(text):
        address = match.group(0)
        domain = address.rpartition("@")[2].casefold()
        if domain == "example.invalid" or domain == "anthropic.com":
            continue
        yield Term(address, Category.EMAIL)
        yield from (t for t in refine(address, Category.EMAIL, text) if t.value != address)
    for pattern, category in _SHAPES:
        for match in pattern.finditer(text):
            value = match.group(1)
            if value.casefold() in _LOCAL_ACCOUNTS:
                continue
            if category == Category.TERM:
                yield Term(value, category)
            else:
                yield from refine(value, category, text)


def unique(terms: Iterable[Term]) -> list[Term]:
    """First report of each value wins, in order."""
    seen: dict[str, Term] = {}
    for term in terms:
        seen.setdefault(term.value, term)
    return list(seen.values())
