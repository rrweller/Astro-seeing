"""scripts/tmt_login_check.py: the env-file format, the status mapping, no redirects, and
that nothing it prints contains the login (K3, ticket #14). No network: the request is faked."""

from __future__ import annotations

import importlib.util
import io
import urllib.error
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "tmt_login_check.py"
_spec = importlib.util.spec_from_file_location("tmt_login_check", SCRIPT)
tlc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tlc)

USER = "  k3 user "
PASSWORD = 'p=a$s"s \\ #w '


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "tmt.env"
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)
    return path


def test_read_env_keeps_values_raw(tmp_path):
    path = _write(tmp_path, f"# comment\nTMT_USER=old\nTMT_USER={USER}\nTMT_PASSWORD={PASSWORD}\n")
    assert tlc.read_env(path) == {"TMT_USER": USER, "TMT_PASSWORD": PASSWORD}


def test_read_env_skips_lines_without_equals(tmp_path):
    assert tlc.read_env(_write(tmp_path, "junk\n\nA=1\n")) == {"A": "1"}


@pytest.mark.parametrize(
    ("status", "code"),
    [(200, 0), (204, 0), (404, 0), (401, 1), (403, 1), (301, 2), (302, 2), (500, 2)],
)
def test_classify(status, code):
    assert tlc.classify(status)[0] == code


def test_authorization_is_never_redirected(monkeypatch):
    seen = {}

    class FakeOpener:
        def open(self, request, timeout):
            seen["headers"] = dict(request.headers)
            seen["unredirected"] = dict(request.unredirected_hdrs)
            raise urllib.error.HTTPError(request.full_url, 302, "Found", {}, io.BytesIO())

    def fake_build_opener(*handlers):
        seen["handlers"] = handlers
        return FakeOpener()

    monkeypatch.setattr(tlc.urllib.request, "build_opener", fake_build_opener)
    assert tlc.fetch_status("u", "p") == 302
    assert tlc._NoRedirect in seen["handlers"]
    assert "Authorization" in seen["unredirected"]
    # A redirect copies request.headers (never unredirected_hdrs): the login must not be there.
    assert "Authorization" not in seen["headers"]


@pytest.mark.parametrize("status", [200, 401, 302])
def test_main_never_prints_the_login(tmp_path, monkeypatch, capsys, status):
    path = _write(tmp_path, f"TMT_USER={USER}\nTMT_PASSWORD={PASSWORD}\n")
    monkeypatch.setenv("TMT_ENV_FILE", str(path))
    monkeypatch.setattr(tlc, "fetch_status", lambda u, p: status)
    code = tlc.main()
    out = capsys.readouterr()
    assert code == tlc.classify(status)[0]
    for text in (out.out, out.err):
        assert USER.strip() not in text and PASSWORD.strip() not in text


def test_main_network_error_prints_only_the_type(tmp_path, monkeypatch, capsys):
    path = _write(tmp_path, f"TMT_USER={USER}\nTMT_PASSWORD={PASSWORD}\n")
    monkeypatch.setenv("TMT_ENV_FILE", str(path))

    def boom(u, p):
        raise urllib.error.URLError(f"failed for {u}:{p}")

    monkeypatch.setattr(tlc, "fetch_status", boom)
    assert tlc.main() == tlc.EXIT_PROBLEM
    out = capsys.readouterr().out
    assert "URLError" in out and PASSWORD.strip() not in out


def test_main_missing_file_and_missing_key(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TMT_ENV_FILE", str(tmp_path / "none"))
    assert tlc.main() == tlc.EXIT_PROBLEM
    monkeypatch.setenv("TMT_ENV_FILE", str(_write(tmp_path, "TMT_USER=x\n")))
    assert tlc.main() == tlc.EXIT_PROBLEM
    assert "TMT_PASSWORD" in capsys.readouterr().out
