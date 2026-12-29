"""Where a name ends in a Japanese phrase.

Japanese has no spaces, so a detector reports ``鳴瀬さんのメールアドレス`` ("the mail
address of Naruse") as one name. As an entry of its own it would hide who is
meant, and hide nothing where the same name stands in another sentence.

Only words that identify nobody are cut off: titles, particles and the ordinary
words in ``vocabulary/japanese-words.txt``. A rest that is none of these stays part
of a name.
"""

from __future__ import annotations

import re
from pathlib import Path

__all__ = [
    "BEFORE_KNOWN_NAME",
    "TITLES",
    "is_ordinary",
    "names_in",
    "ordinary_words_with",
    "without_title",
]

_WORDS = (
    (Path(__file__).with_name("vocabulary") / "japanese-words.txt")
    .read_text(encoding="utf-8")
    .split()
)
_JAPANESE = re.compile(r"[ぁ-んァ-ヶ一-龥々]")
_MAX_PHRASE = 200

TITLES = (
    r"(?:さん|さま|様|氏|君|くん|ちゃん|先生|殿|御中|部長|次長|課長|係長|主任|室長|所長|店長"
    r"|社長|会長|専務|常務|取締役|代表|マネージャー|リーダー)"
)
_WORD = "(?:" + "|".join(sorted(map(re.escape, _WORDS), key=len, reverse=True)) + ")"
_ONE = "[のはがをにでとへもや、,・:：]"
_TWO = (
    r"(?:から|まで|より|との|には|では|への|での|とは|にも|について|における|による|および|または)"
)
# Particles are also the first and last syllables of names, and a name must not
# lose one. So what is cut depends on the side the name is on:
# - between two ordinary words, anything;
_BETWEEN = rf"(?:{_TWO}|{_ONE}|\s)*"
# - before a name, one particle: ``担当者ははやみ`` keeps ``はやみ``, and ``とは`` could be
#   ``と`` and a name in ``は``;
_BEFORE_NAME = rf"(?:(?:から|まで|より|[とへで])の|から|まで|より|{_ONE})"
# - with the entire name already known, we can also recognise 決裁 (approval).
#   Adding it to _WORDS would cut it even from an unfamiliar name.
BEFORE_KNOWN_NAME = rf"(?:{_WORD}|決裁)({_ONE})"
# - after a name in hiragana, only those that hardly end one: ``やまと報告書`` is kept.
_AFTER_NAME = rf"(?:(?<![ぁ-ん])(?:{_TWO}|{_ONE})|[のはを、,・:：])"
_FOR = r"(?:向け|宛て|宛|側)"
_END = r"(?=$|\s|[（(、,・])"
_WORDS_RUN = rf"{_WORD}{TITLES}?(?:{_BETWEEN}{_WORD}{TITLES}?)*(?:{_BEFORE_NAME}\s*|\s+)?"
# Words so particular to documents and roles that they end or begin a phrase
# without a particle. ``サーバー`` is not one: a company may be called that.
_GLUED = (
    r"(?:担当者名?|承認者|責任者|管理者|報告書|見積書|請求書|契約書|仕様書|設計書|計画書|手順書"
    r"|移行手順書|構成図|議事録|議事メモ|メールアドレス|アカウント名?|サーバー名|電話番号)"
)
_SEAM = re.compile(
    rf"^(?={_WORD}(?:{_BEFORE_NAME}|\s|$)){_WORDS_RUN}"
    rf"|{TITLES}{_FOR}?(?:{_BEFORE_NAME}(?:{_BETWEEN}{_WORDS_RUN})?|{_END})"
    rf"|{_FOR}?(?:{_AFTER_NAME}|\s+){_WORDS_RUN}"
    rf"|{_FOR}(?:{_BEFORE_NAME}|{_END})"
    rf"|_?{_GLUED}$"
)
_ORDINARY = re.compile(rf"(?:{_WORD}|[部課]長)(?:{_BETWEEN}(?:{_WORD}|{TITLES}))*{_ONE}?")
_TITLE_AT_END = re.compile(rf"\s*{TITLES}$")


def names_in(phrase: str) -> list[str]:
    """The parts of a reported ``phrase`` that are not ordinary words around a name."""
    if not _JAPANESE.search(phrase) or len(phrase) > _MAX_PHRASE:
        return [phrase]
    parts: list[str] = []
    start = 0
    for seam in _SEAM.finditer(phrase):
        before = phrase[start : seam.start()]
        if len(before.strip()) == 1:
            # ``林さん``: one character is too little to look for on its own.
            continue
        parts.append(before)
        start = seam.end()
    parts.append(phrase[start:])
    return [part.strip() for part in parts if part.strip()]


def is_ordinary(value: str) -> bool:
    """Whether ``value`` consists of ordinary words only (``情シス課長``)."""
    return bool(_ORDINARY.fullmatch(value))


def ordinary_words_with(piece: str) -> list[str]:
    """The longer ordinary words that contain ``piece`` (``シス`` in ``情シス``)."""
    return [word for word in _WORDS if piece in word and piece != word]


def without_title(value: str) -> str:
    """``value`` without the title at its end, if a name of two characters is left."""
    bare = _TITLE_AT_END.sub("", value).strip()
    return bare if len(bare) > 1 else value
