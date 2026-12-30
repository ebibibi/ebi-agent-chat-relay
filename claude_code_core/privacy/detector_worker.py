"""Process that holds the CPU detection models. Runs in the detector's own venv.

Started by :mod:`.detector` as a plain script, so it may import nothing from this
package. One JSON object per line: ``{"id", "texts"}`` in, ``{"id", "found"}``
out, where ``found[i]`` lists ``[value, category]`` pairs that occur in
``texts[i]``. ``{"id", "names"}`` asks how Japanese names are read; ``found[i]``
is then the reading in katakana, or ``""``. It reports and never rewrites, and
writes no text anywhere else.

A text that does not fit a model is split here rather than cut by the model: the
Japanese model silently ignores everything after 512 tokens.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Callable, Iterator

Found = list[tuple[str, str]]

TOKEN_LIMIT = 500
SPLIT_OVERLAP = 60
THRESHOLD = 0.3

GENERAL_LABELS = {
    "person name": ("person's surname, given name or nickname", "person"),
    "company or organization": ("company, bank, shop, hotel or organization name", "org"),
    "project or system code name": ("internal project or system code name", "project"),
    "hostname or device name": ("server, PC, firewall or node name", "host"),
    "username or account": ("login, admin or service account", "person"),
    "domain name": ("internet or AD domain, tenant name", "domain"),
    "cloud resource name": ("storage, key vault or resource group name", "host"),
}
JAPANESE_LABELS = {
    "PERSON": "person",
    "USERNAME": "person",
    "ORGANIZATION": "org",
    "EMAIL": "email",
    "URL_PERSONAL": "domain",
}


def pieces(text: str, fits: Callable[[str], bool]) -> Iterator[str]:
    """``text`` cut into overlapping halves until every piece fits."""
    if fits(text) or len(text) <= SPLIT_OVERLAP * 2:
        yield text
        return
    middle = len(text) // 2
    yield from pieces(text[: middle + SPLIT_OVERLAP // 2], fits)
    yield from pieces(text[middle - SPLIT_OVERLAP // 2 :], fits)


_LINE_NUMBER = re.compile(r"^\s*\d+[\t:→]\s*")
_JAPANESE = re.compile(r"[ぁ-んァ-ヶ一-龥]")


def japanese_lines(text: str) -> list[str]:
    """The lines of ``text`` to read once more, each on its own.

    What the Japanese model finds in a line depends on the lines around it and on
    line numbers, as in the output of a file reader. Alone, a line is always read
    the same way, so a name is not found in one request and sent in the next.
    """
    lines = (_LINE_NUMBER.sub("", line).strip() for line in text.split("\n"))
    return [line for line in dict.fromkeys(lines) if line != text and _JAPANESE.search(line)]


def as_written(word: str, text: str) -> str | None:
    """The span of ``text`` a tokenizer's ``word`` came from.

    The Japanese tokenizer returns words without their spacing, and ``[UNK]``
    for a character it does not know, which is common in names.
    """
    compact = re.sub(r"\s|##", "", word)
    if not compact.replace("[UNK]", ""):
        return None
    if compact in text:
        return compact
    parts = [
        r"\S{1,8}?" if part == "[UNK]" else r"\s*".join(map(re.escape, part))
        for part in re.split(r"(\[UNK\])", compact)
        if part
    ]
    match = re.search(r"\s*".join(parts), text)
    return match.group(0) if match else None


def load(general_dir: str, japanese_dir: str, threads: int) -> Callable[[list[str]], list[Found]]:
    import torch  # pyright: ignore[reportMissingImports]

    torch.set_num_threads(threads)
    from gliner2 import GLiNER2  # pyright: ignore[reportMissingImports]
    from transformers import AutoTokenizer, pipeline  # pyright: ignore[reportMissingImports]

    general = GLiNER2.from_pretrained(general_dir)
    tokenizer = AutoTokenizer.from_pretrained(japanese_dir)
    japanese = pipeline(
        "token-classification",
        model=japanese_dir,
        tokenizer=tokenizer,
        aggregation_strategy="simple",
        device=-1,
    )
    labels = {name: description for name, (description, _) in GENERAL_LABELS.items()}

    def fits(text: str) -> bool:
        return len(tokenizer.tokenize(text)) <= TOKEN_LIMIT

    def general_names(text: str) -> Iterator[tuple[str, str]]:
        entities = general.extract_entities(text, labels, threshold=THRESHOLD)["entities"]
        for label, values in entities.items():
            for value in values:
                yield (value if isinstance(value, str) else value["text"]), GENERAL_LABELS[label][1]

    def japanese_names(text: str) -> Iterator[tuple[str, str]]:
        for entity in japanese(text):
            value = as_written(entity["word"], text)
            if value:
                yield value, JAPANESE_LABELS.get(entity["entity_group"], "term")

    def detect(texts: list[str]) -> list[Found]:
        found: list[Found] = []
        with torch.inference_mode():
            for text in texts:
                names: dict[tuple[str, str], None] = {}
                for piece in pieces(text, fits):
                    names.update(dict.fromkeys(general_names(piece)))
                    names.update(dict.fromkeys(japanese_names(piece)))
                for line in japanese_lines(text):
                    for piece in pieces(line, fits):
                        names.update(dict.fromkeys(japanese_names(piece)))
                found.append(list(names))
        return found

    detect(["準備 ready"])
    return detect


def reader() -> Callable[[str], str]:
    import fugashi  # pyright: ignore[reportMissingImports]

    tagger = fugashi.Tagger()

    def reading(name: str) -> str:
        kana = [str(getattr(word.feature, "kana", None) or "*") for word in tagger(name)]
        return "" if "*" in kana else "".join(kana)

    return reading


def main(argv: list[str]) -> int:
    # Libraries print to stdout; keep the protocol on a private copy of it.
    protocol = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)

    def answer(message: dict) -> None:
        protocol.write(json.dumps(message, ensure_ascii=False) + "\n")
        protocol.flush()

    try:
        detect = load(argv[0], argv[1], int(argv[2]))
        reading = reader()
    except Exception as exc:  # noqa: BLE001 - reported to the parent, which refuses to send
        answer({"error": f"{type(exc).__name__} while loading the detection models"})
        return 1
    answer({"ready": True})
    for line in sys.stdin:
        request = json.loads(line)
        try:
            if "names" in request:
                found: list = [reading(name) for name in request["names"]]
            else:
                found = detect(request["texts"])
            answer({"id": request["id"], "found": found})
        except Exception as exc:  # noqa: BLE001 - only the type: a message may quote the text
            answer({"id": request["id"], "error": type(exc).__name__})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
