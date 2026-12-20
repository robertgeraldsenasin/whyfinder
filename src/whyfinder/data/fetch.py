"""Download the raw files with retries and verify them against recorded SHA-256 checksums (FR-01).

The network is injected (`opener`) and so are sleeping (`sleep`) and the environment the Kaggle
credentials are read from (`env`), so tests never touch the network, never wait and never need a
token. Archives (Kaggle) are verified member by member after extraction.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import time
import urllib.request
import zipfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from whyfinder.data.sources import KAGGLE_URL, SOURCES, Source

Opener = Callable[[str, float, Mapping[str, str]], BinaryIO]
CHUNK = 1 << 20


class ChecksumMismatchError(RuntimeError):
    """A file's SHA-256 differs from the recorded one."""


class ChecksumMissingError(RuntimeError):
    """No checksum is recorded for a file and recording was not requested."""


class DownloadError(RuntimeError):
    """A download failed after every retry."""


class CredentialsMissingError(RuntimeError):
    """A source needs credentials that are not in the environment."""


class VersionGoneError(DownloadError):
    """A pinned Kaggle dataset version is no longer served (its owner published another)."""


#: A pinned Kaggle download: the dataset's owner/slug and its version.
KAGGLE_PIN = re.compile(re.escape(KAGGLE_URL) + r"/([\w.-]+/[\w.-]+)\?datasetVersionNumber=(\d+)$")
KAGGLE_VIEW = KAGGLE_URL.removesuffix("/download") + "/view"


@dataclass(frozen=True)
class FetchResult:
    """What happened to one file."""

    name: str
    path: Path
    sha256: str
    action: str  # "kept" (already present and verified), "downloaded" or "recorded"


