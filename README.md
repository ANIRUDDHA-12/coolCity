# CoolCity AI

AI-powered Urban Heat Island mapper & budget-constrained intervention simulator for Mumbai wards.

## Project Structure

```
coolcity-ai/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI entrypoint
│   │   ├── db/
│   │   │   ├── session.py       # PostGIS connection
│   │   │   └── schema.sql       # Run once to set up the wards table
│   │   ├── ml/
│   │   │   ├── train_rf.py      # Trains and saves the Random Forest model
│   │   │   ├── optimizer.py     # K-Means clustering + PuLP ILP optimizer
│   │   │   └── rf_model.pkl     # (generated after training)
│   │   └── routes/              # /simulate, /heatmap, /optimize endpoints (build here)
│   ├── scripts/
│   │   ├── export_lst.py        # Offline: pulls Landsat LST composite from GEE
│   │   └── zonal_stats.py       # Offline: joins LST raster to ward polygons in PostGIS
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   └── components/
│   │       └── MapView.jsx      # Leaflet map + draw-to-simulate interaction
│   └── package.json
└── data/
    ├── raw/                     # Ward boundary GeoJSON, exported GeoTIFFs (not committed)
    └── processed/               # Training tables, intermediate CSVs (not committed)
```

## First-Time Setup

### 1. Database (PostGIS)
```bash
# Install PostgreSQL + PostGIS (varies by OS; on Ubuntu: apt install postgresql postgresql-contrib postgis)
createdb coolcity
cd backend
cp .env.example .env             # edit with your actual DB credentials
psql -U postgres -d coolcity -f app/db/schema.sql
```

### 2. Ward Boundaries
Download Mumbai ward boundaries (GeoJSON) from DataMeet India, save to `data/raw/mumbai_wards.geojson`, then load into PostGIS:
```bash
ogr2ogr -f "PostgreSQL" PG:"dbname=coolcity" data/raw/mumbai_wards.geojson -nln wards -append
```
Then validate geometries:
```sql
UPDATE wards SET geom = ST_MakeValid(geom) WHERE NOT ST_IsValid(geom);
```

### 3. Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
earthengine authenticate         # one-time, opens browser
uvicorn app.main:app --reload    # starts at http://localhost:8000, docs at /docs
```

### 4. Frontend
```bash
cd frontend
npm install
npm run dev                      # starts at http://localhost:5173
```

## Build Order (see Technical Blueprint for full detail)

1. Load ward boundaries into PostGIS, validate geometries
2. Run `scripts/export_lst.py` to pull a Landsat LST composite via GEE
3. Run `scripts/zonal_stats.py` to join LST to ward polygons — **sanity check**: Dharavi/Kurla should read hotter than Aarey/SGNP
4. Compute HVI per ward (LST + WorldPop + NDVI, normalized and weighted)
5. Build the multi-year ΔNDVI/ΔLST training table, run `app/ml/train_rf.py`
6. Wire up FastAPI routes (`/simulate`, `/wards/{city}/heatmap`, `/optimize`) using `app/ml/optimizer.py`
7. Build the React frontend: choropleth first, then the draw-to-simulate interaction, then the optimizer panel

See `CoolCityAI_Technical_Blueprint.md` for full code, formulas, and viva defenses for every step.
