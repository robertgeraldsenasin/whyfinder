from __future__ import annotations

import hashlib
import io
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import BinaryIO

import pytest

from whyfinder.data import fetch as fetch_module
from whyfinder.data.fetch import (
    ChecksumMismatchError,
    ChecksumMissingError,
    CredentialsMissingError,
    DownloadError,
    VersionGoneError,
    download,
    fetch,
    read_checksums,
    sha256_file,
    urlopen,
    write_checksums,
)
from whyfinder.data.sources import SOURCES

PAYLOAD = b"{'id': '1'}\n" * 1000


class FakeNet:
    """Serves fixed bytes per URL; fails the first `failures` calls with an OSError."""

    def __init__(self, body: bytes = PAYLOAD, failures: int = 0) -> None:
        self.body = body
        self.failures = failures
        self.calls: list[str] = []
        self.headers: list[dict[str, str]] = []

    def __call__(
        self, url: str, timeout: float, headers: Mapping[str, str] | None = None
    ) -> BinaryIO:
        self.calls.append(url)
        self.headers.append(dict(headers or {}))
        if self.failures > 0:
            self.failures -= 1
            raise ConnectionResetError("reset by peer")
        return io.BytesIO(self.body)


def test_sha256_file_matches_hashlib(tmp_path: Path) -> None:
    path = tmp_path / "f.bin"
    path.write_bytes(PAYLOAD)
    assert sha256_file(path) == hashlib.sha256(PAYLOAD).hexdigest()


def test_checksums_round_trip_sorted(tmp_path: Path) -> None:
    path = tmp_path / "checksums.txt"
    write_checksums(path, {"b.gz": "b" * 64, "a.gz": "a" * 64})
    assert path.read_text().splitlines() == [f"{'a' * 64}  a.gz", f"{'b' * 64}  b.gz"]
    assert read_checksums(path) == {"a.gz": "a" * 64, "b.gz": "b" * 64}


def test_read_checksums_ignores_comments_and_missing_file(tmp_path: Path) -> None:
    assert read_checksums(tmp_path / "absent.txt") == {}
    path = tmp_path / "c.txt"
    path.write_text(f"# header\n\n{'C' * 64}  x.gz\n")
    assert read_checksums(path) == {"x.gz": "c" * 64}


def test_read_checksums_rejects_malformed_line(tmp_path: Path) -> None:
    path = tmp_path / "c.txt"
    path.write_text("deadbeef  x.gz\n")
    with pytest.raises(ValueError, match="expected"):
        read_checksums(path)


def test_download_retries_with_exponential_backoff(tmp_path: Path) -> None:
    net, sleeps = FakeNet(failures=2), []
    dest = tmp_path / "x.gz"
    download("https://example.org/x.gz", dest, opener=net, sleep=sleeps.append)
    assert dest.read_bytes() == PAYLOAD
    assert sleeps == [2.0, 4.0]
    assert not dest.with_name("x.gz.part").exists()


def test_download_gives_up_and_cleans_partial_file(tmp_path: Path) -> None:
    dest = tmp_path / "x.gz"
    with pytest.raises(DownloadError, match="3 attempts"):
        download(
            "https://e.org/x", dest, opener=FakeNet(failures=9), retries=3, sleep=lambda _: None
        )
    assert not dest.exists()
    assert not dest.with_name("x.gz.part").exists()


def test_download_rejects_zero_retries(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="retries"):
        download("https://e.org/x", tmp_path / "x", opener=FakeNet(), retries=0)


def test_urlopen_refuses_plain_http() -> None:
    with pytest.raises(ValueError, match="non-HTTPS"):
        urlopen("http://example.org/x", 1.0)


def test_fetch_records_then_keeps(tmp_path: Path) -> None:
    raw, sums, net = tmp_path / "raw", tmp_path / "checksums.txt", FakeNet()
    first = fetch(raw, sums, ["games"], record=True, opener=net, sleep=lambda _: None)
    assert [r.action for r in first] == ["recorded"]
    assert read_checksums(sums) == {"steam_games.json.gz": hashlib.sha256(PAYLOAD).hexdigest()}
    second = fetch(raw, sums, ["games"], opener=net, sleep=lambda _: None)
    assert [r.action for r in second] == ["kept"]
    assert net.calls == [SOURCES["games"].url]


