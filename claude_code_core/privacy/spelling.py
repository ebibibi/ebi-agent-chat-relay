"""Whether a login and a Japanese name are spellings of one family name.

A reader sees that ``k-fujii`` and ``ふじいさん`` belong together. Two unrelated
aliases take that away, and with it the answer to "what may Fujii open?".

Compared is a reduced form that all romanisations of a reading share: ``Satoh``,
``Satou`` and ``サトウ`` are equal, and so are ``morohoshi`` and ``モロボシ``, because the
voicing inside a compound name differs from family to family.
"""

from __future__ import annotations

import re

__all__ = ["account_key", "is_japanese", "reduced"]

_KANA = (
    "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヰヱヲン"
    "ガギグゲゴザジズゼゾダヂヅデドバビブベボパピプペポヴァィゥェォャュョ"
)
_SOUNDS = (
    "a i u e o ka ki ku ke ko sa si su se so ta ti tu te to na ni nu ne no ha hi hu he ho"
    " ma mi mu me mo ya yu yo ra ri ru re ro wa i e o n"
    " ga gi gu ge go za zi zu ze zo da zi zu de do ba bi bu be bo pa pi pu pe po vu"
    " a i u e o ya yu yo"
)
_SOUND_OF = dict(zip(_KANA, _SOUNDS.split(), strict=True))
_SPELLINGS = (
    *(("tch", "tty"), ("cch", "tty"), ("shi", "si"), ("sh", "sy"), ("chi", "ti"), ("ch", "ty")),
    *(("tsu", "tu"), ("dzu", "zu"), ("ji", "zi"), ("j", "zy"), ("fu", "hu")),
)
_VOICED = str.maketrans("zbpgd", "shhkt")
_JAPANESE = re.compile(r"[ぁ-んァ-ヶー一-龥々]+")
_NOT_A_PERSON = frozenset({"adm", "admin", "svc", "srv", "sa", "ext", "usr", "user", "test"})
_MIN_FAMILY_CHARS = 3


def is_japanese(value: str) -> bool:
    return bool(_JAPANESE.fullmatch(value))


def reduced(spelling: str) -> str:
    """The common form of a name given in kana or in Latin letters, or ``""``."""
    katakana = "".join(chr(ord(c) + 96) if "ぁ" <= c <= "ん" else c for c in spelling)
    text = _latin(katakana) if is_japanese(katakana) else katakana.casefold()
    if not re.fullmatch(r"[a-z]+", text):
        return ""
    for written, common in _SPELLINGS:
        text = text.replace(written, common)
    text = re.sub(r"m(?=[bmp])|n(?=n)", lambda m: "n" if m.group(0) == "m" else "", text)
    text = re.sub(r"o[ou]|oh(?![aiueoy])", "o", text).replace("uu", "u")
    return text[:1] + text[1:].translate(_VOICED)


def _latin(katakana: str) -> str:
    text = ""
    for character in katakana:
        sound = _SOUND_OF.get(character, "")
        if character in "ャュョ" and text.endswith("i"):
            text = text[:-1] + sound
        elif character == "ッ":
            text += "ッ"
        elif character == "ー":
            continue
        elif not sound:
            return ""
        else:
            text += sound
    return re.sub(r"ッ(.)", r"\1\1", text)


def account_key(value: str) -> tuple[str, str] | None:
    """The family name in a login or a Latin name, reduced, and the other initial.

    ``k-fujii``, ``fujii.k`` and ``kenta.fujii`` are the same key.
    """
    parts = [p for p in re.split(r"[._-]", re.sub(r"\d+$", "", value.casefold())) if p]
    parts = [p for p in parts if p not in _NOT_A_PERSON]
    if not 1 <= len(parts) <= 2:
        return None
    family = parts[-1] if len(parts[-1]) >= _MIN_FAMILY_CHARS else parts[0]
    others = [p for p in parts if p is not family]
    key = reduced(family)
    if len(family) < _MIN_FAMILY_CHARS or not key:
        return None
    return key, others[0][0] if others else ""
