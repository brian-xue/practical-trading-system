"""Pilot-only immutable SEC responses. No authentication or request headers on disk."""

from __future__ import annotations

import getpass
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

HOSTS = {"www.sec.gov", "data.sec.gov", "efts.sec.gov"}
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


def sec_user_agent(*, interactive: bool = False) -> tuple[str, str]:
    """Resolve the contact without exporting the repository's other settings or logging the value."""
    agent = os.environ.get("SEC_USER_AGENT", "").strip()
    source = "environment"
    if not agent and ENV_FILE.is_file():
        try:
            agent = (dotenv_values(ENV_FILE, encoding="utf-8-sig").get("SEC_USER_AGENT") or "").strip()
        except (OSError, UnicodeError):
            raise SystemExit(
                "Cannot read the repository .env as UTF-8. Check file permissions and encoding."
            ) from None
        source = "repository .env"
    if not agent and interactive and sys.stdin.isatty():
        agent = getpass.getpass("SEC User-Agent (your name and contact email, hidden): ").strip()
        source = "prompt"
    if not agent:
        raise SystemExit("SEC_USER_AGENT is missing or empty. Set it in the repository .env or shell.")
    if not agent.isascii() or not agent.isprintable():
        raise SystemExit(f"SEC_USER_AGENT from {source} must be a single line of printable ASCII.")
    # A contact can stand alone or appear inside a client identifier, e.g. App/1.0 (email).
    if not re.search(r"[\w.+%-]+@[\w-]+(?:\.[\w-]+)+", agent):
        raise SystemExit(f"SEC_USER_AGENT from {source} needs a contact email. Check that setting locally.")
    return agent, source


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n")
    tmp.replace(path)


def load(path: Path):
    return json.loads(path.read_text())


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Archive:
    """Serialize all requests, including EFTS. A partial fetch is never a usable cache entry."""

    def __init__(self, folder: Path, offline=False):
        self.folder = folder
        folder.mkdir(exist_ok=True, parents=True)
        self.offline = offline
        self.entries = {}
        self.last = 0.0
        self.agent = None
        self.opener = urllib.request.build_opener(NoRedirect())

    def download(self, url):
        if self.offline:
            raise SystemExit(f"Offline cache miss for {url}")
        if self.agent is None:
            self.agent, _ = sec_user_agent(interactive=True)
        req = urllib.request.Request(url, headers={"User-Agent": self.agent, "Accept-Encoding": "identity"})
        for attempt in range(3):
            time.sleep(max(0, 0.25 - (time.monotonic() - self.last)))
            try:
                with self.opener.open(req, timeout=60) as resp:
                    return resp.status, resp.read()
            except urllib.error.HTTPError as e:
                if e.code == 404 and "/api/xbrl/companyfacts/" in url:
                    return 404, b""
                if e.code not in (500, 502, 503, 504) or e.headers.get("Retry-After") or attempt == 2:
                    wait = e.headers.get("Retry-After", "unspecified")
                    raise SystemExit(
                        f"SEC HTTP {e.code} at {url}. Stop. Retry-After {wait}. Cache retained."
                    ) from None
            except (TimeoutError, urllib.error.URLError):
                if attempt == 2:
                    raise SystemExit(f"SEC connection failed at {url}. Cache retained.") from None
            finally:
                self.last = time.monotonic()
            time.sleep(2 ** (attempt + 1))

    def read(self, url):
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in HOSTS:
            raise ValueError("SEC HTTPS hosts only")
        key = sha(url.encode())
        meta, raw = self.folder / (key + ".json"), self.folder / (key + ".bin")
        if meta.exists():
            record = load(meta)
            b = raw.read_bytes()
            if record["url"] != url or record["sha256"] != sha(b):
                raise ValueError(f"SEC cache integrity failure at {url}")
        else:
            status, b = self.download(url)
            if status == 200:
                if not b or b"Request Rate Threshold Exceeded" in b or b"Undeclared Automated Tool" in b:
                    raise SystemExit(f"Empty response or SEC block at {url}. Stop and check access.")
                if parts.path.endswith(".json") or parts.netloc == "efts.sec.gov":
                    obj = json.loads(b)
                    if not isinstance(obj, dict) or "error" in obj:
                        raise ValueError(f"Unexpected SEC JSON at {url}")
            elif status != 404 or "/api/xbrl/companyfacts/" not in url:
                raise ValueError(f"Unexpected SEC response {status}")
            record = {
                "url": url,
                "file": raw.name,
                "sha256": sha(b),
                "bytes": len(b),
                "http": status,
                "retrieved_utc": datetime.now(UTC).isoformat(),
            }
            raw.write_bytes(b)
            save(meta, record)
        self.entries[url] = record
        return b

    def json(self, url):
        b = self.read(url)
        if self.entries[url]["http"] == 404:
            return {"facts": {}}
        return json.loads(b)

    def text(self, url):
        # Match Path.read_text's newline convention when replaying the sent window.
        return self.read(url).decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")

    def exhibit(self, cik, acc):
        # Names are arbitrary. Use the SEC document type, never the first filename containing "ex99".
        base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/"
        index = self.text(base + acc + "-index.html")
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr\s*>", index, re.I | re.S)
        if not rows:
            raise ValueError(f"Unrecognized SEC filing index for {acc}")
        matches = set()
        for row in rows:
            if not re.search(r"<td\b[^>]*>\s*EX-99\.0?1\s*</td", row, re.I):
                continue
            for href in re.findall(r"""href\s*=\s*["']([^'"]+)["']""", row, re.I):
                name = href.rsplit("/", 1)[-1]
                if re.fullmatch(r"[\w.-]+\.(?:html?|txt)", name, re.I):
                    matches.add(base + name)
        return next(iter(matches)) if len(matches) == 1 else None
