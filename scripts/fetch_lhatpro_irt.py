"""Fetch radiometer 1's once-a-second zenith sky temperature for the nights of 2021,
2023 and 2025 (roadmap K10c, ticket #138, D122; Riley's approval of 2026-12-11).

Usage:
    python -I scripts/fetch_lhatpro_irt.py [--years 2021,2023,2025] [--plan-only]

One request per Night, for 22:00-11:00 UTC (every dark hour at Paranal in every season,
night only), table ``paranal-lhatpro-irt-1`` of ``configs/eso.yaml``, through the ESO
fetcher: anonymous, generic client name, requests at least ``min_interval_s`` apart,
each answer written once under $ASTRO_DATA_ROOT/validation/eso-asm/ and recorded in the
manifest. A Night already stored is skipped, so a rerun resumes. The first failure stops
the run; what was stored stays recorded.

The Nights of a year are those whose evening is 31 December of the year before to 30
December, so every 00-08 UTC hour of the year is covered.
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import sys

from astroseeing.cli import _eso_fetcher
from astroseeing.paths import Paths

TABLE = "paranal-lhatpro-irt-1"
START_UTC = dt.time(22, 0)
SPAN = dt.timedelta(hours=13)

log = logging.getLogger("fetch_lhatpro_irt")


def spans(year: int) -> list[tuple[dt.date, dt.datetime, dt.datetime]]:
    """(evening, start, end) for each Night of ``year``: 22:00 UTC on the evening's date
    to 11:00 UTC the next day."""
    out = []
    day = dt.date(year - 1, 12, 31)
    while day <= dt.date(year, 12, 30):
        start = dt.datetime.combine(day, START_UTC, dt.UTC)
        out.append((day, start, start + SPAN))
        day += dt.timedelta(days=1)
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--years", default="2021,2023,2025")
    p.add_argument("--plan-only", action="store_true")
    a = p.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)sZ %(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("astroseeing.download.eso").setLevel(logging.ERROR)
    fetcher = _eso_fetcher(Paths.from_env())
    todo = [s for y in a.years.split(",") for s in spans(int(y))]
    done = skipped = 0
    total_bytes = 0
    for evening, start, end in todo:
        if fetcher.history(TABLE, start, end):
            skipped += 1
            continue
        if a.plan_only:
            continue
        got = fetcher.fetch(TABLE, start, end, label=f"night-{evening}", purpose="k10c")
        done += 1
        total_bytes += got.record.bytes
        log.info("%s: %d rows, %d bytes -> %s", evening, got.rows.rows, got.record.bytes, got.path)
    log.info(
        "nights: %d planned, %d fetched (%d bytes), %d already stored",
        len(todo),
        done,
        total_bytes,
        skipped,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
