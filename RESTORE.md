# CoolCity AI — restore after laptop format

Goal: get back to a working DB + API. Rule: **code and data/raw come back from backups; the DB is REBUILT by re-running the pipeline, not restored** (the Docker volume died with the format).

## 0. What to recover first (before running anything)
Check, in this order, where your project copy survives:
1. GitHub/GitLab remote? `git clone <url>` (best case)
2. Pen drive / Google Drive / OneDrive / WhatsApp-to-self / emailed zip
3. Teammates (Harsh, Vedant) — ask for their copy of repo + `data/`
4. Fallback: `coolcity-ai-project-starter.zip` (old scaffold) + the scripts from the chat/Claude Code history. Scripts re-creatable by Claude Code from CLAUDE.md.
Must-have data files (ask teammates / re-download if missing):
- Ward GeoJSON (24 features) -> `data/raw/`
- Census 2011 ward population table (sum must be 12,265,702)
- Mumbai OSM PBF / buildings file (Geofabrik, ~80 MB) -> only needed for impervious_fraction
- Coastline GeoJSON
- Landsat tifs (LST/NDVI per year) -> NOT needed if you can re-run GEE (see step 5)
- `data/processed/training_table.csv` + `*.pkl` -> if saved, you can skip steps 5-8 for a quick demo

## 1. Install (Windows)
- Docker Desktop (enable WSL2 when asked, reboot), Git, Python 3.11+, VS Code, Node 20 LTS
- pgAdmin 4 (optional; you can also use `docker exec ... psql`)
- GDAL via conda-forge or Docker (`ghcr.io/osgeo/gdal`) — do NOT pip-build it
- Claude Code: `npm i -g @anthropic-ai/claude-code`

## 2. Get the code
```
git clone <repo>   # or unzip your backup
cd coolcity-ai
python -m venv .venv && .venv\Scripts\activate
pip install -r backend/requirements.txt
copy backend\.env.example backend\.env      # then edit
```
`.env` must contain: DB_HOST=localhost, DB_PORT=5433, DB_NAME=coolcity, DB_USER=postgres, DB_PASS=<yours>
(Recent scripts use these 5 keys, not DATABASE_URL.)

## 3. Start the database from docker-compose.yml
```
docker compose up -d
docker compose ps            # wait for "healthy"
docker exec -it coolcity-db psql -U postgres -d coolcity -c "SELECT postgis_full_version();"
```
Verify: PostGIS version prints. `schema.sql` runs automatically on FIRST start only (empty volume). Make sure schema.sql contains BOTH tables: `wards` (incl. population, area_sqm, lst_mean, ndvi_mean, hvi_score, impervious_fraction, distance_to_coast, cluster_id) and `ward_metrics_yearly` PK(ward_id, year). If your original schema.sql is the old scaffold, have Claude Code update it to match the live schema in CLAUDE.md.

## 4. pgAdmin
Register server: Host `localhost`, Port `5433`, DB `coolcity`, user `postgres`, password from .env.

## 5. Rebuild data in dependency order (each step has a verify)
| # | Step | Script | Verify |
|---|------|--------|--------|
| 1 | Load 24 wards | ogr2ogr (GDAL) of ward GeoJSON | `SELECT count(*) FROM wards;` = 24; `SELECT DISTINCT ST_SRID(geom) FROM wards;` = 4326 |
| 2 | Clean ward_name | SQL regexp_replace(ward_name,'^\s+\|\s+$','','g') | no blank names |
| 3 | Population | load_population.py | `SELECT sum(population) FROM wards;` = 12265702 |
| 4 | GEE auth + export LST/NDVI per year 2015-2024 | `earthengine authenticate`; export_lst.py / export_ndvi.py (project coolcity-ai-507610) | tifs in Drive; check_tif_stats.py sane (LST ~25-45 C, NDVI 0.15-0.42) |
| 5 | Zonal stats yearly | zonal_stats_yearly.py --tif --year --metric | `SELECT year,count(*) FROM ward_metrics_yearly GROUP BY year;` = 24 each |
| 6 | Static features | add_static_features.py (area_sqm, distance_to_coast) | coast 66 m–7,265 m (NOT ~6800 km) |
| 7 | Impervious fraction | compute_impervious_fraction.py (needs buildings file) | all 24 non-null; C ~0.165, B ~0.142 |
| 8 | HVI | compute_hvi.py | min ~0.035, max ~0.959, C top |
| 9 | Training table | build_training_table.py | 216 rows, no NaN |
| 10 | Train | train_rf_anom.py | writes rf_model_anom.pkl, feature_scaler_anom.pkl, model_anom_results.md |
| 11 | Run API | `cd backend` then `uvicorn app.main:app --reload` | http://127.0.0.1:8000/docs ; hit /api/heatmap |

GEE exports are the slow step (hours). If you saved the yearly tifs or the `ward_metrics_yearly` data, skip to step 5/9. Tip: next time `pg_dump` (see below) makes steps 1-8 a 1-minute restore.

## 6. Make this never happen again
```
docker exec coolcity-db pg_dump -U postgres -Fc coolcity > backups/coolcity_YYYYMMDD.dump
# restore:
docker exec -i coolcity-db pg_restore -U postgres -d coolcity --clean --if-exists < backups/coolcity_YYYYMMDD.dump
```
Commit code to GitHub (private repo). Keep `data/raw`, `data/processed`, and `backups/` on Drive (they are in .gitignore). Add a data/raw/SOURCES.md listing every download URL.

## 7. Prompt for Claude Code
> Read CLAUDE.md and RESTORE.md. My laptop was formatted; Docker, pgAdmin and Postgres are fresh. Do NOT run anything destructive. 1) Inspect the repo and tell me which files from RESTORE.md section 0 exist. 2) Put docker-compose.yml in the repo root, fix backend/app/db/schema.sql so it matches the live schema in CLAUDE.md, and check .env.example uses DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASS. 3) Give me the exact commands for step 3, then wait for me to run them and paste output. 4) Then go through section 5 one step at a time: for each step tell me what is needed, write/verify the script, give the verify query with expected result, and stop for my confirmation before the next step. Flag any step whose input file is missing instead of guessing.
