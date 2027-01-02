"""Track reviewed English/translation pairs. Run from the repository root."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

LANGUAGES = ("ja", "zh-CN", "zh-TW", "ko", "es", "pt-BR", "fr")
SOURCES = (
    "README.md",
    "CONTRIBUTING.md",
    "docs/goals.md",
    "docs/merge-events.md",
    "docs/guide/getting-started.md",
    "docs/guide/features.md",
    "docs/guide/reference.md",
    "docs/guide/automation.md",
    "docs/guide/architecture.md",
)
MANIFEST = Path("docs/translations.json")
FENCE = re.compile(r"^```[^\n]*\n.*?^```[ \t]*$", re.M | re.S)


def target(lang: str, source: str) -> Path:
    return Path("docs", lang, source.removeprefix("docs/"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf8")) if MANIFEST.exists() else {}


def pending() -> list[tuple[str, str]]:
    entries = load()
    result = []
    for source in SOURCES:
        original = digest(Path(source))
        for lang in LANGUAGES:
            path = target(lang, source)
            if not path.is_file() or entries.get(str(path)) != [original, digest(path)]:
                result.append((lang, source))
    return result


def anchors(path: Path) -> set[str]:
    text = FENCE.sub("", path.read_text(encoding="utf8"))
    result = set(re.findall(r'<a (?:id|name)="([^"]+)"', text))
    for heading in re.findall(r"^#+ +(.+)$", text, re.M):
        slug = re.sub(r"[^\w -]", "", heading.strip().lower()).replace(" ", "-")
        unique = slug
        index = 0
        while unique in result:
            index += 1
            unique = f"{slug}-{index}"
        result.add(unique)
    return result


def technical_content(text: str) -> set[str]:
    tokens = set(re.findall(r"CCDB_[A-Z0-9_]+|/api/[a-z0-9_/-]+", text))
    for image in re.findall(r'!\[.*?\]\(([^)]+)\)|<img [^>]*src="([^"]+)"', text):
        tokens.add(Path(urlsplit(image[0] or image[1]).path).name)
    return tokens


def validate(source: str, path: Path) -> None:
    english = Path(source).read_text(encoding="utf8")
    localized = path.read_text(encoding="utf8")
    if not localized.strip() or localized == english:
        raise ValueError(f"{path}: missing translation")
    if FENCE.findall(english) != FENCE.findall(localized):
        raise ValueError(f"{path}: code examples differ")
    original, translated = (FENCE.sub("", s) for s in (english, localized))
    if re.findall(r"^#+(?= )", original, re.M) != re.findall(r"^#+(?= )", translated, re.M):
        raise ValueError(f"{path}: heading structure differs")
    missing = technical_content(original) - technical_content(translated)
    if missing:
        raise ValueError(f"{path}: missing content {sorted(missing)}")
    for link in re.findall(r"\]\(([^\s)]+)", re.sub(r"`[^`\n]*`", "", translated)):
        parsed = urlsplit(link)
        if parsed.scheme or parsed.netloc or parsed.path.startswith("/"):
            continue
        dest = (path.parent / unquote(parsed.path) if parsed.path else path).resolve()
        if not dest.is_relative_to(Path.cwd()) or not dest.exists():
            raise ValueError(f"{path}: missing target {link}")
        if (
            parsed.fragment
            and dest.suffix == ".md"
            and unquote(parsed.fragment) not in anchors(dest)
        ):
            raise ValueError(f"{path}: missing anchor {link}")


def record(lang: str, source: str, *, reviewed_unchanged: bool = False) -> None:
    path = target(lang, source)
    entries = load()
    validate(source, path)
    pair = [digest(Path(source)), digest(path)]
    old = entries.get(str(path))
    if old and old[0] != pair[0] and old[1] == pair[1] and not reviewed_unchanged:
        raise ValueError(f"{path}: unchanged translation requires explicit review")
    entries[str(path)] = pair
    MANIFEST.write_text(json.dumps(entries, indent=2, sort_keys=True) + "\n", encoding="utf8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("pending")
    commands.add_parser("check")
    stamp = commands.add_parser("record")
    stamp.add_argument("language", choices=LANGUAGES)
    stamp.add_argument("source", choices=SOURCES)
    stamp.add_argument("--reviewed-unchanged", action="store_true")
    args = parser.parse_args()
    if args.action == "record":
        record(args.language, args.source, reviewed_unchanged=args.reviewed_unchanged)
        return 0
    outstanding = pending()
    for lang, source in outstanding:
        print(lang, source)
    if args.action == "check":
        for source in SOURCES:
            for lang in LANGUAGES:
                if (lang, source) not in outstanding:
                    validate(source, target(lang, source))
        return int(bool(outstanding))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
