# ICON-EU test samples

**Credit:** Datenbasis: Deutscher Wetterdienst, eigene Elemente ergänzt. ICON-EU
forecasts from DWD's open data server (https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/),
under Creative Commons Attribution 4.0 (CC BY 4.0;
https://www.dwd.de/DE/service/rechtliche_hinweise/vorlagen_quellenangabe.html). The
fields in `box1deg/` are cut by us (below), so they are modified DWD data; the files in
`whole-domain/` are exactly as DWD served them.

Captured on 2026-12-06 with `scripts/capture_icon_eu_samples.py 2026-12-06T12`
(ticket #152): every file the adapter's plan names for the 12 UTC run, steps 0–48
(5197 files, 4.267 GB as downloaded: uncompressed GRIB2 on DWD's native triangular grid,
number 62, 768 608 cells), fetched with the generic `astro-seeing/<version>` User-Agent,
each cut and then deleted. They replace the 2026-11-26 samples of the old regular-grid
tree (ticket #55), which DWD switched off after 2026-11-30.

| Folder | What | Size |
|---|---|---|
| `20261206T12Z/box1deg/` | every field the adapter reads, every step 0–48, hourly, on DWD's whole grid but with values only for the 445 cells in 58.95–60.55° N × 8.75–10.75° E; every other cell is marked missing | 4.6 MB |
| `20261206T12Z/whole-domain/` | `CLAT` and `CLON` (the cell centres of all 768 608 cells, degrees) and the step-0 `WW`, exactly as DWD served them | 2.1 MB |

**How the cut was made.** The messages keep DWD's grid description (grid number 62, all
768 608 cells, the same grid ID `832c1507fbc73eb384139890094d2c60`), so the adapter's
grid checks run on the samples as they do on live files. A bitmap marks every cell
outside the region as missing, so a read of a cell outside it gets NaN and the tests see
it. eccodes re-packs the values (CCSDS, DWD's 16 bits per value); a value can differ from
DWD's by up to one packing step of the region's range, and integer codes such as `WW`
come out exactly. The region is the GFS samples' 1.1° box (59.2–60.3° N × 9.2–10.3° E)
widened by the adapter's 0.15° margin (0.30° of longitude) and some slack.

**How they are stored.** One bz2 file per step (`step_<SSS>.grib2.bz2`) holds that
step's 106 cut messages (T, U, V, FI and CLC on the 20 pressure levels; CLCT, CLCL, CLCM,
CLCH, PS and WW), and `hsurf.grib2.bz2` the model ground. `SOURCES.json` names, in
order, the DWD file each message was cut from, with that file's URL, size and SHA-256 as
downloaded, and the GRIB2 code numbers read from each field. The test helper
(`tests/icon_eu_samples.py`) serves each message as its own file at DWD's path, as the
real server does.

**The run's date.** The samples are the 2026-12-06 12 UTC run. The tick tests' fake clock
follows the GFS samples' run (2026-11-26 06 UTC), so for them the helper relabels each
message's run time and each path's run folder as that run (`relabelled`), changing
nothing else.

**What the samples show about the new tree.** `VIS` is gone (DWD's notice of 2 September
2026, announcing its end after 30 November). The model ground at Kongsberg's nearest
cell is 223.75 m, where the old regular grid (DWD's own interpolation) read 347 m.
