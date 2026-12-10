# DB rebuild log: 6 Dec 2026

Rebuilt `coolcity_postgis` (port 5433, db `coolcity`) from `data/raw` after the laptop format. The model was not retrained, and `training_table.csv` was not touched. "Reference" below means the per-ward values in `data/processed/training_table.csv`, which came from the original database.

| # | Step | Expected | Actual | Result |
|---|---|---|---|---|
| 0a | New `.venv` (old one renamed `.venv_old`), pinned requirements | models load with the sklearn they were saved with | scikit-learn 1.9.0, both .pkl files load with no version warning; pulp 2.8.0 with CBC available | PASS |
| 0b | `C:\pulp_tmp` | exists | created | PASS |
| 1 | `schema.sql` loaded via `docker exec` | tables `wards`, `ward_metrics_yearly` | both created (DB was empty before) | PASS |
| 2 | Load wards + clean `ward_name` | 24 rows, ids 1–24, SRID 4326, no whitespace, valid geoms | 24 / 24 distinct names / 1–24 / 4326 MULTIPOLYGON / 0 bad; ids and names match the reference | PASS |
| 2b | **Flip lat/lon (added step)** | ward areas = reference | `wards_mumbai.geojson` stores [lat, lon]. After `ST_FlipCoordinates`, all 24 areas match the reference exactly (G/S 9,736,254; C 1,912,081) | PASS (first zonal-stats attempt FAILED before this; see notes) |
| 3 | `load_population.py` | sum 12,265,702, 24 rows | 12,265,702 / 24; every ward equals the reference | PASS |
| 4 | `zonal_stats.py` × 10 years × {lst, ndvi} | 24 rows per year, both metrics | 10 years × 24 rows, 0 nulls; LST 36.0–47.5 °C, NDVI 0.140–0.471; **all 216 delta_lst / delta_ndvi in the reference reproduced exactly (max diff 0)** | PASS |
| 5 | Fill `wards.lst_mean/ndvi_mean` from 2024 | 24 non-null | 24 / 24 | PASS |
| 6 | `add_static_features.py` (live Overpass coastline) | coast 66 m to about 7.3 km | 79 coastline segments; A 65.8 m, R/N 7,265.5 m; all 24 distances and areas equal the reference (diff 0). First attempt got HTTP 502 from Overpass; the 2nd attempt (after 20 s) succeeded | PASS |
| 7 | `compute_impervious_fraction.py --yes` (`mumbai_buildings_v2.geojson`, 104,671 buildings) | 24 non-null, C ≈ 0.165, B ≈ 0.142 | 24 / 24; C 0.165, B 0.142; all 24 equal the reference (diff 0); 42 s | PASS |
| 8 | `compute_hvi.py` | min ≈ 0.035, max ≈ 0.959, C top | min 0.035 (T), max 0.959 (C), then B 0.853, L 0.772 | PASS (confirms 2024 was the original fill year) |
| 9 | `pg_dump` → `backups/coolcity_20261206.dump` | valid archive | 353,175 bytes; dumped inside the container and copied out with `docker cp`; `pg_restore --list` shows wards, ward_metrics_yearly, idx_wards_geom | PASS |
| 10 | `GET /api/wards/mumbai/heatmap` | 24 features, 10-year history, trend fields | 200, 24 features × 10 years, slope/R²/p/2030 present (C: −0.199 °C/yr, R² 0.161, p 0.251). `/api/heatmap` (the path in the docs) returns 404 | PASS |
| 11 | `POST /api/simulate/` payloads 1–3 | 200, cooling > 0, CI brackets it | 200 ×3, ward A; tree 0.00083 [0.00038, 0.00128] °C; roofing 0.00021; wetland 0.00155; clamped = true | PASS |
| 12 | `POST /api/simulate/` payload 4 (degenerate) and a Point | 422 | 422 ("Minimum drawable area is 2500 sqm") and 422 | PASS |
| 13 | `POST /api/optimize/` budget 0 / 1,000 | 400 infeasible, not 500 | 400 with "Minimum budget required…" | PASS |
| 14 | `POST /api/optimize/` 5e7 / 1e9 / 5e9 | 200, within budget, ≥1 ward per cluster | 200; 24 wards, Rs. 12,000,000 allocated, 4 clusters (all three budgets give the same answer) | PASS (see notes) |
| 15 | `GET /api/report/50000000` | PDF | 200 application/pdf, 3,124 bytes | PASS |
| 16 | `GET /demo/` | page served | 200 text/html, 44,390 bytes | PASS |

## Notes
- **Undocumented original step found:** the ward GeoJSON's coordinates are in [lat, lon] order, so the old DB must have been flipped by hand. Without the flip, zonal stats return "does not overlap" for every ward. This step needs to go into RESTORE.md and the loader.
- **Optimizer:** with 24 one-hectare blocks the total cost is Rs. 1.2 crore, so any budget above that selects all 24 wards, and tree_plantation always wins on cooling per rupee (0.08/50 vs 0.02/30 vs 0.15/100). The ILP only decides anything for budgets between the cluster minimum and Rs. 1.2 crore.
- **Simulate magnitudes are tiny** (under 0.002 °C for a ~4.7 ha block in ward A) because `fraction_treated` dilutes the effect over the whole 11.2 km² ward. Worth stating plainly in the viva.
- sklearn logs "X does not have valid feature names" from the per-tree loop in simulate. It's harmless and already listed in TEAM_STATUS gotchas.

## Files changed for this rebuild
`backend/app/db/schema.sql`, `backend/requirements.txt`, `backend/app/models/load_geojson.py`, `backend/scripts/load_population.py`, `backend/scripts/compute_impervious_fraction.py`. Also new: `.venv/` (old one at `.venv_old/`), `backups/coolcity_20261206.dump`, this file. `backups/` is not yet in `.gitignore`.