def test_fetch_redownloads_a_corrupt_file(tmp_path: Path) -> None:
    raw, sums = tmp_path / "raw", tmp_path / "checksums.txt"
    write_checksums(sums, {"steam_games.json.gz": hashlib.sha256(PAYLOAD).hexdigest()})
    raw.mkdir()
    (raw / "steam_games.json.gz").write_bytes(b"truncated")
    result = fetch(raw, sums, ["games"], opener=FakeNet(), sleep=lambda _: None)
    assert result[0].action == "downloaded"
    assert (raw / "steam_games.json.gz").read_bytes() == PAYLOAD


def test_fetch_fails_on_checksum_mismatch(tmp_path: Path) -> None:
    sums = tmp_path / "checksums.txt"
    write_checksums(sums, {"steam_games.json.gz": "0" * 64})
    with pytest.raises(ChecksumMismatchError, match="differs"):
        fetch(tmp_path / "raw", sums, ["games"], opener=FakeNet(), sleep=lambda _: None)


def test_fetch_refuses_unrecorded_files_without_record(tmp_path: Path) -> None:
    with pytest.raises(ChecksumMissingError, match="--record"):
        fetch(tmp_path / "raw", tmp_path / "none.txt", ["games"], opener=FakeNet())


def test_fetch_rejects_unknown_source(tmp_path: Path) -> None:
    with pytest.raises(KeyError, match="unknown source"):
        fetch(tmp_path, tmp_path / "c.txt", ["nope"], record=True, opener=FakeNet())


def test_every_source_is_https_and_named_after_its_file() -> None:
    for source in SOURCES.values():
        assert source.url.startswith("https://")
        if source.members:
            # Kaggle archives: a pinned version, and the version in the archive's name.
            version = source.url.rsplit("datasetVersionNumber=", 1)[1]
            assert source.filename.endswith(f"-v{version}.zip")
        else:
            assert source.url.endswith("/" + source.filename)
    assert fetch_module.CHUNK == 1 << 20


def _zip(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, body in members.items():
            z.writestr(name, body)
    return buf.getvalue()


KAGGLE_MEMBERS = {
    "recommendations.csv": b"app_id,helpful,funny,date,is_recommended,hours,user_id,review_id\n",
    "games.csv": b"app_id,title\n",
    "games_metadata.json": b'{"app_id": 1}\n',
    "users.csv": b"user_id,products,reviews\n",
}


def test_fetch_extracts_and_verifies_archive_members(tmp_path: Path) -> None:
    raw, sums = tmp_path / "raw", tmp_path / "checksums.txt"
    net = FakeNet(_zip(KAGGLE_MEMBERS))
    env = {"KAGGLE_API_TOKEN": "tok"}
    first = fetch(raw, sums, ["recommendations"], record=True, opener=net, env=env)
    assert [r.action for r in first] == ["recorded"] * 3
    # Only the named members are kept, under the source's folder; the archive is gone.
    assert sorted(p.name for p in (raw / "recommendations").iterdir()) == [
        "games.csv",
        "games_metadata.json",
        "recommendations.csv",
    ]
    assert not (raw / SOURCES["recommendations"].filename).exists()
    assert set(read_checksums(sums)) == {
        f"recommendations/{m}" for m in ("recommendations.csv", "games.csv", "games_metadata.json")
    }
    assert net.headers == [{"Authorization": "Bearer tok"}]
    second = fetch(raw, sums, ["recommendations"], opener=net, env=env)
    assert [r.action for r in second] == ["kept"] * 3
    assert len(net.calls) == 1


def test_fetch_refetches_an_archive_when_one_member_is_corrupt(tmp_path: Path) -> None:
    raw, sums = tmp_path / "raw", tmp_path / "checksums.txt"
    net = FakeNet(_zip(KAGGLE_MEMBERS))
    env = {"KAGGLE_USERNAME": "u", "KAGGLE_KEY": "k"}
    fetch(raw, sums, ["recommendations"], record=True, opener=net, env=env)
    (raw / "recommendations" / "games.csv").write_bytes(b"tampered")
    result = fetch(raw, sums, ["recommendations"], opener=net, env=env)
    assert [r.action for r in result] == ["downloaded"] * 3
    assert net.headers[-1]["Authorization"].startswith("Basic ")


def test_fetch_fails_when_an_archive_member_changed(tmp_path: Path) -> None:
    raw, sums = tmp_path / "raw", tmp_path / "checksums.txt"
    env = {"KAGGLE_API_TOKEN": "tok"}
    fetch(
        raw, sums, ["recommendations"], record=True, opener=FakeNet(_zip(KAGGLE_MEMBERS)), env=env
    )
    changed = {**KAGGLE_MEMBERS, "games.csv": b"app_id,title\n1,New\n"}
    (raw / "recommendations" / "games.csv").unlink()
    with pytest.raises(ChecksumMismatchError, match=r"recommendations/games\.csv"):
        fetch(raw, sums, ["recommendations"], opener=FakeNet(_zip(changed)), env=env)


def test_fetch_needs_kaggle_credentials(tmp_path: Path) -> None:
    with pytest.raises(CredentialsMissingError, match="KAGGLE_API_TOKEN"):
        fetch(tmp_path, tmp_path / "c.txt", ["catalogue"], record=True, opener=FakeNet(), env={})


def test_an_archive_missing_a_member_is_an_error(tmp_path: Path) -> None:
    net = FakeNet(_zip({"games.csv": b"x"}))
    with pytest.raises(KeyError, match=r"games\.json"):
        fetch(
            tmp_path,
            tmp_path / "c.txt",
            ["catalogue"],
            record=True,
            opener=net,
            env={"KAGGLE_API_TOKEN": "t"},
        )


def test_credentials_never_follow_a_redirect() -> None:
    # urlopen marks credentials unredirected, so the storage host Kaggle redirects to never sees
    # the token. Checked on the Request urllib builds, without a network.
    import urllib.request

    seen: list[urllib.request.Request] = []

    def fake_urlopen(request: urllib.request.Request, timeout: float) -> BinaryIO:
        seen.append(request)
        return io.BytesIO(b"")

    original = urllib.request.urlopen
    urllib.request.urlopen = fake_urlopen  # type: ignore[assignment]
    try:
        urlopen("https://www.kaggle.com/x", 1.0, {"Authorization": "Bearer t"})
    finally:
        urllib.request.urlopen = original
    (request,) = seen
    assert request.unredirected_hdrs == {"Authorization": "Bearer t"}
    assert "Authorization" not in request.headers


class KaggleGone:
    """A Kaggle whose pinned version answers 404, and whose view endpoint says what exists."""

    def __init__(self, view: bytes | None) -> None:
        self.view = view
        self.calls: list[str] = []

    def __call__(
        self, url: str, timeout: float, headers: Mapping[str, str] | None = None
    ) -> BinaryIO:
        import urllib.error

        self.calls.append(url)
        if "/view/" in url and self.view is not None:
            return io.BytesIO(self.view)
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)  # type: ignore[arg-type]


