"""Forecast settings: the one file (``configs/forecast.yaml``) every forecast part reads.

``load_settings()`` parses and validates the file into frozen dataclasses and refuses
anything it can't vouch for: a missing value, an unknown key (a typo would otherwise
be ignored), a wrong type, or settings that contradict each other. Nothing has a
default in code, so the file alone says what ran, and ``ForecastSettings.config_hash``
(SHA-256 of the file's data as canonical JSON) identifies it in every product's
provenance.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

from astroseeing.config import config_dir
from astroseeing.provenance import DEM_ATTRIBUTION, config_hash

SCHEMA = "forecast-settings/1"

#: Fog signals a model can carry, in RunFields' vocabulary (D49 item 3).
FOG_SIGNALS = ("fog_fraction_pct", "visibility_m", "weather_code", "dewpoint_depression_2m_k")


class SettingsError(ValueError):
    """The forecast settings file is missing a value, has an unknown one, or is inconsistent."""


@dataclass(frozen=True)
class Host:
    name: str
    url: str
    max_requests_per_s: float | None


@dataclass(frozen=True)
class Hosts:
    main: Host
    fallback: Host | None


@dataclass(frozen=True)
class Grid:
    """A model's native grid: regular lat-lon (spacing in degrees), Lambert (km), or an
    ICON triangular grid (``icon_native``: ICON-EU as DWD publishes it since 2026-12-01,
    identified by DWD's grid number and its cell count, with no spacing)."""

    kind: str  # "regular_latlon", "lambert" or "icon_native"
    spacing: float | None  # None for icon_native
    units: str  # "deg", "km", or "cells" for icon_native
    number: int | None = None  # icon_native: DWD's grid number (GRIB ``numberOfGridUsed``)
    points: int | None = None  # icon_native: the number of cells in every field


@dataclass(frozen=True)
class Model:
    """One forecast model version and what its runs must contain (spec Module 1)."""

    id: str
    name: str
    family: str
    regional: bool
    runs_utc: tuple[int, ...]
    steps_h: tuple[int, ...]
    publish_delay_h: float
    online_window_h: float
    hosts: Hosts
    grid: Grid
    pressure_levels_hpa: tuple[float, ...]  # bottom → top
    level_cloud: bool
    fog_signals: tuple[str, ...]

    @property
    def level_count(self) -> int:
        return len(self.pressure_levels_hpa)


@dataclass(frozen=True)
class Box:
    west: float
    east: float
    south: float
    north: float

    def contains(self, lat: float, lon: float) -> bool:
        return self.south <= lat <= self.north and self.west <= lon <= self.east


@dataclass(frozen=True)
class Area:
    id: str
    box: Box
    models: tuple[str, ...]
    map_grid_deg: float  # the map's own regular lattice (D129): multiples of this inside the box


@dataclass(frozen=True)
class Posting:
    """The GLO-30 grid posting a height was read at: its row and column in the tile,
    and its position."""

    row: int
    col: int
    lat: float
    lon: float


@dataclass(frozen=True)
class PlaceHeight:
    """A saved place's ground height (GLO-30), and where the number came from.

    Only a ``glo30`` height (written by ``astro forecast place-height``) counts as looked
    up; it carries its tile, the tile's SHA-256, the posting read and the Copernicus DEM
    credit line. A ``hand-entered`` one has those null, and the tick refuses it.
    """

    metres: float
    source: str  # "hand-entered" or "glo30"
    tile: str | None
    sha256: str | None
    posting: Posting | None
    attribution: str | None


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    lat: float
    lon: float
    time_zone: str
    area: str
    height: PlaceHeight | None
    published_height_m: float | None  # a published height to compare with, if any


@dataclass(frozen=True)
class PlaceHeights:
    """Where saved places' heights are looked up, and when a lookup is flagged."""

    dem: Host  # the public GLO-30 bucket
    flag_published_difference_m: float


@dataclass(frozen=True)
class CloudClasses:
    clear_max_pct: float
    some_cloud_max_pct: float


@dataclass(frozen=True)
class RunRules:
    stale_after_h: float
    late_after_delay_h: float
    abandon_before_window_end_h: float
    file_retries: int
    retry_spacing_min: float
    fallback_after_main_failed_h: float
    # how long a tick may go on starting downloads (ticket #159, D132): in all, and for
    # one model in one area
    tick_fetch_budget_s: float
    model_fetch_budget_s: float
    # each area's share of the tick (ticket #163, D133): the time an area may start
    # downloads once the tick reaches it, kept back from the areas before it
    area_fetch_reserve_s: float


@dataclass(frozen=True)
class Alerts:
    no_complete_run_h: float
    no_tick_h: float
    paranal_behind_h: float  # "Paranal check behind" (D90 item 15)
    staging_min_free_gb: float
    served_latest_url: str  # the page's latest.json as served (D52 item 10)


@dataclass(frozen=True)
class Eso:
    """When ESO is asked for a Night of the Paranal check (D54 item 8, D90 items 7-8):
    the daily fetch time, the days to the re-fetch, the days of full retries from the
    first fetch time (one try a day after them), and the days after which a Night with
    no final record is closed."""

    fetch_time_utc: str
    refetch_after_days: int
    full_retry_days: int
    close_after_days: int


@dataclass(frozen=True)
class PlaceStores:
    """The per-place daily stores on ``/data`` (D51 item 12, ticket #59): how long a call
    to the NAS may take before it counts as hung, and how many finalised days stay on
    the SSD as well."""

    nas_timeout_s: float
    ssd_keep_days: int


@dataclass(frozen=True)
class ForecastSettings:
    models: Mapping[str, Model]
    areas: Mapping[str, Area]
    default_place: str
    places: Mapping[str, Place]
    place_heights: PlaceHeights
    cloud_classes: CloudClasses
    run_rules: RunRules
    alerts: Alerts
    eso: Eso
    place_stores: PlaceStores
    config_hash: str
    raw: Mapping[str, Any]  # the file's data, as hashed: treat as read-only


def default_settings_path() -> Path:
    return Path(str(config_dir() / "forecast.yaml"))


def load_settings(path: Path | None = None) -> ForecastSettings:
    """Load and validate the forecast settings (default: ``<config dir>/forecast.yaml``)."""
    path = Path(path) if path is not None else default_settings_path()
    try:
        raw = yaml.safe_load(path.read_text())
    except yaml.YAMLError as e:
        raise SettingsError(f"forecast settings {path}: not valid YAML: {e}") from e
    return _parse_settings(raw, source=str(path))


def _parse_settings(raw: Any, source: str) -> ForecastSettings:
    """Validate loaded settings data; ``source`` names the file in error messages."""
    root = _Node(raw, "", source)
    root.text("schema", allowed=(SCHEMA,))
    models = {mid: _model(mid, node) for mid, node in root.map("models").items()}
    areas = {aid: _area(aid, node, models) for aid, node in root.map("areas").items()}
    places = {pid: _place(pid, node, areas) for pid, node in root.map("places").items()}
    default_place = root.text("default_place", allowed=tuple(places))
    ph = root.node("place_heights")
    place_heights = PlaceHeights(
        dem=_host(ph.node("dem")),
        flag_published_difference_m=ph.number("flag_published_difference_m", positive=True),
    )
    ph.done()
    cc = root.node("cloud_classes")
    cloud = CloudClasses(cc.number("clear_max_pct"), cc.number("some_cloud_max_pct"))
    if not 0 <= cloud.clear_max_pct < cloud.some_cloud_max_pct <= 100:
        raise cc.error("needs 0 <= clear_max_pct < some_cloud_max_pct <= 100")
    cc.done()
    rr = root.node("run_rules")
    run_rules = RunRules(
        stale_after_h=rr.number("stale_after_h", positive=True),
        late_after_delay_h=rr.number("late_after_delay_h", positive=True),
        abandon_before_window_end_h=rr.number("abandon_before_window_end_h", positive=True),
        file_retries=rr.integer("file_retries", minimum=1),
        retry_spacing_min=rr.number("retry_spacing_min", positive=True),
        fallback_after_main_failed_h=rr.number("fallback_after_main_failed_h", positive=True),
        tick_fetch_budget_s=rr.number("tick_fetch_budget_s", positive=True),
        model_fetch_budget_s=rr.number("model_fetch_budget_s", positive=True),
        area_fetch_reserve_s=rr.number("area_fetch_reserve_s"),
    )
    if run_rules.model_fetch_budget_s > run_rules.tick_fetch_budget_s:
        raise rr.error("needs model_fetch_budget_s <= tick_fetch_budget_s")
    if run_rules.area_fetch_reserve_s < 0:
        raise rr.error("needs area_fetch_reserve_s >= 0")
    rr.done()
    al = root.node("alerts")
    alerts = Alerts(
        no_complete_run_h=al.number("no_complete_run_h", positive=True),
        no_tick_h=al.number("no_tick_h", positive=True),
        paranal_behind_h=al.number("paranal_behind_h", positive=True),
        staging_min_free_gb=al.number("staging_min_free_gb", positive=True),
        served_latest_url=al.text("served_latest_url"),
    )
    if not re.fullmatch(r"https?://\S+", alerts.served_latest_url):
        raise al.error(
            f"served_latest_url must be an http(s) URL, got {alerts.served_latest_url!r}"
        )
    al.done()
    es = root.node("eso")
    eso = Eso(
        fetch_time_utc=es.text("fetch_time_utc"),
        refetch_after_days=es.integer("refetch_after_days", minimum=1),
        full_retry_days=es.integer("full_retry_days", minimum=1),
        close_after_days=es.integer("close_after_days", minimum=1),
    )
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", eso.fetch_time_utc):
        raise es.error(f"fetch_time_utc must be HH:MM (UTC), got {eso.fetch_time_utc!r}")
    if eso.full_retry_days <= eso.refetch_after_days:
        raise es.error(
            f"full_retry_days ({eso.full_retry_days}) must be more than refetch_after_days "
            f"({eso.refetch_after_days}): the re-fetch gets full retries too"
        )
    if eso.close_after_days <= eso.full_retry_days:
        raise es.error(
            f"close_after_days ({eso.close_after_days}) must be more than full_retry_days "
            f"({eso.full_retry_days})"
        )
    es.done()
    ps = root.node("place_stores")
    place_stores = PlaceStores(
        nas_timeout_s=ps.number("nas_timeout_s", positive=True),
        ssd_keep_days=ps.integer("ssd_keep_days", minimum=1),
    )
    ps.done()
    root.done()
    fetched = {p.area for p in places.values()}  # the tick fetches only these areas
    kept_back = run_rules.area_fetch_reserve_s * (len(fetched) - 1)
    if kept_back >= run_rules.tick_fetch_budget_s:
        raise rr.error(
            f"area_fetch_reserve_s ({run_rules.area_fetch_reserve_s:g}) x {len(fetched) - 1} "
            f"later area(s) leaves the first area no time of tick_fetch_budget_s "
            f"({run_rules.tick_fetch_budget_s:g})"
        )
    return ForecastSettings(
        models=models,
        areas=areas,
        default_place=default_place,
        places=places,
        place_heights=place_heights,
        cloud_classes=cloud,
        run_rules=run_rules,
        alerts=alerts,
        eso=eso,
        place_stores=place_stores,
        config_hash=config_hash(raw),
        raw=raw,
    )


def _model(mid: str, n: _Node) -> Model:
    runs = n.seq("runs_utc", int)
    if not runs or any(not 0 <= h <= 23 for h in runs) or list(runs) != sorted(set(runs)):
        raise n.error("runs_utc must be distinct UTC hours 0-23, in order")
    st = n.node("steps")
    first, last = st.integer("first_h", minimum=0), st.integer("last_h")
    every = st.integer("every_h", minimum=1)
    if last < first:
        raise st.error("last_h must not be before first_h")
    st.done()
    hosts_n = n.node("hosts")
    fallback = hosts_n.node("fallback", nullable=True)
    hosts = Hosts(_host(hosts_n.node("main")), _host(fallback) if fallback else None)
    hosts_n.done()
    ex = n.node("expected")
    g = ex.node("grid")
    kind = g.text("kind", allowed=("regular_latlon", "lambert", "icon_native"))
    if kind == "icon_native":
        grid = Grid(kind, None, "cells", g.integer("grid_number", minimum=1),
                    g.integer("points", minimum=1))  # fmt: skip
    else:
        units = "deg" if kind == "regular_latlon" else "km"
        grid = Grid(kind, g.number(f"spacing_{units}", positive=True), units)
    g.done()
    levels = ex.seq("pressure_levels_hpa", (int, float))
    if not levels or any(b <= a for a, b in zip(levels[1:], levels, strict=False)):
        raise ex.error("pressure_levels_hpa must be strictly decreasing (bottom → top)")
    level_cloud = ex.flag("level_cloud")
    fog = ex.seq("fog_signals", str)
    unknown = sorted(set(fog) - set(FOG_SIGNALS))
    if unknown:
        raise ex.error(f"unknown fog signal(s) {unknown}; known: {list(FOG_SIGNALS)}")
    ex.done()
    model = Model(
        id=mid,
        name=n.text("name"),
        family=n.text("family"),
        regional=n.flag("regional"),
        runs_utc=runs,
        steps_h=tuple(range(first, last + 1, every)),
        publish_delay_h=n.number("publish_delay_h", positive=True),
        online_window_h=n.number("online_window_h", positive=True),
        hosts=hosts,
        grid=grid,
        pressure_levels_hpa=tuple(float(p) for p in levels),
        level_cloud=level_cloud,
        fog_signals=fog,
    )
    n.done()
    return model


def _host(n: _Node) -> Host:
    url = n.text("url")
    if not re.fullmatch(r"https://[^/\s]+", url):
        raise n.error(f"url must be https://<host> with no path, got {url!r}")
    rate = n.get("max_requests_per_s", (int, float), nullable=True)
    if rate is not None and rate <= 0:
        raise n.error("max_requests_per_s must be positive or null")
    host = Host(n.text("name"), url, None if rate is None else float(rate))
    n.done()
    return host


def _area(aid: str, n: _Node, models: Mapping[str, Model]) -> Area:
    b = n.node("box")
    box = Box(b.number("west"), b.number("east"), b.number("south"), b.number("north"))
    if not (-180 <= box.west < box.east <= 180 and -90 <= box.south < box.north <= 90):
        raise b.error("needs -180 <= west < east <= 180 and -90 <= south < north <= 90")
    b.done()
    area_models = n.seq("models", str)
    unknown = sorted(set(area_models) - set(models))
    if unknown or not area_models:
        raise n.error(f"models must name configured models; unknown: {unknown}")
    spacing = n.number("map_grid_deg")
    if spacing <= 0:
        raise n.error("map_grid_deg must be positive")
    n.done()
    return Area(aid, box, area_models, spacing)


def _place(pid: str, n: _Node, areas: Mapping[str, Area]) -> Place:
    tz = n.text("time_zone")
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError) as e:
        raise n.error(f"time_zone {tz!r} is not an IANA time zone") from e
    area = n.text("area", allowed=tuple(areas))
    lat, lon = n.number("lat"), n.number("lon")
    if not areas[area].box.contains(lat, lon):
        raise n.error(f"({lat}, {lon}) lies outside area {area!r}")
    h = n.node("height", nullable=True)
    height = None if h is None else _place_height(h)
    published = n.get("published_height_m", (int, float), nullable=True)
    place = Place(pid, n.text("name"), lat, lon, tz, area, height,
                  None if published is None else float(published))  # fmt: skip
    n.done()
    return place


