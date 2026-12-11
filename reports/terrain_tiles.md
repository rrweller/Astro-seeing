# GLO-30 tiles and site heights for the experiment sites (K10b, ticket #137)

Run on CT 350 on 2026-12-10 and 2026-12-11 from the worktree `/root/wt-K10b` (branch `k10b-timau-copdem`), with `astro terrain fetch-tiles` and `astro terrain site-heights` (ticket #130, D114). Only the public Copernicus DEM bucket on AWS was used, anonymously; nothing was sent to the CDS. Decisions: D121 (this item), D114, D75, D69 item 8, D59 item 4.

## Summary

- **12 tiles, 379,279,182 bytes (379.3 MB)**, all on the bucket's tile list, each checked against its S3 ETag (an MD5), written once under `/data/astro/terrain/glo30/` and recorded in the manifest (`terrain_tiles` rows 1–12). No tile was missing.
- **Reruns downloaded no tile** (two reruns, all 12 `already stored`, each stored file's SHA-256 checked against the manifest). The 1.1 MB tile list is fetched on every run by design (D114 item 3); see "Gaps".
- **First run, at the papers' positions (2026-12-10): five heights flagged** (Paranal −160 m, La Silla −340 m, Cerro Tololo −88 m, Armazones −372 m, Tolonchar −175 m). The papers' rounded positions sit on the slopes; a posting 0.5–1.3 km away matched each published elevation within 13 m.
- **Riley's choice (2026-12-11):** take each site's position from the observatory's own published source (or a peer-reviewed site paper) and rerun; the papers' positions stay for reproducing the papers. `configs/sites.yaml` now has an `observatory_position` (position, elevation, source) for nine sites, and `astro terrain site-heights` uses it where given.
- **Result:** 12 of the 13 heights are now within 50 m of the published elevation; 9 within 12 m. **Ali is −53 m**: Hickson et al.'s position is on the Site A1 peak, which GLO-30 puts at 5052 m, against the paper's round "5100 m"; explained below, not stopped.
- **One ERA5 consequence:** La Silla's corrected position (−29.2610°) is no longer on the −29.25° grid line, so the four surrounding grid points include two the Chile point fetch (K10a) doesn't hold: **W070.75_S29.50 and W070.50_S29.50**. The other five Chile sites keep their points. Not fetched here.
- **Calibration stage 1 (#122) has not run yet**, so there is nothing to compare. As a check of "same reader, same posting", Paranal's height (2636.0247 m, posting 2261, 2143, tile SHA-256 `fbe8f6d1…`) is identical to the forecast's Paranal place in `configs/forecast.yaml`, which uses the same ESO position.
- `tests/test_terrain_site_heights_golden.py` re-reads every committed height from its stored tile, so stage 1 or any later change has to reproduce them exactly.

## Tiles

All 12 came from `https://copernicus-dem-30m.s3.amazonaws.com/<name>/<name>.tif` on 2026-12-10 between 21:13:09 and 21:13:35 UTC, about 30 s in all. An independent `sha256sum` of the stored files matches every manifest row.

| Manifest id | Tile | Bytes | ETag (MD5) | SHA-256 | Sites |
|---|---|---:|---|---|---|
| 1 | Copernicus_DSM_COG_10_S25_00_W071_00_DEM | 21,928,523 | 0f302533128fe601f874bc6468074b8a | fbe8f6d1b2c68aeb8ce7032dc0b003e6f3fc0717136cb1d426f7d86465086a0f | Paranal, Armazones |
| 2 | Copernicus_DSM_COG_10_S30_00_W071_00_DEM | 41,336,962 | 6d1cf004692490e98eeddb1c5519a038 | ef0a6d0e85c43ff51f6ae876c3fab98ff2d8f121163929aa6d50f4ab0252b4aa | La Silla |
| 3 | Copernicus_DSM_COG_10_S31_00_W071_00_DEM | 41,534,981 | aa2f33bfe94e3dea17025f901649cfa2 | 09b8393e48c97b81401357cdd53f46f40bf62ec0ea0a286408bf2e5774b722dc | Cerro Tololo |
| 4 | Copernicus_DSM_COG_10_S22_00_W071_00_DEM | 5,652,094 | 6077ca51779ed265d546aa46f71e4187 | 0d7c6ea75cdb186a05691eae6c827f0d9ca142ed3507144fb52598940a21f36c | Tolar |
| 5 | Copernicus_DSM_COG_10_S24_00_W068_00_DEM | 36,094,868 | 82fe5e6f2c80b53c6a3352e3f0d1588f | 9a99455affc9cea8c4ab54c80823a345d060799e5dfc2d7d8687f3ab3886af39 | Tolonchar |
| 6 | Copernicus_DSM_COG_10_N31_00_W116_00_DEM | 43,786,198 | 27c4091b0eb2a815dc088fc722fc276b | 334d4963f74d90a4ea7965c230580b9c9095081203722e6a0adff5697ddd7989 | San Pedro Mártir |
| 7 | Copernicus_DSM_COG_10_N19_00_W156_00_DEM | 31,714,695 | fdb32790bff90edb21c3c396abeb7625 | a1881be4ef3710ebf3d0e59a7a22e77ca79e2a6a3f51cdbadb74209e0698e00d | Mauna Kea 13N |
| 8 | Copernicus_DSM_COG_10_N32_00_E080_00_DEM | 37,448,320 | 0742a1bc819fce8d07feb8151ad3b999 | 7c34f27fc25829d90b74931aa392449c8858cedff6796fcaa7e44d29b36c265b | Ali |
| 9 | Copernicus_DSM_COG_10_N29_00_E100_00_DEM | 39,189,185 | 57847506d486ca49a9c8d276cc5c85ed | 800fc61955fe5feda1e7f8a99d3875f612d05cb02e211f3445619b048ef88d7b | Daocheng |
| 10 | Copernicus_DSM_COG_10_N38_00_E074_00_DEM | 38,023,450 | 9622fa0d32ca42bbc1ead2e5426cc68a | e1732e45ed5f2b8777a73cd06fe31ae8ae969ff628cb97c1056d9c588f258bae | Muztagh-ata |
| 11 | Copernicus_DSM_COG_10_N38_00_E093_00_DEM | 33,672,229 | c19f401099b7507e04e8d9ae09992c63 | 87ee086a3aa794ddcb135336571ae1a20cdfd446395fecdf43c83d78c1a53398 | Lenghu |
| 12 | Copernicus_DSM_COG_10_S10_00_E123_00_DEM | 8,897,677 | 434e3d936d2c34007ae6e3f775cbd43d | d4a880fe52a40f0016b3b4deb95f8af5ebb25f52b99046bf49353e23847c2a90 | Timau |
| | **Total** | **379,279,182** | | | |

The tile list (`tileList.txt`) was 1,110,900 bytes and held 26,450 names, with SHA-256 `10604e30…16dc` on both runs (`terrain_tile_lists` rows 1 and 2). D59 item 4 estimated about 12 tiles under 1 GB; we needed 12, at 0.38 GB.

The rerun after the position change (2026-12-11) also answered `already stored` for all 12: every new position lies in the same tile as before.

## Site heights

GLO-30 height: the value at the posting nearest the position used (D75 item 1), metres above the EGM2008 geoid; GLO-30 is a surface model, so it includes domes and buildings. "Position used" is the `observatory_position` in `configs/sites.yaml` where there is one, else the paper's. Every link below was loaded on 2026-12-11 and checked to give the numbers quoted; the papers' values were checked against the PDFs in `papers/` (PDF page numbers).

| Site | Position used (lat, lon) | Source of the position and published elevation | GLO-30 height (m) | Posting (row, col) | Published (m) | Difference (m) |
|---|---|---|---:|---|---:|---:|
| Paranal | −24.62794830, −70.40479659 | ESO, VLTI array centre, [vltistations.html](https://www.eso.org/observing/etc/doc/viscalc/vltistations.html); altitude 2635.43 m from ESO's [Paranal site page](https://www.eso.org/sci/facilities/paranal/astroclimate/site.html) | 2636.0247 | 2261, 2143 | 2635.43 | +0.6 |
| La Silla | −29.2609722, −70.7316944 | ESO, [3.6m telescope overview](https://www.eso.org/sci/facilities/lasilla/telescopes/3p6/overview.html): 70°43′54.1″ W, −29°15′39.5″ S (WGS84), 2400 m | 2403.079 | 939, 966 | 2400 | +3.1 |
| Cerro Tololo | −30.1697222, −70.8063889 | NOIRLab, [Cerro Tololo travel page](https://noirlab.edu/public/about/contacts/cerro-tololo/): 30°10′11″ S, 70°48′23″ W, 2,207 m | 2208.832 | 611, 697 | 2207 | +1.8 |
| Armazones | −24.5893, −70.1917 | TMT site-testing data, [candidate sites table](https://sitedata.tmt.org/Available_data/sites.html) | 3062.967 | 2121, 2910 | 3064 | −1.0 |
| Tolar | −21.9639, −70.0997 | Schöck et al. 2009, Table 1 (p. 5); the TMT table gives the same | 2287.9907 | 3470, 3241 | 2290 | −2.0 |
| Tolonchar | −23.9361, −67.9766 | TMT site-testing data, [candidate sites table](https://sitedata.tmt.org/Available_data/sites.html) | 4474.595 | 3370, 84 | 4480 | −5.4 |
| San Pedro Mártir | 31.0456, −115.4691 | Schöck et al. 2009, Table 1 (p. 5); the TMT table gives the same | 2789.1697 | 3436, 1911 | 2830 | −40.8 |
| Mauna Kea 13N | 19.8330, −155.4810 | Schöck et al. 2009, Table 1 (p. 5); the TMT table gives the same | 4006.676 | 601, 1868 | 4050 | −43.3 |
| Ali | 32.32635, 80.02595 | Hickson et al. 2020, MNRAS, [doi:10.1093/mnras/staa1101](https://doi.org/10.1093/mnras/staa1101), §2: Site A1 (80.02595 E, +32.32635 N), "5100 m" ([arXiv:1910.02128](https://arxiv.org/abs/1910.02128) pp. 1–2) | 5046.5513 | 2425, 93 | 5100 | **−53.4** (explained) |
| Daocheng | 29.107, 100.109 | Feng et al. 2020, RAA 20, 080, Table 2 ([arXiv:2001.11378](https://arxiv.org/abs/2001.11378) p. 4) | 4743.1846 | 3215, 392 | 4750 | −6.8 |
| Muztagh-ata | 38.330, 74.897 | Feng et al. 2020, Table 2 (p. 4) | 4527.628 | 2412, 3229 | 4526 | +1.6 |
| Lenghu | 38.6068, 93.8961 | Deng et al. 2021, Nature 596, 353, Methods, "Geographic information" ([nature.com](https://www.nature.com/articles/s41586-021-03711-z); [PMC8373612](https://pmc.ncbi.nlm.nih.gov/articles/PMC8373612)) | 4211.8975 | 1416, 3226 | 4200 | +11.9 |
| Timau | −9.5971, 123.9472 | Priyatikanto et al. 2026, p. 3; elevation "approximately 1300 meters above sea level", p. 8 | 1316.9056 | 2150, 3410 | 1300 | +16.9 |

The papers' positions are unchanged in `configs/sites.yaml` (`lat`, `lon`, `elevation`), for reproducing the papers: Haslebacher et al. 2022 Table 1 (p. 5) for Paranal, La Silla and Tololo; Schöck et al. 2009 Table 1 (p. 5) for the TMT sites; Bi et al. 2023 Table 2 (p. 6) for the four DIMM sites, which give no elevations.

### How each source was chosen, and what was set aside

- **Paranal:** ESO's VLTI array centre, the forecast's Paranal place since D75; it lies on the VLT platform among the four Unit Telescopes.
- **La Silla:** ESO gives two positions for the 3.6m telescope. The [3.6m page](https://www.eso.org/sci/facilities/lasilla/telescopes/3p6.html) says "70.7345W, 29.2584S"; at that point GLO-30 reads 2338.6 m (−61 m), and the summit lies 0.41 km away. The [overview page](https://www.eso.org/sci/facilities/lasilla/telescopes/3p6/overview.html) gives 70°43′54.1″ W, −29°15′39.5″ S and says WGS84, which is the datum GLO-30 uses horizontally; there GLO-30 reads 2403.1 m (+3 m). The WGS84 one is used. The first is probably an astronomical position (see Tololo).
- **Cerro Tololo:** NOIRLab's own page, a site position to the arcsecond (about 30 m) rather than one telescope's; NOIRLab's CTIO programme page rounds the altitude to "2200 meters", the travel page gives 2,207 m, which is used. The older CTIO position (30°09′55.5″ S, 70°48′52.7″ W, also in Tokovinin et al. 2003, p. 2) is astronomical: Mamajek 2012 ([arXiv:1210.1616](https://arxiv.org/abs/1210.1616), a technical report for CTIO) shows it is about 30″ (nearly 1 km) from the GPS geodetic positions, because of the deflection of the vertical. NOIRLab's 30°10′11″ S, 70°48′23″ W agrees with Mamajek's GPS position of the Blanco 4-m (30°10′10.73″ S, 70°48′23.52″ W, Table 3) to about 10 m.
- **Armazones and Tolonchar:** TMT's own site-testing data page gives positions that differ from Schöck et al.'s Table 1 (Armazones −24.5893, 70.1917 against −24.5800, 70.1833; Tolonchar −23.9361, 67.9766 against −23.9333, 67.9750), with the same elevations. The TMT database login (K12) isn't needed for this. Tolar, San Pedro Mártir and 13N are the same on both, so they keep the paper's position.
- **Ali:** Feng et al. 2020's Table 2 gives 80.046 E, 32.306 N and 5100 m for "point A", but GLO-30 reads 5378 m there, on a peak of 5407 m; that looks like the higher ridge to the southeast (Feng's points B and C, 5160 and 5380 m), not A. Hickson et al. 2020 give Site A1 to five decimals; it lies on a peak whose highest posting within 0.11 km is 5051.7 m. The paper's altitude for A1 is the round "5100 m" ("The sites at Ali range in altitude from 5100 m (Site A1) to 5400 m (Site C)"), so the −53 m is read as GLO-30's height of the A1 peak against a rounded figure, not a wrong position. Hickson et al.'s position is used and Ali is not stopped; see "uncertain".
- **Daocheng, Muztagh-ata:** Feng et al. 2020, Table 2, three decimals (about 100 m); both land within 7 m of the published elevation.
- **Lenghu:** Deng et al. 2021, Methods: "Its geographical coordinates are 38.6068° N, 93.8961° E, and it has an elevation of 4,200 m." Read on [nature.com](https://www.nature.com/articles/s41586-021-03711-z) (the sentence checked in the saved page) and in the PMC copy.

## ERA5 grid points for the Chile sites

The `product` estimator (E2) blends the four ERA5 grid points around a site, and K10a's point fetch takes them from the papers' positions (`surrounding_grid_points`, `configs/timeseries.yaml` point group `chile`). At the observatory positions:

| Site | Grid points at the paper's position | At the observatory position |
|---|---|---|
| Paranal | W070.50/W070.25 × S24.75/S24.50 | same |
| La Silla | W070.75, W070.50 at S29.25 (on the grid line) | **W070.75/W070.50 × S29.50/S29.25** |
| Cerro Tololo | W071.00/W070.75 × S30.25/S30.00 | same |
| Armazones | W070.25/W070.00 × S24.75/S24.50 | same |
| Tolar | W070.25/W070.00 × S22.00/S21.75 | same (position unchanged) |
| Tolonchar | W068.00/W067.75 × S24.00/S23.75 | same |

**Needed but not in the point fetch: W070.75_S29.50 and W070.50_S29.50** (La Silla). Whether the experiments' E2 should use the observatory positions, and so whether these two points are fetched, is for the orchestrator to schedule; nothing was fetched here. The Bi et al. sites' `era5_point`s are the paper's and are unchanged.

## First run: the papers' positions (2026-12-10)

| Site | Paper's position | GLO-30 height (m) | Published (m) | Difference (m) | Highest posting within 2 km |
|---|---|---:|---:|---:|---|
| Paranal | −24.63, −70.40 | 2475.145 | 2635 | −159.9 | 2639.8 at 0.54 km |
| La Silla | −29.25, −70.73 | 2059.9617 | 2400 | −340.0 | 2408.0 at 1.21 km |
| Cerro Tololo | −30.17, −70.80 | 2112.0308 | 2200 | −88.0 | 2212.4 at 0.65 km |
| Armazones | −24.5800, −70.1833 | 2691.6057 | 3064 | −372.4 | 3063.0 at 1.33 km |
| Tolonchar | −23.9333, −67.9750 | 4304.706 | 4480 | −175.3 | 4477.4 at 0.66 km |
| Ali | 32.31, 80.06 | 5059.9155 | none | n/a | 5450.4 at 1.98 km |
| Daocheng | 29.11, 100.11 | 4631.597 | none | n/a | 4820.7 at 0.88 km |
| Muztagh-ata | 38.33, 74.90 | 4427.774 | none | n/a | 4527.6 at 0.27 km |
| Lenghu | 38.61, 93.89 | 3969.3347 | none | n/a | 4400.3 at 1.02 km |

The other four (Tolar, San Pedro Mártir, Mauna Kea 13N, Timau) are unchanged by the rerun. The "highest posting" column is a one-off diagnostic (the tiles decoded block by block with the shared reader's decoder, flat-Earth distances good to about 1 %), not committed code.

## Agreement with calibration stage 1

Stage 1 (#122, roadmap K13) is still open and has written no heights. Whichever runs second must reproduce the other's heights exactly (D69 item 8); the golden data test makes that mechanical. Stage 1 must read its sites at the same positions: since D121 that is the `observatory_position` where `configs/sites.yaml` gives one (`load_terrain_settings` does this); a lookup at the papers' positions would differ by up to 372 m. Note for stage 1: `tests/test_calibration_matching.py` (around line 418) still uses La Silla's paper position (−29.25, −70.73) for its matching test; that test doesn't read heights, but stage 1's height lookup must not.

## Gaps and what is uncertain

- **"A rerun downloads nothing"** holds for tiles; the tile list (1.1 MB) is fetched on every run so that a tile withdrawn from the bucket is noticed (D114 item 3).
- **Ali (−53 m):** the position is Hickson et al.'s (peer-reviewed, five decimals) and sits on the A1 peak, but it is the lunar scintillometer's site. The DIMM data Bi et al. compare against come from their ref. 44 (Cao et al. 2020, not read here), and none of the papers read gives that DIMM's own coordinates. Feng et al.'s Table 2 position for Ali looks wrong (it lands on a 5378 m slope).
- **Datums:** only ESO's La Silla page states WGS84. NOIRLab's Tololo position matches GPS (Mamajek). The TMT, Feng and Deng positions state no datum; at 3–4 decimals, a datum shift of tens of metres would not show.
- **San Pedro Mártir and Mauna Kea 13N** (−41, −43 m) keep Schöck et al.'s positions, which TMT's page repeats; each has a posting at the published elevation within 0.5 km, so they are probably slightly off the stations. Under the 50 m flag, so not changed.
- **Elevations are of different things:** ESO's Paranal altitude (2635.43 m) is the platform; TMT's are the summits; Lenghu's 4,200 m is the site. GLO-30 includes domes and platforms.
- **The ERA5 grid points** for La Silla's corrected position aren't all fetched (above).

