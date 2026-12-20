"""Images and videos attached to Console page items, kept next to the database.

A generator uploads the file once and lists its URL on an item. Only image and video types
are kept, each recognised by its bytes rather than by what the uploader says, so the type the
Console serves is the type the file really is. Every part of a file URL is untrusted: the slug
is the page's, the token the hex minted here, the name a bare filename, and the resolved path
must stay under the page's directory.

A page keeps one copy per content (#1601): a card's rows often carry the very same video, and an
upload whose bytes (sha256) are already on the page answers the stored file instead of a second
copy, so a phone downloads it once. The index is ``<slug>/.by-sha256/<digest>``, holding
``<token>/<name>``; an entry whose file is gone is ignored and replaced.

Videos may be long: a 20-minute 1080p screen recording is about 1.2 GB. The video limit, the disk
space kept free, and how long a resolved item's videos are kept are read from the environment
(see ``docs/console-pages.md``); every one has a working default.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import re
import shutil
import unicodedata
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote

from .panel_fields import SLUG as _SLUG

#: Where the Console serves a page's files. The slug and token follow; see :func:`file_url`.
FILES_PREFIX = "/console/api/pages"
MAX_IMAGE_BYTES = 10 * 1024 * 1024
_MB = 1024 * 1024
#: The default video limit: a long talk recorded at 1080p with room to spare.
DEFAULT_MAX_VIDEO_BYTES = 4096 * _MB
#: Disk space an upload must leave free, so a large video never fills the disk the database is on.
DEFAULT_MIN_FREE_BYTES = 1024 * _MB
#: Days a resolved item's videos are kept before an upload clears them; 0 keeps them.
DEFAULT_VIDEO_RETAIN_DAYS = 30
ENV_MAX_VIDEO_MB = "CCDB_PAGE_VIDEO_MAX_MB"
ENV_MIN_FREE_MB = "CCDB_PAGE_FILES_MIN_FREE_MB"
ENV_VIDEO_RETAIN_DAYS = "CCDB_PAGE_VIDEO_RETAIN_DAYS"
#: How often a streaming upload looks at the free space again.
_SPACE_CHECK_BYTES = 256 * _MB
MAX_NAME_CHARS = 120
MAX_NAME_BYTES = 200
_HEAD_BYTES = 16
#: Where a page's content index lives (not a token, so never served as a file).
_INDEX = ".by-sha256"
_DIGEST = re.compile(r"[0-9a-f]{64}")

_TOKEN = re.compile(r"[0-9a-f]{32}")
_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')

logger = logging.getLogger(__name__)

#: MIME type -> (kind, extension). The only types a page keeps.
TYPES: dict[str, tuple[str, str]] = {
    "image/png": ("image", "png"),
    "image/jpeg": ("image", "jpg"),
    "image/gif": ("image", "gif"),
    "image/webp": ("image", "webp"),
    "video/mp4": ("video", "mp4"),
    "video/quicktime": ("video", "mov"),
    "video/webm": ("video", "webm"),
}
_EXTENSIONS = {
    "png": "image",
    "jpg": "image",
    "jpeg": "image",
    "gif": "image",
    "webp": "image",
    "mp4": "video",
    "m4v": "video",
    "mov": "video",
    "webm": "video",
}


class PageFileError(ValueError):
    """An upload that is refused; ``status`` is the HTTP status to answer with."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class StoredFile:
    url: str
    name: str
    mime: str
    kind: str
    size: int

    def as_dict(self) -> dict[str, object]:
        return {
            "url": self.url,
            "name": self.name,
            "type": self.mime,
            "kind": self.kind,
            "size": self.size,
        }


def sniff(head: bytes) -> str | None:
    """The MIME type the first bytes of a file prove, or None."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return "image/webp"
    if head[4:8] == b"ftyp":
        return "video/quicktime" if head[8:12] == b"qt  " else "video/mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    return None


def kind_of_name(name: str) -> str:
    """ "image", "video" or "file", judged by a name's extension (for links we never fetch)."""
    base = name.lower().split("?", 1)[0].split("#", 1)[0].rsplit("/", 1)[-1]
    return _EXTENSIONS.get(base.rsplit(".", 1)[-1], "file") if "." in base else "file"


def declared_type(content_type: str) -> str:
    mime = content_type.split(";", 1)[0].strip().lower()
    if mime not in TYPES:
        allowed = ", ".join(sorted(TYPES))
        raise PageFileError(f"only images and videos can be attached ({allowed})", 415)
    return mime


