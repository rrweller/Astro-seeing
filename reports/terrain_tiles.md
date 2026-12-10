# GLO-30 tiles and site heights for the experiment sites (K10b, ticket #137)

Run on CT 350 on 2026-12-10 from the worktree `/root/wt-K10b` (branch `k10b-timau-copdem`, origin/dev at 3afbb67), with `astro terrain fetch-tiles` and `astro terrain site-heights` (ticket #130, D114). Only the public Copernicus DEM bucket on AWS was used, anonymously. Nothing was sent to the CDS. Decisions: D121 (this item), D114, D75, D69 item 8, D59 item 4.

## Summary

- **12 tiles, 379,279,182 bytes (379.3 MB)**, all on the bucket's tile list, each checked against its S3 ETag (an MD5), written once under `/data/astro/terrain/glo30/` and recorded in the manifest (`terrain_tiles` rows 1–12). No tile was missing.
- **A rerun downloaded no tile**: all 12 answered `already stored`, with the stored file's SHA-256 checked against the manifest. The run does fetch the bucket's 1.1 MB tile list again, by design (D114 item 3); see "Gaps".
- **13 site heights** written to `configs/site_heights.yaml`, with tile, SHA-256, posting, the Copernicus DEM attribution and provenance.
- **5 heights are flagged** (more than 50 m from the published elevation): Paranal −160 m, La Silla −340 m, Cerro Tololo −88 m, Armazones −372 m, Tolonchar −175 m. In each case the tile is fine and the listed position is not on the summit: the published elevation is matched within 1–13 m by a posting 0.5–1.3 km away. **These five sites stop here until Riley chooses how to fix the positions.** The question is at the end.
- Bi et al.'s four DIMM sites have no published elevation in the papers we hold. Their listed positions also look off-summit (Lenghu 3969 m at the position, 4400 m 1 km away).
- **Calibration stage 1 (#122) has not run yet**, so there is nothing to compare against. As a check of "same reader, same posting", the forecast's Paranal place (ESO's VLTI centre, D75) re-read from the stored tile gives 2636.0247 m at posting (2261, 2143). That is identical to `configs/forecast.yaml`, with the same tile SHA-256 (`fbe8f6d1…`).
- A new data test, `tests/test_terrain_site_heights_golden.py`, re-reads every committed height from its stored tile, so stage 1 or any later change has to reproduce them exactly.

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

## Site heights

GLO-30 height means the value at the posting nearest the listed position (D75 item 1), in metres above the EGM2008 geoid. GLO-30 is a surface model, so it includes domes and buildings. Positions come from `configs/sites.yaml`. TMT's first-data report (#121, K12), which is due to fix the TMT positions, isn't on `dev` yet, so the TMT sites use the committed settings, which are Schöck et al.'s Table 1. Every published value below was checked against the PDF in `papers/` (page numbers are the PDF's).

| Site | Position (lat, lon) | Position source | GLO-30 height (m) | Posting (row, col) | Published (m) | Published source | Difference (m) |
|---|---|---|---:|---|---:|---|---:|
| Paranal | −24.63, −70.40 | Haslebacher et al. 2022, Table 1 (p. 5) | 2475.145 | 2268, 2160 | 2635 | same table | **−159.9 FLAG** |
| La Silla | −29.25, −70.73 | Haslebacher et al. 2022, Table 1 (p. 5) | 2059.9617 | 900, 972 | 2400 | same table | **−340.0 FLAG** |
| Cerro Tololo | −30.17, −70.80 | Haslebacher et al. 2022, Table 1 (p. 5) | 2112.0308 | 612, 720 | 2200 | same table | **−88.0 FLAG** |
| Armazones | −24.5800, −70.1833 | Schöck et al. 2009, Table 1 (p. 5) | 2691.6057 | 2088, 2940 | 3064 | same table | **−372.4 FLAG** |
| Tolar | −21.9639, −70.0997 | Schöck et al. 2009, Table 1 (p. 5) | 2287.9907 | 3470, 3241 | 2290 | same table | −2.0 |
| Tolonchar | −23.9333, −67.9750 | Schöck et al. 2009, Table 1 (p. 5) | 4304.706 | 3360, 90 | 4480 | same table | **−175.3 FLAG** |
| San Pedro Mártir | 31.0456, −115.4691 | Schöck et al. 2009, Table 1 (p. 5) | 2789.1697 | 3436, 1911 | 2830 | same table | −40.8 |
| Mauna Kea 13N | 19.8330, −155.4810 | Schöck et al. 2009, Table 1 (p. 5) | 4006.676 | 601, 1868 | 4050 | same table | −43.3 |
| Ali | 32.31, 80.06 | Bi et al. 2023, Table 2 (p. 6), §2 (p. 3) | 5059.9155 | 2484, 216 | none | Bi et al. give no elevation for the DIMM sites | n/a |
| Daocheng | 29.11, 100.11 | Bi et al. 2023, Table 2 (p. 6) | 4631.597 | 3204, 396 | none | as above | n/a |
| Muztagh-ata | 38.33, 74.90 | Bi et al. 2023, Table 2 (p. 6) | 4427.774 | 2412, 3240 | none | as above | n/a |
| Lenghu | 38.61, 93.89 | Bi et al. 2023, Table 2 (p. 6) | 3969.3347 | 1404, 3204 | none | as above | n/a |
| Timau | −9.5971, 123.9472 | Priyatikanto et al. 2026, §2 (p. 3) | 1316.9056 | 2150, 3410 | 1300 | same paper, p. 8: "approximately 1300 meters above sea level" | +16.9 |

Schöck et al.'s Table 1 heads its columns "[deg N] [deg W]" and gives the Chilean latitudes as negative. `configs/sites.yaml` turns the longitudes into east-positive, which checks out against the text (for example, Armazones is "22 km from ESO's Very Large Telescope", p. 5).

### Why five heights are flagged: positions, not tiles

The table below gives the highest GLO-30 posting within 0.5, 1 and 2 km of each listed position, and how far away it is. It was a one-off diagnostic, not committed code: the tiles were decoded block by block with the shared reader's decoder, and distances use a flat-Earth approximation, so they're good to about 1 %.

| Site | At the position | Highest ≤ 0.5 km | Highest ≤ 1 km | Highest ≤ 2 km (where) | Published |
|---|---:|---:|---:|---|---:|
| Paranal | 2475.1 | 2637.0 | 2639.8 | 2639.8 at −24.62694, −70.40417 (0.54 km) | 2635 |
| La Silla | 2060.0 | 2186.9 | 2332.5 | 2408.0 at −29.26083, −70.73139 (1.21 km) | 2400 |
| Cerro Tololo | 2112.0 | 2172.3 | 2212.4 | 2212.4 at −30.16917, −70.80667 (0.65 km) | 2200 |
| Armazones | 2691.6 | 2815.2 | 2995.5 | 3063.0 at −24.58917, −70.19167 (1.33 km) | 3064 |
| Tolar | 2288.0 | 2289.7 | 2289.7 | 2289.7 at −21.96389, −70.09944 (0.03 km) | 2290 |
| Tolonchar | 4304.7 | 4474.6 | 4477.4 | 4477.4 at −23.93917, −67.97583 (0.66 km) | 4480 |
| San Pedro Mártir | 2789.2 | 2815.1 | 2815.1 | 2815.1 at 31.04472, −115.46444 (0.45 km) | 2830 |
| Mauna Kea 13N | 4006.7 | 4051.2 | 4150.5 | 4204.2 at 19.82306, −155.46944 (1.64 km; Mauna Kea's main summit ridge, not 13N) | 4050 |
| Ali | 5059.9 | 5169.8 | 5275.0 | 5450.4 (1.98 km) | none |
| Daocheng | 4631.6 | 4757.1 | 4820.7 | 4820.7 (0.88 km) | none |
| Muztagh-ata | 4427.8 | 4527.6 | 4527.6 | 4527.6 (0.27 km) | none |
| Lenghu | 3969.3 | 4207.1 | 4391.7 | 4400.3 (1.02 km) | none |
| Timau | 1316.9 | 1316.9 | 1333.1 | 1753.5 (1.98 km; Timau lies on a plain among hills) | 1300 |

Each of the five flagged sites has a summit within 0.54–1.33 km whose GLO-30 height matches the published elevation to 1–13 m (Paranal +4.8, La Silla +8.0, Tololo +12.4, Armazones −1.0, Tolonchar −2.6). The positions in the papers are rounded: two decimals is about 1 km, and several of Schöck et al.'s four-decimal values are whole or half arc-minutes converted to degrees (70.1833 = 70°11′, 23.9333 = 23°56′, 67.9750 = 67°58.5′). On these steep summits, that rounding puts the point on a slope hundreds of metres below the telescope. The tiles are not the problem: the same tile gives Paranal 2636.0 m at ESO's own VLTI position.

The same thing probably affects Bi et al.'s four sites, with no published elevation to catch it. Lenghu's observatory is on a summit (Saishiteng mountain); our position reads 3969 m, while a posting 1 km away reads 4400 m. We don't hold a paper that gives Lenghu's elevation, so this is only a pointer.

## Agreement with calibration stage 1

Stage 1 (#122, roadmap K13) is still open and has written no heights, so there is nothing to compare yet. Whichever of the two runs second must reproduce the other's heights exactly (D69 item 8). The new data test makes that check mechanical. Stage 1 reads its heights with the forecast's place lookup, which is the same `read_height` used here. The Paranal VLTI cross-check above shows the two paths agree on a stored tile.

## Gaps and what is uncertain

- **Five flagged sites are stopped** (question below). Their heights are in `configs/site_heights.yaml` as read at the listed positions, with `difference_m` showing the flag. No experiment should use them until Riley answers.
- **"A rerun downloads nothing"** holds for tiles. The tile list, 1.1 MB, is fetched on every run, so that a tile withdrawn from the bucket is noticed (D114 item 3).
- **Bi et al.'s DIMM sites** have no published elevation in `papers/`, so their difference can't be checked. Their positions look off-summit (above).
- **The TMT positions** are Schöck et al.'s rounded ones. K12 (#121) is due to fix them from the TMT database. When it does, these heights should be rerun.
- **San Pedro Mártir and Mauna Kea 13N** are within 50 m (−41, −43 m), but each has a posting at the published elevation within 0.5 km, so their listed positions are also slightly off the site. They aren't flagged under the 50 m rule.
- **GLO-30 is a surface model**: on a built-up summit, the nearest posting can hit a dome or a levelled platform. At a 30 m posting spacing, that is a metres-level effect, small next to the position problem.

## Question for Riley (five sites stopped)

The terrain data downloaded cleanly. For five of the Chilean sites, though, the positions we have from the papers are rounded to about 1 km. On these steep mountains, that puts the point on a slope 90–370 m below the telescope, so the height we read there is too low. (The experiments use this height to decide how much air sits above the telescope, so an error of hundreds of metres matters.)

Options:

1. **Use precise telescope positions from the observatories' own published sources** (ESO for Paranal, La Silla and Armazones; NOIRLab/CTIO for Tololo; TMT's site-testing database or reports for Armazones and Tolonchar). They'd go into the site settings beside the papers' positions; the papers' positions stay for reproducing the papers. Then rerun the heights. This costs a small follow-up change and a source check for each site. For the TMT sites, it can come from the TMT first-data work (K12) that is already planned.
2. **Take the highest point within a fixed distance (say 1.5 km) of the paper's position.** This is automatic and matches all five published elevations within 13 m. But it's a new rule, it would be wrong for sites that aren't on a summit (Timau's highest point within 2 km is 440 m above the site), and it guesses which summit is meant.
3. **Keep the heights as they are** (the paper's position, taken literally). Nothing more to do, but the terrain experiment would then put Paranal, La Silla, Armazones and Tolonchar 160–370 m too low.

**Recommendation: option 1**, applied also to Bi et al.'s four Chinese sites, and with Paranal taking ESO's VLTI position that the forecast already uses (2636.0 m). Until then, the other eight heights stand and the five flagged ones are marked as not for use.
