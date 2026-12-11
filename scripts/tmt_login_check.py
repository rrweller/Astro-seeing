"""Check that the TMT site-testing login works, without showing it (roadmap K3, ticket #14).

Reads ``TMT_USER`` and ``TMT_PASSWORD`` from the env file that ``scripts/tmt_login_wizard.sh``
writes (default ``/root/.config/astro/tmt.env``; override with ``TMT_ENV_FILE``), makes one
authenticated GET of TMT's data page (HTTP Basic auth) and prints only the outcome and the
HTTP status. It never prints, logs or stores the values, nor the page it gets back.

The env file holds raw ``KEY=VALUE`` lines, not shell syntax: everything after the first
``=`` is the value, with no quoting, so never ``source`` it or load it with a dotenv parser.
Standard library only, so it runs with plain ``python3`` (outside the pixi environment,
e.g. from the wizard in a fresh terminal) as well as ``pixi run python``.

    python3 scripts/tmt_login_check.py

Exit codes: 0 login accepted; 1 login refused; 2 no usable env file, network problem or an
unexpected answer (including any redirect, which is never followed).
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
# 2026-12-11: an unauthenticated GET answers 401). TMT's home page links this page.
CHECK_URL = "https://sitedata.tmt.org/Data/index.html"
USER_AGENT = "astro-seeing-research-client/1.0"
KEYS = ("TMT_USER", "TMT_PASSWORD")

EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_PROBLEM = 2


def read_env(path: Path) -> dict[str, str]:
    """Raw ``KEY=VALUE`` lines; the last line for a key wins.

    Same rule as the wizard's ``grep "^KEY="``: the key is everything before the first
    ``=`` (not trimmed), the value everything after it (not trimmed or unquoted). Lines
    without ``=`` and lines starting with ``#`` are skipped.
    """
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value
    return values


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: the answer is reported as unexpected instead."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def classify(status: int) -> tuple[int, str]:
    """Exit code and message for an HTTP status from the check page."""
    if 200 <= status < 300:
        return EXIT_OK, f"TMT login OK (HTTP {status} from {CHECK_URL})"
    if status in (401, 403):
        return EXIT_REFUSED, f"TMT login refused (HTTP {status}): check the username and password"
    if status == 404:
        # Basic auth is checked before the file is looked up, so 404 means the login was
        # accepted and only the page has moved.
        return EXIT_OK, f"TMT login accepted (HTTP 404: {CHECK_URL} has moved; update CHECK_URL)"
    return EXIT_PROBLEM, f"unexpected answer (HTTP {status} from {CHECK_URL})"


def fetch_status(user: str, password: str) -> int:
    """One GET of CHECK_URL with Basic auth; the response body is never read."""
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    request = urllib.request.Request(CHECK_URL, headers={"User-Agent": USER_AGENT})
    # Unredirected: urllib would otherwise copy the header onto a redirect's new request.
    request.add_unredirected_header("Authorization", f"Basic {token}")
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=30) as response:
            return response.status
    except urllib.error.HTTPError as err:
        return err.code


def main() -> int:
    path = Path(os.environ.get("TMT_ENV_FILE", DEFAULT_ENV_FILE))
    if not path.is_file():
        print(f"no env file at {path}: run scripts/tmt_login_wizard.sh first")
        return EXIT_PROBLEM
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        print(f"warning: {path} has mode {mode:o}; expected 600 (chmod 600 {path})")
    values = read_env(path)
    missing = [k for k in KEYS if not values.get(k)]
    if missing:
        print(f"{path} lacks a value for: {', '.join(missing)}")
        return EXIT_PROBLEM
    try:
        status = fetch_status(values["TMT_USER"], values["TMT_PASSWORD"])
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        # Only the error's type: never anything that could echo the request.
        print(f"could not reach {CHECK_URL}: {type(err).__name__}")
        return EXIT_PROBLEM
    code, message = classify(status)
    print(message)
    return code


if __name__ == "__main__":
    sys.exit(main())
