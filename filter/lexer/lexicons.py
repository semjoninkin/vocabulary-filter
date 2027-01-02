# SPDX-License-Identifier: CC0-1.0
"""Stage 2 external lexicons: manifest, runtime download, and parsing.

Input: the manifest filter/lexicons.yaml, which pins each lexicon by official
URL and SHA-256, and a cache directory outside version control.
Output: parsed lexicons keyed by lowercase word. Lexicon content is downloaded
at run time, verified by checksum, and never stored in the repository.
Depends on PyYAML and the standard library only.
"""

from __future__ import annotations

import hashlib
import io
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
DOWNLOAD_ATTEMPTS = 4
DOWNLOAD_TIMEOUT = 120


class LexiconError(Exception):
    """A lexicon could not be downloaded or failed its integrity check."""


@dataclass
class LexiconSpec:
    """One manifest entry."""

    id: str
    name: str
    version: str
    url: str | None
    sha256: str | None
    format: str
    member: str | None
    status: str
    reason: str | None
    license: str
    citation: str
    filename: str


@dataclass
class Lexicon:
    """A parsed lexicon."""

    id: str
    entries: dict[str, Any] = field(default_factory=dict)
    categories: list[str] = field(default_factory=list)

    def lookup(self, word: str) -> Any:
        return self.entries.get(word)


def load_manifest(path: Path) -> list[LexiconSpec]:
    """Read the lexicon manifest."""
    import yaml

    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("lexicons"), list):
        raise LexiconError(f"{path}: expected a mapping with a lexicons list")
    specs: list[LexiconSpec] = []
    for index, item in enumerate(data["lexicons"], start=1):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise LexiconError(f"{path}: lexicon {index} has no id")
        status = item.get("status", "ok")
        if status not in ("ok", "unavailable"):
            raise LexiconError(f"{path}: lexicon {item['id']} has invalid status {status!r}")
        sha = item.get("sha256")
        if status == "ok" and (not isinstance(sha, str) or len(sha) != 64):
            raise LexiconError(f"{path}: lexicon {item['id']} has no valid sha256")
        url = item.get("url")
        specs.append(
            LexiconSpec(
                id=item["id"],
                name=str(item.get("name", item["id"])),
                version=str(item.get("version", "")),
                url=url,
                sha256=sha,
                format=str(item.get("format", "")),
                member=item.get("member"),
                status=status,
                reason=item.get("reason"),
                license=str(item.get("license", "")),
                citation=str(item.get("citation", "")),
                filename=str(item.get("filename") or (Path(url).name if url else item["id"])),
            )
        )
    return specs


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(url: str, attempts: int = DOWNLOAD_ATTEMPTS) -> bytes:
    """Download a URL with retries. Raises LexiconError if all attempts fail."""
    errors: list[str] = []
    for attempt in range(1, attempts + 1):
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT) as response:
                return response.read()
        except (urllib.error.URLError, OSError, TimeoutError) as error:
            errors.append(f"attempt {attempt}: {error}")
            if attempt < attempts:
                time.sleep(min(2 ** attempt, 10))
    raise LexiconError(f"download failed for {url}: " + "; ".join(errors))


def ensure_download(spec: LexiconSpec, cache_dir: Path) -> Path:
    """Return the cached lexicon file, downloading it if needed, and verify it.

    A cached file with a wrong checksum is downloaded again. A downloaded file
    whose checksum differs from the manifest is a hard error.
    """
    if spec.url is None or spec.sha256 is None:
        raise LexiconError(f"{spec.id}: manifest has no URL or checksum")
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached_path = cache_dir / f"{spec.id}-{spec.sha256[:16]}-{spec.filename}"
    if cached_path.exists() and sha256_of(cached_path) == spec.sha256:
        return cached_path
    data = fetch(spec.url)
    actual = hashlib.sha256(data).hexdigest()
    if actual != spec.sha256:
        raise LexiconError(
            f"{spec.id}: checksum mismatch for {spec.url}: "
            f"expected {spec.sha256}, got {actual} ({len(data)} bytes)"
        )
    temporary = cached_path.with_suffix(cached_path.suffix + ".part")
    temporary.write_bytes(data)
    temporary.replace(cached_path)
    return cached_path


def decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def normalize_gi_entry(entry: str) -> str:
    """Lowercase a General Inquirer entry and drop its sense marker (#2)."""
    return entry.split("#", 1)[0].strip().lower()


