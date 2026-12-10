"""The committed split file and its loader (ticket #119; D58 item 4, D68, D106).

``configs/calibration_split.yaml`` names, before any fit, which site-nights are the fit
set and which the held-out set, under two plans (D58 item 4's full plan and its no-TMT
fallback), with one line saying which plan is in force. :func:`load_split` reads it and
gives the role of any site-night (``Split.role``, a ``matching.RoleLookup``) and the
file's SHA-256, which goes into every result.

A Night is named by its evening date; its year is that date's year (D68).
"""

from __future__ import annotations

import datetime as dt
import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

import yaml

from astroseeing.config import REPO_CONFIG_DIR

#: The committed split file.
SPLIT_FILE = REPO_CONFIG_DIR / "calibration_split.yaml"
Role = Literal["fit", "held_out"]
ROLES: tuple[Role, ...] = ("fit", "held_out")
SOURCES = ("eso", "tmt")
#: In a role, every Night of a site, whatever its year.
ALL_NIGHTS = "all"


class SplitFileError(ValueError):
    """The split file is malformed: nothing may be fitted with it."""


@dataclass(frozen=True)
class Split:
    """The split in force. ``years[role][site]`` is a frozenset of years, or None for
    every Night of that site."""

    path: Path
    sha256: str
    plan: str
    sources: Mapping[str, str]
    years: Mapping[str, Mapping[str, frozenset[int] | None]]

    def role(self, site: str, night: dt.date) -> Role | None:
        """The role of ``site``'s Night named by the evening ``night``; None if the plan
        in force lists it in neither role."""
        for role in ROLES:
            sites = self.years[role]
            if site in sites and (sites[site] is None or night.year in sites[site]):
                return role
        return None

    def as_dict(self) -> dict[str, Any]:
        """What a result records about the split."""
        return {
            "path": str(self.path),
            "sha256": self.sha256,
            "plan": self.plan,
            "roles": {
                role: {
                    site: ALL_NIGHTS if ys is None else sorted(ys)
                    for site, ys in sorted(self.years[role].items())
                }
                for role in ROLES
            },
        }


def load_split(path: Path | str = SPLIT_FILE) -> Split:
    """Read and check a split file; the plan in force is the file's ``in_force`` line."""
    path = Path(path)
    raw = path.read_bytes()
    doc = yaml.safe_load(raw)
    if not isinstance(doc, dict) or set(doc) != {"in_force", "sites", "plans"}:
        raise SplitFileError(f"{path}: needs exactly the keys in_force, sites and plans")
    sources = _sources(doc["sites"])
    plans = doc["plans"]
    if not isinstance(plans, dict) or not plans:
        raise SplitFileError(f"{path}: plans must name at least one plan")
    checked = {str(name): _plan(str(name), body, sources) for name, body in plans.items()}
    plan = doc["in_force"]
    if plan not in checked:
        raise SplitFileError(f"the plan in force ({plan!r}) is not one of {sorted(checked)}")
    return Split(
        path=path,
        sha256=hashlib.sha256(raw).hexdigest(),
        plan=plan,
        sources=MappingProxyType(sources),
        years=MappingProxyType(
            {role: MappingProxyType(sites) for role, sites in checked[plan].items()}
        ),
    )


def _sources(sites: Any) -> dict[str, str]:
    if not isinstance(sites, dict) or not sites:
        raise SplitFileError("sites must list at least one site")
    out = {}
    for site, body in sites.items():
        source = body.get("source") if isinstance(body, dict) else None
        if source not in SOURCES:
            raise SplitFileError(f"site {site!r}: source must be one of {SOURCES}, got {source!r}")
        out[str(site)] = source
    return out


def _plan(
    name: str, body: Any, sources: Mapping[str, str]
) -> dict[str, dict[str, frozenset[int] | None]]:
    if not isinstance(body, dict) or not set(body) <= set(ROLES):
        extra = sorted(set(body) - set(ROLES)) if isinstance(body, dict) else body
        raise SplitFileError(f"plan {name!r}: a role must be one of {ROLES}, got {extra!r}")
    out: dict[str, dict[str, frozenset[int] | None]] = {}
    for role in ROLES:
        sites = body.get(role)
        if not isinstance(sites, dict) or not sites:
            raise SplitFileError(f"plan {name!r}, {role}: must map at least one site to years")
        out[role] = {}
        for site, years in sites.items():
            if site not in sources:
                raise SplitFileError(f"plan {name!r}, {role}: site {site!r} is not under sites")
            out[role][str(site)] = _years(name, role, site, years)
    for site in set(out["fit"]) & set(out["held_out"]):
        a, b = out["fit"][site], out["held_out"][site]
        both = b if a is None else (a if b is None else a & b)  # None: every year
        if both is None or both:
            shown = "every year" if both is None else sorted(both)
            raise SplitFileError(f"plan {name!r}: {site} {shown} is in both roles")
    return out


def _years(plan: str, role: str, site: str, years: Any) -> frozenset[int] | None:
    if years == ALL_NIGHTS:
        return None
    where = f"plan {plan!r}, {role}, {site}"
    if not isinstance(years, list) or not years:
        raise SplitFileError(f"{where}: give a list of years or {ALL_NIGHTS!r}")
    if not all(isinstance(y, int) and not isinstance(y, bool) for y in years):
        raise SplitFileError(f"{where}: each year must be a whole number, got {years!r}")
    if len(set(years)) != len(years):
        raise SplitFileError(f"{where}: a year is listed twice: {years!r}")
    return frozenset(years)
