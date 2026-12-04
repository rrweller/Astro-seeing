"""The Paranal check panel in headless Chromium (F1 spec Testing seam 5; ticket #69).

The page's data are what the tick really writes: the Paranal world
(``paranal_tick_world``) fetches GFS and IFS runs for the Night of 1 December 2026, the
fake ESO archive answers the morning after, and the next tick's product set carries
``paranal-check.json`` with that Night, provisional. Each test serves a copy of those
products and may replace the copy's panel file with another one the back end builds
(``build_panel``), to show more Nights.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
from pathlib import Path

import pytest
from paranal_tick_world import ParanalWorld
from paranal_world import DARK, EVENING, UTC, night_record, night_records

from astroseeing.forecast.paranal import panel as panel_module
from astroseeing.forecast.schemas import validate
from astroseeing.forecast.settings import load_settings

from page_browser import Browser, PageSite, require_browser

PAGE = "/forecast/#place/paranal"
CLOCK = "2026-12-02T17:20:00Z"
CN2 = ("osborn_sarazin", "tatarskii")


def at(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def build_panel(records, **kwargs) -> dict:
    return panel_module.build_panel(records, cn2_models=CN2, refetch_after_days=3, **kwargs)


@pytest.fixture(scope="module")
def products(tmp_path_factory, ephemeris) -> Path:
    """The tick's products folder at 17:15 UTC on 2 December: the Night of the 1st is
    recorded (provisional) and its panel file is in the current set."""
    require_browser()
    root = tmp_path_factory.mktemp("paranal-page")
    publish = [(at(1, 19, 45), "ifs", at(1, 12)), (at(1, 21, 45), "gfs", at(1, 18))]
    world = ParanalWorld(root / "world", ephemeris, publish)
    try:
        world.at(at(1, 19, 45))
        world.at(at(1, 21, 45))
        # MASS stops two hours before the end of dark time; the samples of an hour differ
        seeing = {t: 0.6 + 0.05 * k for k, t in enumerate(DARK)}
        world.eso.answer(
            EVENING,
            dimm={t: v + 0.3 for t, v in seeing.items()},
            mass={t: seeing[t] for t in DARK[:-2]},
            spread=0.2,
        )
        world.at(at(2, 17, 0))
        assert world.at(at(2, 17, 15)).published
        out = root / "products"
        shutil.copytree(world.paths.products, out, ignore=shutil.ignore_patterns("places"))
    finally:
        world.close()
    return out


class Case:
    """One served copy of the products, a site and a browser."""

    def __init__(self, tmp_path: Path, products: Path):
        self.data = tmp_path / "data"
        shutil.copytree(products, self.data)
        self.site_files = tmp_path / "site"
        self.site_files.mkdir()
        (self.site_files / "version.json").write_text(json.dumps({"commit": "c" * 40}))
        self.site = PageSite(self.data, self.site_files).__enter__()
        self.browser: Browser | None = None

    def latest(self) -> dict:
        return json.loads((self.data / "latest.json").read_text())

    def panel_path(self) -> Path:
        return self.data / self.latest()["set_path"] / "paranal-check.json"

    def panel(self) -> dict:
        return json.loads(self.panel_path().read_text())

    def put_panel(self, panel: dict) -> None:
        validate(panel, "f1-paranal-check/1")
        self.panel_path().write_text(json.dumps(panel))

    def open(self, **viewport) -> Browser:
        self.browser = Browser(self.site.origin, **viewport)
        self.browser.open(PAGE, clock=CLOCK)
        return self.browser

    def close(self) -> None:
        try:
            if self.browser is not None:
                errors = self.browser.call("consoleErrors")
                self.browser.close()
                assert errors == [], errors
        finally:
            self.site.__exit__(None, None, None)


@pytest.fixture
def case(tmp_path, products):
    c = Case(tmp_path, products)
    yield c
    c.close()


def cells(b: Browser, selector: str) -> list[dict]:
    return b.eval(
        f"""[...document.querySelectorAll('#paranal-check {selector}')].map(td => ({{
            time: td.dataset.time ?? null, text: td.textContent.trim(),
            value: td.dataset.value ?? null, reason: td.dataset.reason ?? null,
            title: td.title }}))"""
    )


def text(b: Browser, selector: str) -> str:
    return b.eval(f"document.querySelector('{selector}').textContent")


def two(x: float) -> str:
    return f"{x:.2f}"


def test_the_panel_shows_last_nights_pairs_provisional_and_n_too_small_for_intervals(case):
    panel = case.panel()
    last = panel["last_night"]
    assert last["status"] == "provisional" and len(last["hours"]) == 8
    b = case.open()
    assert b.eval("document.getElementById('paranal-check').hidden") is False
    assert b.eval("document.getElementById('paranal-check').dataset.status") == "provisional"
    status = text(b, "#check-status")
    assert "Night of Tue 1 Dec" in status
    assert text(b, "#check-status strong.caution") == "provisional"
    assert "ESO is asked again 3 days after the first time" in status  # the file's number

    # -- the hourly pairs: GFS's values under ESO's, hour by hour, as the file gives them
    gfs = last["families"][0]
    free = gfs["cn2"]["osborn_sarazin"]["series"]["free_atmosphere"]
    shown = cells(b, "td[data-family=gfs][data-cn2=osborn_sarazin][data-series=free_atmosphere]"
                     "[data-time]")  # fmt: skip
    assert [c["time"] for c in shown] == last["hours"]
    assert [c["text"] for c in shown] == [two(v) for v in free["forecast"]]
    assert [float(c["value"]) for c in shown] == free["forecast"]
    # ESO's MASS: the median with the middle half of the hour's samples, then "off"
    mass = last["eso"]["MASS"]["columns"]["free_atmosphere_seeing"]
    shown = cells(b, "td[data-eso=MASS][data-column=free_atmosphere_seeing]")
    assert len(shown) == 8
    for k, c in enumerate(shown[:6]):
        assert c["text"] == f"{two(mass['median'][k])}{two(mass['q1'][k])}–{two(mass['q3'][k])}"
        assert mass["q1"][k] < mass["median"][k] < mass["q3"][k]
        assert c["title"] == "12 samples"
    assert [(c["text"], c["reason"]) for c in shown[6:]] == [("off", "monitor_off")] * 2
    assert "ESO's monitor was not measuring" in text(b, "#paranal-check .check-key")
    # IFS has a value every 3 hours: the other dark hours say why they are empty
    ifs = cells(b, "td[data-family=ifs][data-cn2=tatarskii][data-series=total_relocated]"
                   "[data-time]")  # fmt: skip
    assert [c["reason"] for c in ifs].count("off_step") == 6
    assert [c["text"] for c in ifs].count("no step") == 6
    assert "our extension of Osborn & Sarazin 2018" in b.eval(
        """[...document.querySelectorAll('#paranal-check .check-pairs tbody tr')]
            .filter(tr => tr.querySelector('td[data-family=gfs][data-cn2=tatarskii]'
                                           + '[data-series=total_relocated]'))[0]
            .querySelector('th').textContent"""
    )
    # the Night's medians over the matched hours, and how many those are
    night = text(b, "td.night-col[data-family=gfs][data-cn2=osborn_sarazin]"
                    "[data-series=free_atmosphere]")  # fmt: skip
    assert night == (f"{two(free['forecast_median'])} · ESO {two(free['eso_median'])}6 hours")

    # -- the statistics: every row says "n too small for intervals" on one Night
    rows = panel["statistics"]["rows"]
    assert len(rows) == 12
    intervals = cells(b, ".check-stats td[data-stat=intervals]")
    assert len(intervals) == 24  # hourly pairs and nightly medians
    assert {c["text"] for c in intervals} == {"n too small for intervals"}
    row = next(r for r in rows if (r["family"], r["cn2_model"], r["series"]) ==
               ("gfs", "osborn_sarazin", "free_atmosphere"))  # fmt: skip
    tr = "tr[data-family=gfs][data-cn2=osborn_sarazin][data-series=free_atmosphere]"
    assert text(b, f"{tr}[data-kind=hourly] td[data-stat=n]") == "6"
    bias = row["hourly"]["bias"]["value"]
    sign = "+" if bias > 0 else "−"
    assert text(b, f"{tr}[data-kind=hourly] td[data-stat=bias]") == f"{sign}{abs(bias):.3f}"
    assert text(b, f"{tr}[data-kind=hourly] td[data-stat=nights]") == "1 of 11 provisional"
    assert text(b, f"{tr}[data-kind=coverage] td[data-stat=counted_hours]") == "8"
    assert text(b, f"{tr}[data-kind=coverage] td[data-stat=monitor_off]") == "2"

    # -- labels, credit and the report
    labels = text(b, "#check-labels")
    assert "uncalibrated" in labels and "500 nm, zenith" in labels and "2636 m" in labels
    assert "ESO measures only while its monitors are open" in labels
    runs = text(b, "#paranal-check .check-runs")
    assert "run 18 UTC 1 Dec" in runs and "run 12 UTC 1 Dec" in runs
    assert f"{gfs['level_count']} pressure levels" in runs
    assert text(b, "#check-credit") == panel["credit"]
    href = b.eval("document.getElementById('check-report').href")
    assert href == f"{case.site.origin}/data/{case.latest()['set_path']}paranal-report.md"
    report = case.site.resolve(href.removeprefix(case.site.origin))
    assert report is not None and report.read_text().startswith("# Paranal check")
    # ESO's own terms are in the Data sources panel
    b.call("click", selector="#sources summary")
    assert "CC BY 4.0" in text(b, "#sources-list .source[data-source=eso]")

    # -- and no request left the host
    requests = b.call("requests")
    assert requests and all(not r["blocked"] for r in requests), requests
    assert all(r["url"].startswith(case.site.origin + "/") for r in requests)
    assert any(r["url"].endswith("/paranal-check.json") for r in requests)


def test_from_20_scored_nights_the_numbers_carry_intervals_and_a_final_night_says_so(
    case, ephemeris
):
    paranal = load_settings().places["paranal"]
    records = night_records(paranal, ephemeris, 21, spread=0.2, mass_off=2)
    records[-1]["status"] = "final"
    waiting = [{"night": "2026-12-22", "reason": "waiting for ESO's answer"}]
    case.put_panel(build_panel(records, waiting=waiting))
    panel = case.panel()
    b = case.open()
    assert b.eval("document.getElementById('paranal-check').dataset.status") == "final"
    # whichever of ESO's answers made it final: the day it was given, as the file says
    assert panel["last_night"]["eso"]["MASS"]["fetched_at"] == "2026-12-22T17:01:36Z"
    assert "final, scored from what ESO answered on Tue 22 Dec (3 days or more" in text(
        b, "#check-status"
    )
    assert b.eval("document.querySelector('#check-status strong.caution')") is None
    intervals = cells(b, ".check-stats td[data-stat=intervals]")
    assert {c["text"] for c in intervals} == {"90 %, bootstrap by Night"}
    row = next(r for r in panel["statistics"]["rows"] if (r["family"], r["cn2_model"],
               r["series"]) == ("gfs", "osborn_sarazin", "free_atmosphere"))  # fmt: skip
    rmse = row["hourly"]["rmse"]
    tr = "tr[data-family=gfs][data-cn2=osborn_sarazin][data-series=free_atmosphere]"
    assert text(b, f"{tr}[data-kind=hourly] td[data-stat=rmse]") == (
        f"{rmse['value']:.3f}{rmse['low']:.3f} to {rmse['high']:.3f}"
    )
    assert text(b, f"{tr}[data-kind=hourly] td[data-stat=nights]") == "21 of 21"
    assert text(b, "#check-nights") == "Recorded so far: 21 Nights, 0 of them provisional."
    assert text(b, "#check-waiting") == (
        "Nights without a record: Tue 22 Dec (waiting for ESO's answer)."
    )
    assert b.eval("document.getElementById('check-report')") is None  # no report yet


def test_the_run_used_is_named_complete_or_still_arriving(case, ephemeris):
    """GFS's 18z run was complete at sunset in the tick's own file; in a Night where no
    run was, the newest one is named with the steps it had."""
    b = case.open()
    gfs = text(b, "#paranal-check .check-runs li[data-family=gfs]")
    assert "run 18 UTC 1 Dec, its newest that had every step for this Night's dark time by " in gfs
    assert "complete at sunset" not in gfs  # the run itself may still have been arriving
    assert b.eval("document.querySelector('.check-runs li[data-family=gfs]').dataset.run") == (
        "used"
    )
    paranal = load_settings().places["paranal"]
    case.put_panel(build_panel([night_record(EVENING, paranal, ephemeris, gfs_arriving=True)]))
    b = case.open()
    gfs = text(b, "#paranal-check .check-runs li[data-family=gfs]")
    assert "run 18 UTC 1 Dec, which had 9 steps by sunset" in gfs
    assert "but not every one for this Night's dark time" in gfs
    assert "no run under 24 hours old had them all, so it is scored on the steps it had" in gfs
    assert b.eval("document.querySelector('.check-runs li[data-family=gfs]').dataset.run") == (
        "partial"
    )


def test_a_stale_run_and_a_missing_run_are_named_as_such(case, ephemeris):
    """GFS's newest run at sunset was 35 h old and IFS had none: neither is described as
    a run that was used, and their hours say why they are empty."""
    paranal = load_settings().places["paranal"]
    record = night_record(EVENING, paranal, ephemeris, gfs_hours=(-12,), ifs=False)
    case.put_panel(build_panel([record]))
    b = case.open()
    gfs = text(b, "#paranal-check .check-runs li[data-family=gfs]")
    assert "run 12 UTC 30 Nov, its newest fetched by sunset" in gfs
    assert "was more than 24 hours old by then: stale, so it is not used" in gfs
    assert "pressure levels" not in gfs
    assert b.eval("document.querySelector('.check-runs li[data-family=gfs]').dataset.run") == (
        "stale_run"
    )
    ifs = text(b, "#paranal-check .check-runs li[data-family=ifs]")
    assert "no run was fetched by sunset" in ifs and "run 1" not in ifs
    shown = cells(b, "td[data-family=gfs][data-cn2=osborn_sarazin][data-series=free_atmosphere]"
                     "[data-time]")  # fmt: skip
    assert {(c["text"], c["reason"]) for c in shown} == {("stale", "stale_run")}
    assert "more than 24 hours old at sunset" in shown[0]["title"]
    shown = cells(b, "td[data-family=ifs][data-cn2=osborn_sarazin][data-series=total][data-time]")
    assert {(c["text"], c["reason"]) for c in shown} == {("no run", "no_run")}


def test_nights_without_a_record_beyond_those_listed_are_counted(case, ephemeris):
    paranal = load_settings().places["paranal"]
    record = night_record(EVENING, paranal, ephemeris)
    first = dt.date(2026, 12, 2)
    waiting = [
        {"night": (first + dt.timedelta(days=k)).isoformat(), "reason": "waiting for ESO's answer"}
        for k in range(32)
    ]
    case.put_panel(build_panel([record], waiting=waiting))
    b = case.open()
    shown = text(b, "#check-waiting")
    assert shown.startswith("Nights without a record: Fri 4 Dec (waiting for ESO's answer); ")
    assert shown.endswith("; and 2 earlier Nights, listed in the report.")


def test_a_panel_file_the_page_cannot_draw_does_not_take_the_forecast_down(case):
    panel = case.panel()
    panel["last_night"]["families"] = None  # not the file the page knows
    case.panel_path().write_text(json.dumps(panel))
    b = case.open()
    assert b.eval("document.body.dataset.state") == "ready"
    assert b.eval("document.getElementById('paranal-check').hidden") is True
    assert b.eval("document.getElementById('paranal-check').children.length") == 0
    assert b.eval("document.querySelectorAll('#hours tbody tr').length") > 0
    assert b.eval("document.getElementById('verdict').hidden") is False


def test_the_panel_shows_only_on_its_own_place_and_not_without_a_file(case):
    panel = case.panel()
    case.put_panel({**panel, "place": "kongsberg"})  # another place's panel
    b = case.open()
    assert b.eval("document.getElementById('paranal-check').hidden") is True
    assert b.eval("document.getElementById('paranal-check').children.length") == 0
    b.close()
    case.browser = None
    # a set from before the first recorded Night has no panel file at all
    latest = case.latest()
    del latest["paranal_check"]
    (case.data / "latest.json").write_text(json.dumps(latest))
    b = case.open()
    assert b.eval("document.getElementById('paranal-check').hidden") is True
    assert not any(r["url"].endswith("/paranal-check.json") for r in b.call("requests"))


def test_a_panel_file_that_cannot_be_read_does_not_take_the_forecast_down(case):
    case.panel_path().unlink()  # latest.json still names it
    b = case.open()
    assert b.eval("document.getElementById('paranal-check').hidden") is True
    assert b.eval("document.querySelectorAll('#hours tbody tr').length") > 0
    assert b.eval("document.getElementById('verdict').hidden") is False
    errors = b.call("consoleErrors")
    b.close()
    case.browser = None
    assert len(errors) == 1 and "404" in errors[0], errors  # the browser's own line


def test_the_panel_fits_a_phone(case):
    b = case.open(width=390, height=844, scale=2, touch=True)
    assert b.eval("document.documentElement.scrollWidth") <= 390
    assert b.eval("document.getElementById('paranal-check').hidden") is False


# -- the PR's screenshots -------------------------------------------------------------------


@pytest.mark.skipif(
    not os.environ.get("ASTRO_PAGE_SCREENSHOTS"), reason="only for the PR's screenshots"
)
@pytest.mark.parametrize("width", [1440, 390])
def test_screenshots(case, width):
    """The PR's screenshots (ticket #69): ``ASTRO_PAGE_SCREENSHOTS=<folder>``."""
    folder = Path(os.environ["ASTRO_PAGE_SCREENSHOTS"])
    folder.mkdir(parents=True, exist_ok=True)
    phone = width == 390
    b = case.open(width=width, height=844 if phone else 900, scale=2, touch=phone)
    box = b.eval(
        """(() => { const r = document.getElementById('paranal-check').getBoundingClientRect();
            return { x: 0, y: r.top + window.scrollY - 12,
                     width: document.documentElement.clientWidth, height: r.height + 24 }; })()"""
    )
    name = "phone-390" if phone else "desktop-1440"
    b.call("screenshot", path=str(folder / f"paranal-check-{name}.png"), fullPage=True, clip=box)