def urlopen(url: str, timeout: float, headers: Mapping[str, str] | None = None) -> BinaryIO:
    """Open a URL for streaming (the default opener).

    Extra headers (credentials) are unredirected: Kaggle answers with a redirect to a storage host,
    and the token must never follow it there.
    """
    if not url.startswith("https://"):
        raise ValueError(f"refusing non-HTTPS URL: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "whyfinder-data-fetch"})  # noqa: S310
    for key, value in (headers or {}).items():
        request.add_unredirected_header(key, value)
    response: BinaryIO = urllib.request.urlopen(request, timeout=timeout)  # noqa: S310
    return response


def credentials(source: Source, env: Mapping[str, str]) -> dict[str, str]:
    """The headers a source's download needs: none, or Kaggle's token (a bearer token, or the
    older username and key as basic auth)."""
    if source.auth is None:
        return {}
    if source.auth != "kaggle":
        raise ValueError(f"unknown auth {source.auth!r} for {source.name}")
    token = env.get("KAGGLE_API_TOKEN", "").strip()
    if token:
        return {"Authorization": f"Bearer {token}"}
    user, key = env.get("KAGGLE_USERNAME", "").strip(), env.get("KAGGLE_KEY", "").strip()
    if user and key:
        basic = base64.b64encode(f"{user}:{key}".encode()).decode()
        return {"Authorization": f"Basic {basic}"}
    raise CredentialsMissingError(
        f"{source.name} comes from Kaggle: set KAGGLE_API_TOKEN (or KAGGLE_USERNAME and KAGGLE_KEY)"
    )


def kaggle_versions(
    ref: str, *, opener: Opener, headers: Mapping[str, str]
) -> tuple[int | None, list[tuple[int, str]]]:
    """A Kaggle dataset's current version and the versions it lists (number, date), newest
    first; (None, []) when Kaggle does not say."""
    try:
        with opener(f"{KAGGLE_VIEW}/{ref}", 30.0, headers) as response:
            data = json.load(response)
        current = int(data["currentVersionNumber"])
        listed = [
            (int(v["versionNumber"]), str(v.get("creationDate", ""))[:10])
            for v in data.get("versions") or []
        ]
    except (OSError, ValueError, KeyError, TypeError):
        return None, []
    return current, sorted(listed, reverse=True)


def explain_failure(
    source: Source, error: DownloadError, *, opener: Opener, headers: Mapping[str, str]
) -> DownloadError:
    """A pinned Kaggle version answering 404 has been replaced: say which versions exist, so the
    pin can move (ADR-0021). Any other failure is returned as it is."""
    pin = KAGGLE_PIN.match(source.url)
    if source.auth != "kaggle" or pin is None or getattr(error.__cause__, "code", None) != 404:
        return error
    ref, pinned = pin.group(1), int(pin.group(2))
    current, listed = kaggle_versions(ref, opener=opener, headers=headers)
    if current is None:
        now = "Kaggle did not say which version is current"
    else:
        dates = ", ".join(f"v{n} ({d})" if d else f"v{n}" for n, d in listed[:8])
        now = f"the current version is {current}" + (f"; listed: {dates}" if dates else "")
    return VersionGoneError(
        f"{ref} version {pinned} is no longer on Kaggle: {now}. Pin a listed version in "
        f"data/sources.py, drop the checksums of {source.name}/ from data/checksums.txt and "
        "run data.yml with record on (ADR-0021)."
    )


def extract(archive: Path, members: Iterable[str], dest: Path) -> None:
    """Copy the named members of a zip archive into `dest`, flat, by their base names (nothing
    else in the archive is written, so its paths cannot escape `dest`)."""
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        names = set(z.namelist())
        for member in members:
            if member not in names:
                raise KeyError(f"{archive.name} has no member {member!r}")
            target = dest / Path(member).name
            part = target.with_name(target.name + ".part")
            with z.open(member) as src, part.open("wb") as out:
                shutil.copyfileobj(src, out, CHUNK)
            part.replace(target)


def sha256_file(path: Path) -> str:
    """Hex SHA-256 of a file, read in 1 MiB chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def read_checksums(path: Path) -> dict[str, str]:
    """Parse a `sha256sum`-style file: `<hex>  <filename>` per line; blank lines and # ignored."""
    if not path.exists():
        return {}
    checksums: dict[str, str] = {}
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2 or len(parts[0]) != 64:
            raise ValueError(f"{path}:{number}: expected '<sha256>  <filename>', got {raw!r}")
        checksums[parts[1]] = parts[0].lower()
    return checksums


def write_checksums(path: Path, checksums: dict[str, str]) -> None:
    """Write checksums sorted by filename, in `sha256sum` format."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{digest}  {name}" for name, digest in sorted(checksums.items())]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def download(
    url: str,
    dest: Path,
    *,
    opener: Opener = urlopen,
    retries: int = 4,
    backoff: float = 2.0,
    timeout: float = 60.0,
    sleep: Callable[[float], None] = time.sleep,
    headers: Mapping[str, str] | None = None,
) -> None:
    """Stream `url` to `dest` through a `.part` file; retry with exponential backoff."""
    if retries < 1:
        raise ValueError("retries must be at least 1")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            with opener(url, timeout, headers or {}) as response, part.open("wb") as out:
                shutil.copyfileobj(response, out, CHUNK)
            part.replace(dest)
            return
        except OSError as error:  # URLError, HTTPError, timeouts and resets are all OSErrors
            last_error = error
            part.unlink(missing_ok=True)
            if attempt + 1 < retries:
                sleep(backoff * 2**attempt)
    raise DownloadError(f"{url}: failed after {retries} attempts: {last_error}") from last_error


def fetch(
    out_dir: Path,
    checksums_path: Path,
    names: Iterable[str],
    *,
    record: bool = False,
    opener: Opener = urlopen,
    sleep: Callable[[float], None] = time.sleep,
    env: Mapping[str, str] | None = None,
) -> list[FetchResult]:
    """Make sure every named source's files are in `out_dir` and match their recorded checksums.

    Files that verify are kept. A missing or corrupt file is downloaded again (for an archive, the
    archive is downloaded and its members extracted; the archive is then deleted). With
    `record=True`, files without a recorded checksum get one; otherwise they are an error, so a
    reproduction can never silently use different bytes.
    """
    environ = os.environ if env is None else env
    checksums = read_checksums(checksums_path)
    results: list[FetchResult] = []
    for name in names:
        if name not in SOURCES:
            raise KeyError(f"unknown source {name!r}; known: {', '.join(sorted(SOURCES))}")
        source: Source = SOURCES[name]
        files = source.paths()
        unrecorded = [f for f in files if f not in checksums]
        if unrecorded and not record:
            raise ChecksumMissingError(
                f"no checksum recorded for {', '.join(unrecorded)} in {checksums_path}; "
                "run with --record once to record it"
            )
        if all(
            f in checksums and (out_dir / f).exists() and sha256_file(out_dir / f) == checksums[f]
            for f in files
        ):
            results.extend(FetchResult(name, out_dir / f, checksums[f], "kept") for f in files)
            continue
        archive = out_dir / source.filename
        headers = credentials(source, environ)
        try:
            download(source.url, archive, opener=opener, sleep=sleep, headers=headers)
        except DownloadError as error:
            explained = explain_failure(source, error, opener=opener, headers=headers)
            if explained is error:
                raise
            raise explained from error
        if source.members:
            extract(archive, source.members, out_dir / source.name)
            archive.unlink()
        for f in files:
            actual = sha256_file(out_dir / f)
            expected = checksums.get(f)
            if expected is None:
                checksums[f] = actual
                write_checksums(checksums_path, checksums)
                results.append(FetchResult(name, out_dir / f, actual, "recorded"))
            elif actual != expected:
                raise ChecksumMismatchError(
                    f"{f}: SHA-256 {actual} differs from the recorded {expected}"
                )
            else:
                results.append(FetchResult(name, out_dir / f, actual, "downloaded"))
    return results