def _place_height(h: _Node) -> PlaceHeight:
    p = h.node("posting", nullable=True)
    posting = None
    if p is not None:
        posting = Posting(p.integer("row", minimum=0), p.integer("col", minimum=0),
                          p.number("lat"), p.number("lon"))  # fmt: skip
        p.done()
    height = PlaceHeight(
        metres=h.number("metres"),
        source=h.text("source", allowed=("hand-entered", "glo30")),
        tile=h.get("tile", str, nullable=True),
        sha256=h.get("sha256", str, nullable=True),
        posting=posting,
        attribution=h.get("attribution", str, nullable=True),
    )
    if height.source == "glo30":
        if not (height.tile and height.sha256 and height.posting and height.attribution):
            raise h.error("a GLO-30 height needs its tile, sha256, posting and attribution")
        if height.attribution != DEM_ATTRIBUTION:
            raise h.error("attribution must be the Copernicus DEM wording (RESEARCH §7)")
        if not re.fullmatch(r"[0-9a-f]{64}", height.sha256):
            raise h.error(f"sha256 must be 64 hex digits, got {height.sha256!r}")
    h.done()
    return height


class _Node:
    """One mapping in the settings, read key by key so leftovers can be refused."""

    def __init__(self, data: Any, path: str, source: str):
        self.path, self.source = path, source
        if not isinstance(data, Mapping):
            raise self.error(f"must be a mapping, got {type(data).__name__}")
        self.data, self.seen = data, set()

    def error(self, msg: str) -> SettingsError:
        return SettingsError(f"{self.source}: {self.path or '(top level)'}: {msg}")

    def _key(self, key: str) -> str:
        return f"{self.path}.{key}" if self.path else key

    def get(self, key: str, types: type | tuple[type, ...], nullable: bool = False) -> Any:
        self.seen.add(key)
        if key not in self.data:
            raise SettingsError(f"{self.source}: missing required value {self._key(key)}")
        value = self.data[key]
        if value is None and nullable:
            return None
        if isinstance(value, bool) and bool not in _as_tuple(types):
            value_ok = False  # YAML true/false is not a number
        else:
            value_ok = isinstance(value, types)
        if not value_ok:
            raise SettingsError(
                f"{self.source}: {self._key(key)} must be {_type_names(types)}"
                f"{' or null' if nullable else ''}, got {value!r}"
            )
        return value

    def text(self, key: str, allowed: tuple[str, ...] | None = None) -> str:
        value = self.get(key, str)
        if allowed is not None and value not in allowed:
            raise SettingsError(f"{self.source}: {self._key(key)} is {value!r}; one of {allowed}")
        return value

    def number(self, key: str, positive: bool = False) -> float:
        value = float(self.get(key, (int, float)))
        if positive and not value > 0:
            raise SettingsError(f"{self.source}: {self._key(key)} must be positive")
        return value

    def integer(self, key: str, minimum: int | None = None) -> int:
        value = self.get(key, int)
        if minimum is not None and value < minimum:
            raise SettingsError(f"{self.source}: {self._key(key)} must be >= {minimum}")
        return value

    def flag(self, key: str) -> bool:
        return self.get(key, bool)

    def seq(self, key: str, item_types: type | tuple[type, ...]) -> tuple[Any, ...]:
        value = self.get(key, list)
        for i, item in enumerate(value):
            if isinstance(item, bool) or not isinstance(item, item_types):
                raise SettingsError(
                    f"{self.source}: {self._key(key)}[{i}] must be {_type_names(item_types)}, "
                    f"got {item!r}"
                )
        return tuple(value)

    def node(self, key: str, nullable: bool = False) -> _Node | None:
        value = self.get(key, Mapping, nullable=nullable)
        return None if value is None else _Node(value, self._key(key), self.source)

    def map(self, key: str) -> dict[str, _Node]:
        """A mapping of id → entry (models, areas, places); ids are lowercase words."""
        outer = self.node(key)
        out = {}
        for k in outer.data:
            if not (isinstance(k, str) and re.fullmatch(r"[a-z][a-z0-9_]*", k)):
                raise outer.error(f"ids must be lowercase words, got {k!r}")
            out[k] = outer.node(k)
        if not out:
            raise outer.error("must not be empty")
        return out

    def done(self) -> None:
        extra = sorted(str(k) for k in set(self.data) - self.seen)
        if extra:
            raise self.error(f"unknown key(s) {extra}")


def _as_tuple(types: type | tuple[type, ...]) -> tuple[type, ...]:
    return types if isinstance(types, tuple) else (types,)


def _type_names(types: type | tuple[type, ...]) -> str:
    names = {int: "an integer", float: "a number", str: "text", bool: "true/false",
             list: "a list", Mapping: "a mapping"}  # fmt: skip
    return " or ".join(names.get(t, t.__name__) for t in _as_tuple(types))
