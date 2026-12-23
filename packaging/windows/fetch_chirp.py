"""Download the latest CHIRP next wheel from archive.chirpmyradio.com.

The archive index is a plain directory listing of next-YYYYMMDD folders.
Each folder holds chirp-YYYYMMDD-py3-none-any.whl. If the archive is blocked,
this script can fall back to the public CHIRP source tree so a Windows bundle
still gets a live driver engine.
"""

from __future__ import annotations

import argparse
import html.parser
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ARCHIVE = "https://archive.chirpmyradio.com/chirp_next/"
GITHUB_CHIRP = "https://github.com/kk7ds/chirp.git"
NEXT_DIR = re.compile(r"next-(\d{8})", re.I)
WHEEL_NAME = re.compile(r"chirp-(\d{8})-py3-none-any\.whl", re.I)
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


class DirectoryIndexParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        href = dict(attrs).get("href")
        if href:
            self.hrefs.append(href)


def parse_next_builds(index_html: str) -> list[str]:
    """Return next-YYYYMMDD folder names, newest first."""

    found: set[str] = set()
    parser = DirectoryIndexParser()
    try:
        parser.feed(index_html or "")
    except html.parser.HTMLParseError:
        parser.hrefs = []
    for href in parser.hrefs:
        match = NEXT_DIR.search(href)
        if match:
            found.add(f"next-{match.group(1)}")
    if not found:
        for match in NEXT_DIR.finditer(index_html or ""):
            found.add(f"next-{match.group(1)}")
    return sorted(found, key=lambda name: name.split("-", 1)[1], reverse=True)


def parse_wheel_name(index_html: str, stamp: str) -> str | None:
    expected = f"chirp-{stamp}-py3-none-any.whl"
    parser = DirectoryIndexParser()
    try:
        parser.feed(index_html or "")
    except html.parser.HTMLParseError:
        parser.hrefs = []
    names = [Path(href).name for href in parser.hrefs]
    if expected in names:
        return expected
    for name in names:
        match = WHEEL_NAME.fullmatch(name)
        if match and match.group(1) == stamp:
            return name
    if expected in (index_html or ""):
        return expected
    match = WHEEL_NAME.search(index_html or "")
    if match and match.group(1) == stamp:
        return match.group(0)
    return None


def looks_like_html_challenge(payload: bytes) -> bool:
    sample = payload[:800].decode("utf-8", errors="replace").lower()
    return "<html" in sample and (
        "just a moment" in sample
        or "cf-mitigated" in sample
        or "challenge-platform" in sample
        or "cloudflare" in sample
    )


def http_get(url: str, timeout: float = 45) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def download_with_curl(url: str, dest: Path) -> bool:
    curl = shutil.which("curl") or shutil.which("curl.exe")
    if not curl:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            curl,
            "-fsSL",
            "--retry",
            "3",
            "-A",
            USER_AGENT,
            "-o",
            str(dest),
            url,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0 and dest.is_file() and dest.stat().st_size > 0


def fetch_bytes(url: str) -> bytes:
    errors: list[str] = []
    try:
        payload = http_get(url)
        if payload and not looks_like_html_challenge(payload):
            return payload
        errors.append("urllib received a browser challenge page")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        errors.append(f"urllib: {exc}")

    tmp = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / "chirpdeck-chirp-fetch.bin"
    if download_with_curl(url, tmp):
        payload = tmp.read_bytes()
        tmp.unlink(missing_ok=True)
        if payload and not looks_like_html_challenge(payload):
            return payload
        errors.append("curl received a browser challenge page")
    else:
        errors.append("curl download failed")
        tmp.unlink(missing_ok=True)
    raise RuntimeError(f"Could not download {url}: {'; '.join(errors)}")


def latest_wheel_url(archive: str = ARCHIVE) -> tuple[str, str]:
    index = fetch_bytes(archive).decode("utf-8", errors="replace")
    builds = parse_next_builds(index)
    if not builds:
        raise RuntimeError("The CHIRP next archive listing did not contain any next-YYYYMMDD folders.")
    folder = builds[0]
    stamp = folder.split("-", 1)[1]
    folder_url = archive.rstrip("/") + "/" + folder + "/"
    listing = fetch_bytes(folder_url).decode("utf-8", errors="replace")
    wheel = parse_wheel_name(listing, stamp) or f"chirp-{stamp}-py3-none-any.whl"
    return folder_url + wheel, wheel


def download_wheel(dest_dir: Path, archive: str = ARCHIVE) -> Path:
    url, name = latest_wheel_url(archive)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / name
    payload = fetch_bytes(url)
    if payload[:2] != b"PK":
        raise RuntimeError(f"{url} did not look like a wheel (zip) file.")
    dest.write_bytes(payload)
    return dest


def clone_chirp_source(dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / "chirp-src"
    if target.exists():
        shutil.rmtree(target)
    git = shutil.which("git") or shutil.which("git.exe")
    if not git:
        raise RuntimeError("Git is required to fall back to the CHIRP source tree.")
    proc = subprocess.run(
        [git, "clone", "--depth", "1", GITHUB_CHIRP, str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Could not clone CHIRP from GitHub: {proc.stderr or proc.stdout}")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch the latest CHIRP next wheel.")
    parser.add_argument("--dest", default="chirp-wheel", help="Folder for the downloaded wheel or source tree.")
    parser.add_argument("--archive", default=ARCHIVE)
    parser.add_argument(
        "--allow-github-fallback",
        action="store_true",
        help="If the archive is unreachable, clone kk7ds/chirp instead.",
    )
    args = parser.parse_args(argv)
    dest = Path(args.dest)
    try:
        wheel = download_wheel(dest, args.archive)
        print(wheel)
        return 0
    except Exception as exc:
        print(f"CHIRP archive download failed: {exc}", file=sys.stderr)
        if not args.allow_github_fallback:
            return 1
        try:
            source = clone_chirp_source(dest)
        except Exception as fallback_exc:
            print(f"CHIRP GitHub fallback failed: {fallback_exc}", file=sys.stderr)
            return 1
        print(source)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
