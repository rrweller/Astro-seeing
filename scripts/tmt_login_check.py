"""Check that the TMT site-testing login works, without showing it (roadmap K3, ticket #14).

Reads ``TMT_USER`` and ``TMT_PASSWORD`` from the env file that ``scripts/tmt_login_wizard.sh``
writes (default ``/root/.config/astro/tmt.env``; override with ``TMT_ENV_FILE``), makes one
authenticated GET of TMT's data page (HTTP Basic auth) and prints only the outcome and the
HTTP status. It never prints, logs or stores the values, nor the page it gets back.

The env file holds raw ``KEY=VALUE`` lines, not shell syntax: everything after the first
``=`` is the value, with no quoting. Standard library only, so it runs with plain
``python3`` as well as ``pixi run python``.

    python3 scripts/tmt_login_check.py   # exit 0: login OK; 1: refused; 2: file or network
"""

from __future__ import annotations

import base64
import os
import stat
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_ENV_FILE = Path("/root/.config/astro/tmt.env")
# The data pages sit behind HTTP Basic auth (realm "Password Protected Area"; seen
# 2026-12-11: unauthenticated GET answers 401). The registration page is public.
CHECK_URL = "https://sitedata.tmt.org/Data/index.html"
USER_AGENT = "astro-seeing-research-client/1.0"
KEYS = ("TMT_USER", "TMT_PASSWORD")


def read_env(path: Path) -> dict[str, str]:
    """Raw KEY=VALUE lines; blank lines and ``#`` comments skipped; the last line wins."""
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value
    return values


def main() -> int:
    path = Path(os.environ.get("TMT_ENV_FILE", DEFAULT_ENV_FILE))
    if not path.is_file():
        print(f"no env file at {path}: run scripts/tmt_login_wizard.sh first")
        return 2
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        print(f"warning: {path} has mode {mode:o}; expected 600 (chmod 600 {path})")
    values = read_env(path)
    missing = [k for k in KEYS if not values.get(k)]
    if missing:
        print(f"{path} lacks a value for: {', '.join(missing)}")
        return 2

    token = base64.b64encode(f"{values['TMT_USER']}:{values['TMT_PASSWORD']}".encode()).decode()
    request = urllib.request.Request(
        CHECK_URL, headers={"Authorization": f"Basic {token}", "User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.status
    except urllib.error.HTTPError as err:
        status = err.code
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        # The reason names the host or the socket error, never the request headers.
        print(f"could not reach {CHECK_URL}: {type(err).__name__}")
        return 2

    if status == 200:
        print(f"TMT login OK (HTTP {status} from {CHECK_URL})")
        return 0
    if status in (401, 403):
        print(f"TMT login refused (HTTP {status}): check the username and password")
        return 1
    print(f"unexpected answer (HTTP {status} from {CHECK_URL})")
    return 2


if __name__ == "__main__":
    sys.exit(main())
