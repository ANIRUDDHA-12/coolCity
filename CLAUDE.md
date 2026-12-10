# CoolCity AI — project memory for Claude Code

BE Major Project (University of Mumbai, New Horizon Institute of Technology and Management).
Team: Aniruddha Payas (lead, me), Harsh Pathak, Vedant Pawar.
**CoolCity AI = AI-powered Urban Heat Island mapper + green-intervention simulator + budget optimizer for Mumbai's 24 BMC wards.**
Gap it fills: ENVI-met etc. are proprietary; most tools are static maps with no interactive "what-if" simulation for budget planning.

Deeper docs: `docs/TECHNICAL_BLUEPRINT.md`, `docs/DECISION_LOG.md`, `docs/PHASE2_WALKTHROUGH.md`, `docs/IMPLEMENTATION_ROADMAP.md`, `docs/NEXT_STEPS.md` (read NEXT_STEPS first for what to do now).

## How I want you to work
- Be honest about what is and isn't done. No idealized descriptions.
- Split output into **"do by hand"** vs **"agent prompt"** when giving steps.
- After every implementation step, give explicit verification commands/SQL and what the expected output looks like.
- Show a plan/diff before large refactors. Log tradeoffs in `docs/DECISION_LOG.md`.
- I am informal and bundle questions; answer each.
- Windows + Docker + pgAdmin4 environment. Use `Rs.` not the rupee glyph in PDFs (fpdf core fonts).
- NO LLM in the numeric path (anti-hallucination by design). LLM only as optional narrator of report summary.

## Run it (common mistake!)
```
cd backend
uvicorn app.main:app --reload        # NOT app.main:main, NOT from backend/app
```
DB: Docker PostGIS on **port 5433**, db `coolcity`. `.env` keys: DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASS (scripts need `load_dotenv()`).
PuLP/CBC on Windows: spaces in temp path break CBC -> set TMPDIR/TEMP/TMP to `C:\pulp_tmp` at top of optimizer.py; call `prob.solve(PULP_CBC_CMD(msg=0))`.

## Architecture
- **Data**: Landsat 8 C2 L2 via Google Earth Engine (project `coolcity-ai-507610`), Mar–May median composites, cloud <10%, 2015–2024. LST = ST_B10 * 0.00341802 + 149.0 K - 273.15 -> C. NDVI from SR_B5/SR_B4 (scale 0.0000275, offset -0.2). 30 m pixels. LST = surface skin temp (retrieved from TIR radiance), NOT air temp. Ward values = zonal means.
- **DB (PostGIS, SRID 4326)**: `wards`(ward_id numeric PK, ward_name letter, geom MultiPolygon + GIST, population (Census 2011, sum 12,265,702), area_sqm, lst_mean, ndvi_mean, hvi_score, impervious_fraction, distance_to_coast, cluster_id); `ward_metrics_yearly`(ward_id, year, lst_mean, ndvi_mean) PK(ward_id, year).
- **HVI** = 0.5*norm(LST) + 0.3*norm(pop density) + 0.2*(1 - norm(NDVI)); min-max; hazard-centric by design.
- **Impervious fraction**: OSM building footprints (Geofabrik PBF + osmium + GDAL, ~104,671 buildings; OSM-completeness-limited; relative ranking validated).
- **Training table** `data/processed/training_table.csv`: 216 rows (24 wards x 9 year-pairs). Features: delta_ndvi_anom, impervious_fraction, population_density, distance_to_coast, ward_area. Target: delta_lst_anom (per-year-pair citywide mean subtracted to remove shared weather/year effect).
- **Model**: monotonic RandomForest, GroupKFold by ward_id, StandardScaler (`feature_scaler_anom.pkl` MUST be applied at inference), + OLS with cluster-robust SEs for the causal-ish story. Artifacts: `rf_model_anom.pkl`, `data/processed/model_anom_results.md`.
- **Optimizer**: K-Means (silhouette k in 3..8) for diversity -> PuLP ILP (CBC), binary vars, budget + >=1 ward per cluster; ALWAYS check `LpStatus`.
- **Interventions** (hardcoded catalog): tree_plantation Rs 50/sqm, cool_roofing 30, urban_wetland 100. 1-hectare standard block (10,000 m2) with `fraction_treated` dilution. NDVI-delta ceiling = min(catalog max, P95 of delta_ndvi_anom = 0.0152).
- **API (FastAPI, lifespan loads models into app.state)**: `/api/heatmap` (GeoJSON + nested `history`, trend via np.polyfit, projected_2030), `/api/simulate/`, `/api/optimize/`, `/api/report/{budget}` (fpdf PDF via BytesIO StreamingResponse). Min polygon 2,500 m2 -> 422; geometry validated by Pydantic.
- **Frontend (planned)**: React + Leaflet(+draw) + Turf; interim single-file `backend/app/static/demo.html` at `/demo`.

## Honest statistical caveats (do not hide these in demos/reports)
- Raw corr(delta_ndvi, delta_lst) = +0.598 (35/41 greening rows warmed) -> confounded by shared year/weather => anomaly transform.
- After correction, ward-specific RF skill ~ 0 (negative CV R2). Defensible mechanism = impervious-surface reduction (OLS coef ~2.48 C per unit, CI 1.14–3.83).
- With only 24 clusters, quote p via t(23): impervious p~0.0015, ward_area ~0.0014, distance_to_coast ~0.071, NDVI-anom ~0.906. Not "p<0.001".
- Tree models can't extrapolate -> clamping. Statistical association != causation. 2030 projection = illustrative only (show R2/p).
- `population_benefited` uses whole-ward population even for 1 ha blocks -> overstates benefit.

## Status snapshot (verify before trusting)
DONE & validated: data pipeline, DB, HVI, training table, anomaly model + OLS, four endpoints, optimizer w/ status check, 1-ha refactor, PDF report endpoint, Part 1 presentation (went well).
UNCONFIRMED (check the code, don't assume): "Prompt 1" OLS-based effect estimator (`app/ml/effect.py`, effect = 2.48 * impervious_delta * fraction_treated, rf_baseline_anomaly_c field, scipy linregress trend p/R2); "Prompt 2" demo.html at /demo; `Rs.` fix in report.py.
DEFERRED: 227-ward migration, SHAP, full React UI, landing page/animations, report doc sync to 1-ha design, verify Aneja & Ghosh 2019 citation title.