def test_a_vanished_kaggle_pin_names_the_versions_that_exist(tmp_path: Path) -> None:
    view = (
        b'{"currentVersionNumber": 67, "versions": ['
        b'{"versionNumber": 66, "creationDate": "2026-12-19T10:00:00Z"},'
        b'{"versionNumber": 67, "creationDate": "2026-12-20T10:00:00Z"}]}'
    )
    net = KaggleGone(view)
    with pytest.raises(VersionGoneError) as caught:
        fetch(
            tmp_path,
            tmp_path / "c.txt",
            ["catalogue"],
            record=True,
            opener=net,
            sleep=lambda _: None,
            env={"KAGGLE_API_TOKEN": "t"},
        )
    message = str(caught.value)
    pinned = SOURCES["catalogue"].url.rsplit("=", 1)[1]
    assert f"fronkongames/steam-games-dataset version {pinned} is no longer on Kaggle" in message
    assert "the current version is 67; listed: v67 (2026-12-20), v66 (2026-12-19)" in message
    assert (
        net.calls[-1]
        == "https://www.kaggle.com/api/v1/datasets/view/fronkongames/steam-games-dataset"
    )
    # The original 404 stays attached, and so the error is still a DownloadError.
    assert isinstance(caught.value, DownloadError)
    assert isinstance(caught.value.__cause__, DownloadError)


def test_a_vanished_pin_still_fails_clearly_when_kaggle_does_not_say(tmp_path: Path) -> None:
    for view in (None, b"not json", b'{"versions": []}'):
        with pytest.raises(VersionGoneError, match="Kaggle did not say which version is current"):
            fetch(
                tmp_path,
                tmp_path / "c.txt",
                ["catalogue"],
                record=True,
                opener=KaggleGone(view),
                sleep=lambda _: None,
                env={"KAGGLE_API_TOKEN": "t"},
            )


def test_other_download_failures_are_not_called_a_vanished_version(tmp_path: Path) -> None:
    net = FakeNet(failures=10)
    with pytest.raises(DownloadError) as caught:
        fetch(
            tmp_path,
            tmp_path / "c.txt",
            ["catalogue"],
            record=True,
            opener=net,
            sleep=lambda _: None,
            env={"KAGGLE_API_TOKEN": "t"},
        )
    assert not isinstance(caught.value, VersionGoneError)
    assert not any("/view/" in u for u in net.calls)