GI_NON_CATEGORY_COLUMNS = {"entry", "source", "othtags", "defined"}


def parse_general_inquirer(text: str) -> Lexicon:
    """Parse the tab-delimited General Inquirer dictionary.

    The first row names the columns. A non-empty cell in a category column
    marks the entry for that category. Senses of one word (WORD#1, WORD#2)
    are merged: a category is set when any sense carries it.
    """
    lines = [line for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    lines = [line for line in lines if line.strip()]
    if not lines:
        raise LexiconError("General Inquirer file is empty")
    header = [cell.strip() for cell in lines[0].split("\t")]
    if not header or header[0].lower() != "entry":
        raise LexiconError("General Inquirer header does not start with Entry")
    category_columns = [
        (index, name)
        for index, name in enumerate(header)
        if index > 0 and name and name.lower() not in GI_NON_CATEGORY_COLUMNS
    ]
    lexicon = Lexicon("general-inquirer", categories=[name for _, name in category_columns])
    for line in lines[1:]:
        cells = line.split("\t")
        word = normalize_gi_entry(cells[0])
        if not word:
            continue
        flags = lexicon.entries.setdefault(word, set())
        for index, name in category_columns:
            if index < len(cells) and cells[index].strip():
                flags.add(name)
    return lexicon


def parse_nrc_vad(text: str) -> Lexicon:
    """Parse an NRC VAD file with columns term, valence, arousal, dominance."""
    lexicon = Lexicon("nrc-vad", categories=["valence", "arousal", "dominance"])
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        cells = line.split("\t")
        if len(cells) < 4:
            raise LexiconError(f"NRC VAD line {number} has {len(cells)} columns")
        if number == 1 and cells[0].strip().lower() == "term":
            continue
        try:
            scores = [float(value) for value in cells[1:4]]
        except ValueError as error:
            raise LexiconError(f"NRC VAD line {number}: {error}") from error
        lexicon.entries[cells[0].strip().lower()] = {
            "valence": scores[0],
            "arousal": scores[1],
            "dominance": scores[2],
        }
    return lexicon


def parse_mfd(text: str) -> Lexicon:
    """Parse a LIWC-style dictionary: a category block, then word<TAB>category.

    Category names of the form foundation.virtue or foundation.vice are split
    into foundation and polarity.
    """
    lexicon = Lexicon("mfd")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    markers = [index for index, line in enumerate(lines) if line.strip() == "%"]
    if len(markers) < 2:
        raise LexiconError("MFD file has no category block delimited by % lines")
    names: dict[str, str] = {}
    for line in lines[markers[0] + 1 : markers[1]]:
        if not line.strip():
            continue
        cells = line.split("\t")
        if len(cells) >= 2:
            names[cells[0].strip()] = cells[1].strip()
    lexicon.categories = [names[key] for key in sorted(names, key=lambda k: int(k) if k.isdigit() else 0)]
    for line in lines[markers[1] + 1 :]:
        if not line.strip():
            continue
        cells = [cell.strip() for cell in line.split("\t") if cell.strip()]
        if len(cells) < 2:
            continue
        word = cells[0].lower()
        tags = lexicon.entries.setdefault(word, [])
        for code in cells[1:]:
            name = names.get(code)
            if name is None:
                raise LexiconError(f"MFD word {word!r} references unknown category {code!r}")
            foundation, _, polarity = name.partition(".")
            tag = {"category": name, "foundation": foundation, "polarity": polarity or None}
            if tag not in tags:
                tags.append(tag)
    return lexicon


PARSERS = {
    "general-inquirer-tabs": parse_general_inquirer,
    "nrc-vad-tsv": parse_nrc_vad,
    "mfd-dic": parse_mfd,
}


def read_lexicon_bytes(spec: LexiconSpec, path: Path) -> bytes:
    data = Path(path).read_bytes()
    if spec.member:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return archive.read(spec.member)
    return data


def parse_lexicon(spec: LexiconSpec, path: Path) -> Lexicon:
    parser = PARSERS.get(spec.format)
    if parser is None:
        raise LexiconError(f"{spec.id}: unknown format {spec.format!r}")
    lexicon = parser(decode_text(read_lexicon_bytes(spec, path)))
    lexicon.id = spec.id
    return lexicon