def _env_number(name: str, default: int, *, minimum: int) -> int:
    """A whole number from the environment; a missing or unusable value gives *default*."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = minimum - 1
    if value < minimum:
        logger.warning("%s=%r is not a whole number >= %d; using %d", name, raw, minimum, default)
        return default
    return value


def human_size(size: int) -> str:
    """``"4 GB"``, ``"200 MB"``: how a limit reads in an error message."""
    if size >= 1024 * _MB and size % (1024 * _MB) == 0:
        return f"{size // (1024 * _MB)} GB"
    return f"{size // _MB} MB"


def too_large(limit: int) -> PageFileError:
    return PageFileError(f"the file is larger than {human_size(limit)}", 413)


def safe_name(raw: str | None, ext: str) -> str:
    """A bare, harmless filename ending in *ext*, from the (percent-encoded) name given.

    Bounded in characters for display and in UTF-8 bytes for the disk: most file systems stop
    at 255 bytes, which a Japanese name reaches at 85 characters.
    """
    name = unicodedata.normalize("NFC", unquote(raw or "")).replace("\\", "/").rsplit("/", 1)[-1]
    name = _UNSAFE.sub("_", name).strip().lstrip(".")
    if not name or set(name) <= {"_", " "}:
        name = "attachment"
    stem, dot, _ = name.rpartition(".")
    if dot and stem and kind_of_name(name) != "file":
        name = stem  # the bytes decide the extension, not the uploader
    name = name[: MAX_NAME_CHARS - len(ext) - 1]
    budget = MAX_NAME_BYTES - len(ext) - 1
    while len(name.encode("utf-8")) > budget:
        name = name[:-1]
    return f"{name.rstrip() or 'attachment'}.{ext}"


def file_url(slug: str, token: str, name: str) -> str:
    return f"{FILES_PREFIX}/{slug}/files/{token}/{quote(name, safe='')}"


def parse_url(url: str) -> tuple[str, str, str] | None:
    """``(slug, token, name)`` of a page file URL, or None when *url* is not one."""
    prefix = f"{FILES_PREFIX}/"
    if not url.startswith(prefix):
        return None
    parts = url[len(prefix) :].split("/")
    if len(parts) != 4 or parts[1] != "files":
        return None
    return parts[0], parts[2], unquote(parts[3])


class PageFiles:
    """The files of every page, under ``root/<slug>/<token>/<name>``.

    Arguments left out are read from the environment, then fall back to the defaults above.
    *disk_free* reports the free bytes of the file system holding a path (a seam for tests).
    """

    def __init__(
        self,
        root: Path,
        *,
        max_video_bytes: int | None = None,
        min_free_bytes: int | None = None,
        video_retain_days: int | None = None,
        disk_free: Callable[[Path], int] | None = None,
    ) -> None:
        self.root = root
        self.max_video_bytes = max_video_bytes or (
            _env_number(ENV_MAX_VIDEO_MB, DEFAULT_MAX_VIDEO_BYTES // _MB, minimum=1) * _MB
        )
        self.min_free_bytes = (
            min_free_bytes
            if min_free_bytes is not None
            else _env_number(ENV_MIN_FREE_MB, DEFAULT_MIN_FREE_BYTES // _MB, minimum=0) * _MB
        )
        self.video_retain_days = (
            video_retain_days
            if video_retain_days is not None
            else _env_number(ENV_VIDEO_RETAIN_DAYS, DEFAULT_VIDEO_RETAIN_DAYS, minimum=0)
        )
        self._disk_free = disk_free or _disk_free

    def size_limit(self, mime: str) -> int:
        return MAX_IMAGE_BYTES if TYPES[mime][0] == "image" else self.max_video_bytes

    def ensure_space(self, incoming: int) -> None:
        """Refuse (507) when *incoming* more bytes would leave less than the reserve free."""
        free = self._disk_free(self.root)
        if free - incoming < self.min_free_bytes:
            raise PageFileError(
                f"not enough disk space: {human_size(max(free, 0))} free, "
                f"{human_size(self.min_free_bytes)} must stay free",
                507,
            )

    def resolve(self, slug: str, token: str, name: str) -> Path | None:
        """The stored file, or None for anything that is not one."""
        if not _SLUG.fullmatch(slug) or not _TOKEN.fullmatch(token):
            return None
        if not name or name in (".", "..") or "\\" in name or "\x00" in name:
            return None
        filename = os.path.basename(name)
        if filename != name:
            return None

        # The configured root may itself be a symlink. Uploads beneath it must be
        # exactly the three stored components, with no redirects at any level.
        path = self.root.resolve() / os.path.basename(slug) / os.path.basename(token) / filename
        try:
            if path.resolve(strict=True) != path or not path.is_file():
                return None
        except (OSError, RuntimeError):  # Missing file or symlink loop on Python 3.12.
            return None
        return path

    def describe(self, slug: str, token: str, name: str) -> StoredFile | None:
        """What a stored file is, judged again by its bytes, or None."""
        result = self.describe_with_path(slug, token, name)
        return result[0] if result else None

    def describe_with_path(
        self, slug: str, token: str, name: str
    ) -> tuple[StoredFile, Path] | None:
        """Return the metadata and the exact validated path whose bytes were inspected."""
        path = self.resolve(slug, token, name)
        if path is None:
            return None
        with path.open("rb") as handle:
            mime = sniff(handle.read(_HEAD_BYTES))
        if mime is None:
            return None
        stored = StoredFile(
            file_url(slug, token, path.name), path.name, mime, TYPES[mime][0], path.stat().st_size
        )
        return stored, path

    async def save(
        self,
        slug: str,
        chunks: AsyncIterator[bytes],
        content_type: str,
        filename: str | None,
        expected_size: int | None = None,
    ) -> StoredFile:
        """Stream an upload to disk, then keep it only if its bytes are the type it claims.

        Never held in memory. The free space is checked before the first byte (against
        *expected_size*, the declared length, when known) and again as the file grows.
        """
        claimed = declared_type(content_type)
        limit = self.size_limit(claimed)
        if expected_size and expected_size > limit:
            raise too_large(limit)
        await asyncio.to_thread(self.ensure_space, expected_size or 0)
        token = uuid.uuid4().hex
        staging = self.root / slug / f".upload-{token}"
        staging.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        try:
            size = 0
            checked = 0
            head = b""
            with staging.open("wb") as handle:
                async for chunk in chunks:
                    size += len(chunk)
                    if size > limit:
                        raise too_large(limit)
                    if not expected_size and size - checked >= _SPACE_CHECK_BYTES:
                        checked = size
                        await asyncio.to_thread(self.ensure_space, 0)
                    if len(head) < _HEAD_BYTES:
                        head += chunk[: _HEAD_BYTES - len(head)]
                    await asyncio.to_thread(_write_and_hash, handle, digest, chunk)
            if size == 0:
                raise PageFileError("the file is empty", 400)
            actual = sniff(head)
            if actual is None or TYPES[actual][0] != TYPES[claimed][0]:
                raise PageFileError("the file is not the type it claims to be", 400)
            if TYPES[claimed][0] == "image" and actual != claimed:
                raise PageFileError("the file is not the image type it claims to be", 400)
            known = self.by_digest(slug, digest.hexdigest())
            if known is not None and known.size == size:
                return known  # the same bytes are already here: one copy per content
            name = safe_name(filename, TYPES[actual][1])
            target = self.root / slug / token / name
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(staging, target)
            except OSError:
                shutil.rmtree(target.parent, ignore_errors=True)
                raise
            self.remember(slug, digest.hexdigest(), token, name)
        finally:
            staging.unlink(missing_ok=True)
        return StoredFile(file_url(slug, token, name), name, actual, TYPES[actual][0], size)

    # -- one copy per content (#1601) --------------------------------------------------------

    def by_digest(self, slug: str, digest: str) -> StoredFile | None:
        """The stored file with these bytes on this page, or None (also for a stale entry)."""
        if not _SLUG.fullmatch(slug) or not _DIGEST.fullmatch(digest):
            return None
        entry = self.root / slug / _INDEX / digest
        try:
            token, _, name = entry.read_text(encoding="utf-8").strip().partition("/")
        except OSError:
            return None
        return self.describe(slug, token, name)

    def remember(self, slug: str, digest: str, token: str, name: str) -> None:
        """Index a stored file by its content (best effort: without it a copy is kept twice)."""
        if not _SLUG.fullmatch(slug) or not _DIGEST.fullmatch(digest):
            return
        folder = self.root / slug / _INDEX
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / digest).write_text(f"{token}/{name}", encoding="utf-8")
        except OSError:
            logger.warning("Could not index page file %s/%s", slug, token, exc_info=True)

    def digest(self, slug: str, token: str, name: str) -> str | None:
        """The sha256 of a stored file, read in blocks (a video may be gigabytes)."""
        path = self.resolve(slug, token, name)
        if path is None:
            return None
        hasher = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(_MB), b""):
                hasher.update(block)
        return hasher.hexdigest()

    def remove_page(self, slug: str) -> None:
        if _SLUG.fullmatch(slug):
            shutil.rmtree(self.root / slug, ignore_errors=True)

    def remove(self, slug: str, token: str) -> int:
        """Delete one uploaded file (its token directory); answer the bytes it freed."""
        if not _SLUG.fullmatch(slug) or not _TOKEN.fullmatch(token):
            return 0
        folder = self.root / slug / token
        freed = sum(p.stat().st_size for p in folder.glob("*") if p.is_file())
        shutil.rmtree(folder, ignore_errors=True)
        return freed


def _write_and_hash(handle, digest, chunk: bytes) -> None:  # noqa: ANN001 — file and hash objects
    handle.write(chunk)
    digest.update(chunk)


def _disk_free(path: Path) -> int:
    """Free bytes on the file system that holds *path* (or its nearest existing parent)."""
    existing = path
    while not existing.exists() and existing != existing.parent:
        existing = existing.parent
    return shutil.disk_usage(existing).free
