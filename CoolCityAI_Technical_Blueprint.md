# CoolCity AI — Complete Technical Blueprint
### AI-Powered Urban Heat Island Mapper & Intervention Simulator
**Team:** Harsh Pathak (12242004-84) · Vedant Pawar (12312075-91) · Aniruddha Payas (12342032-92)
**Department of Computer Engineering, NHITM, University of Mumbai — A.Y. 2026-27**

---

## 1. Problem, in Full

Indian cities are experiencing severe hyper-localized Urban Heat Island (UHI) effects — some wards routinely run 6-10°C hotter than nearby green zones, purely due to built form: concrete density, missing tree cover, impervious surfaces. Municipal planners (BMC being the target authority) currently have no localized, data-driven way to decide where to spend limited green-infrastructure budgets. Existing tools — Mumbai's own Climate Action Plan (MCAP), generic satellite heat portals, commercial GIS dashboards — either treat heat as one strand within a much broader climate plan, or show static, non-actionable heat maps. None of them combine ward-level heat data + ML-based intervention prediction + budget-constrained optimization into one usable decision-support tool. That's the exact gap CoolCity AI fills.

---

## 2. System Architecture — The Full Picture

```
┌─────────────────────────────────────────────────────────────────┐
│  OFFLINE / BATCH PIPELINE (run once, or periodically re-run)     │
│                                                                     │
│  Google Earth Engine ──▶ GeoTIFF (LST raster) ──▶ rasterio        │
│         │                                              │           │
│  Multi-year Landsat archive (2015,2018,2021,2024)      │           │
│         │                                              ▼           │
│         └──▶ ΔNDVI/ΔLST training table ──▶ scikit-learn RF model  │
│                                                    (saved as .pkl)  │
│                                                                     │
│  Ward boundaries (DataMeet GeoJSON) ──▶ PostGIS `wards` table     │
│  WorldPop density + NDVI greenery deficit ──▶ HVI computed        │
│  Zonal stats join (rasterio + ward polygons) ──▶ PostGIS columns  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│  LIVE APPLICATION (request/response, real users)                  │
│                                                                     │
│  React + Leaflet + Turf.js  ◀──JSON──▶  FastAPI  ◀──SQL──▶ PostGIS │
│         (frontend)                    (backend)                    │
│                                           │                         │
│                              loads RF model (.pkl) at startup       │
│                              runs K-Means + PuLP ILP on demand      │
└─────────────────────────────────────────────────────────────────┘
```

**Key principle to state in viva:** GEE never gets called at request time. It's a batch/offline data-generation step. The live app only ever talks to PostGIS and the pre-trained model.

---

## 3. Layer-by-Layer Deep Dive

### 3.1 Physics Foundation — Landsat Band 10 → LST

Landsat Band 10 (thermal infrared, ~10.6-11.2 μm) measures radiance, not temperature. Convert radiance → brightness temperature via the inverted Planck function, which assumes a perfect blackbody emitter (emissivity = 1). Real surfaces aren't blackbodies — concrete, vegetation, water all emit differently. **Emissivity (ε)** corrects for this, typically 0.95-0.99 for natural/vegetated surfaces and lower for bare/built surfaces. The **NDVI Threshold Method** derives per-pixel emissivity from NDVI: pixels with high NDVI (dense vegetation) get emissivity near 0.99; bare/built pixels get lower values (~0.95 or below), often via a formula like:

```
ε = 0.004 × Pv + 0.986        (where Pv = vegetation proportion, derived from NDVI)
```

Skip this correction and every downstream number — HVI, RF training targets, optimizer benefit scores — is systematically biased, hotter than reality on reflective concrete surfaces.

### 3.2 Google Earth Engine — Data Acquisition

GEE is a **lazy-evaluation** computation engine — you describe a computation graph in Python; nothing executes until you call `.getInfo()` or trigger an export. This is essential because you never download raw satellite archives; you filter server-side first.

```python
import ee
ee.Initialize()

collection = (ee.ImageCollection('LANDSAT/LC08/C02/T1_L2')
    .filterBounds(mumbai_boundary)
    .filterDate('2024-03-01', '2024-05-31')
    .filter(ee.Filter.lt('CLOUD_COVER', 10)))

composite = collection.median()  # cloud-free composite

# Convert Band 10 (ST_B10) to Celsius (Collection 2 L2 provides scaled LST directly)
lst = composite.select('ST_B10').multiply(0.00341802).add(149.0).subtract(273.15)

task = ee.batch.Export.image.toDrive(
    image=lst,
    description='mumbai_lst_2024',
    scale=30,
    region=mumbai_boundary,
    fileFormat='GeoTIFF'
)
task.start()
```

Note: Landsat Collection 2 Level-2 products already apply scaling factors close to a usable surface temperature — but you still need to validate/adjust with your own emissivity correction if you want scientifically defensible LST rather than the default provided ST product, especially for viva defensibility (be ready to explain both paths).

### 3.3 rasterio + Zonal Statistics — Raster to Ward-Level Numbers

```python
import rasterio
from rasterio.mask import mask
import geopandas as gpd
import numpy as np

wards = gpd.read_file('mumbai_wards.geojson')
with rasterio.open('mumbai_lst_2024.tif') as src:
    results = []
    for idx, row in wards.iterrows():
        geom = [row.geometry.__geo_interface__]
        out_image, out_transform = mask(src, geom, crop=True, nodata=np.nan)
        valid = out_image[~np.isnan(out_image)]
        results.append({
            'ward_id': row['ward_id'],
            'lst_mean': float(np.nanmean(valid)),
            'lst_max': float(np.nanmax(valid)),
        })
```

**Sanity check (do this before anything else — it's your strongest viva evidence):** Dharavi/Kurla wards should read 40-48°C; Aarey/SGNP forested wards should read 6-10°C cooler in the same composite. If this doesn't hold, your emissivity correction or cloud masking is wrong — fix it before building anything downstream.

### 3.4 PostGIS Schema and Core Queries

```sql
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE wards (
    ward_id       VARCHAR PRIMARY KEY,
    ward_name     VARCHAR,
    geom          GEOMETRY(MultiPolygon, 4326),
    population    INTEGER,
    lst_mean      FLOAT,
    ndvi_mean     FLOAT,
    hvi_score     FLOAT,
    area_sqm      FLOAT
);
CREATE INDEX idx_wards_geom ON wards USING GIST(geom);

-- Validate geometries before anything else
UPDATE wards SET geom = ST_MakeValid(geom) WHERE NOT ST_IsValid(geom);
```

**Simulator's core spatial query:**
```sql
SELECT ward_id, ward_name, lst_mean, hvi_score, population
FROM wards
WHERE ST_Intersects(geom, ST_GeomFromGeoJSON(%(drawn_polygon)s));
```

**Optimizer's data pull:**
```sql
SELECT ward_id, hvi_score, population,
       ST_Area(geom::geography) AS area_sqm
FROM wards
ORDER BY hvi_score DESC;
```

The `GIST` index matters — without it, `ST_Intersects` forces a full table scan against every ward's geometry. GIST lets PostGIS narrow candidates via bounding-box pre-filtering before exact geometry checks, which is the difference between millisecond and multi-second query times as ward count grows.

### 3.5 Heat Vulnerability Index (HVI)

```python
def normalize(series):
    return (series - series.min()) / (series.max() - series.min())

wards['hvi_score'] = (
    0.5 * normalize(wards['lst_mean']) +
    0.3 * normalize(wards['population'] / wards['area_sqm']) +
    0.2 * normalize(1 - normalize(wards['ndvi_mean']))  # greenery deficit
)
```

Normalization is not optional — LST (~35-48 range) and population density (can run into tens of thousands) are on wildly different scales; without min-max scaling, population density would dominate the weighted sum regardless of the stated weights. Be ready to justify weight choice: 0.5/0.3/0.2 is a **hazard-centric** design choice (prioritizing raw heat exposure); a population-centric alternative (e.g., 0.3/0.5/0.2) is equally valid — state this as a policy design decision, not an objectively "correct" formula, and mention a sensitivity analysis (recomputing rankings under different weight sets) as natural future work.

### 3.6 Random Forest — Training Data Construction and Model

**Training table construction** — for each ward, across consecutive year-pairs (2015→2018, 2018→2021, 2021→2024):

| Feature | Source |
|---|---|
| ΔNDVI | Landsat NDVI, computed per year, differenced |
| impervious_fraction | OSM building footprint density, or land-cover classification |
| population_density | WorldPop (per ward, per year if available) |
| distance_to_coast | `ST_Distance` in PostGIS against a coastline geometry (static) |
| ward_area | `ST_Area` (static) |
| **Target: ΔLST** | Landsat LST, computed per year, differenced |

This yields roughly 700-900 rows (227ish wards × ~4 time windows, minus cloud-dropout losses).

```python
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import KFold, cross_val_score
import numpy as np

X = training_df[['delta_ndvi', 'impervious_fraction', 'population_density',
                  'distance_to_coast', 'ward_area']]
y = training_df['delta_lst']

rf = RandomForestRegressor(
    n_estimators=200,
    max_depth=8,          # regularization — prevents memorizing a small dataset
    min_samples_leaf=5,   # regularization
    random_state=42
)

kf = KFold(n_splits=5, shuffle=True, random_state=42)
r2_scores = cross_val_score(rf, X, y, cv=kf, scoring='r2')
rmse_scores = -cross_val_score(rf, X, y, cv=kf, scoring='neg_root_mean_squared_error')

print(f"R²: {r2_scores.mean():.3f} ± {r2_scores.std():.3f}")
print(f"RMSE: {rmse_scores.mean():.3f}°C")

rf.fit(X, y)  # final fit on all data after validation
import pickle
pickle.dump(rf, open('rf_model.pkl', 'wb'))
```

**Why RF over linear regression** — the concrete defensible answer: heat behaves through *interaction effects*, not additive ones. A ward with high concrete density AND coastal proximity doesn't average those two effects — sea breeze can dominate and suppress LST despite high built density. Linear regression assumes independent, additive contributions per feature; it would systematically mis-rank a "hot-looking-on-paper-but-actually-cooled-by-sea-breeze" ward as hotter than it really is. Random Forest's tree-splitting structure captures this interaction (e.g., a tree can split first on distance_to_coast, then on impervious_fraction within that branch) without you hand-specifying the interaction term.

**Why the small dataset needs regularization, explicitly:** with ~700-900 rows and 5 features, an unconstrained RF (deep trees, no leaf-size minimum) risks overfitting — individual trees could carve out leaves that memorize single wards. `max_depth` and `min_samples_leaf` deliberately cap tree complexity to keep the model generalizing rather than memorizing.

**Feature importance** (your strongest "prove it's not noise" answer):
```python
importances = rf.feature_importances_
for name, imp in sorted(zip(X.columns, importances), key=lambda x: -x[1]):
    print(f"{name}: {imp:.3f}")
```

### 3.7 K-Means — Ward Typology Clustering

```python
from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

features = wards[['hvi_score', 'cost_per_sqm', 'greenery_deficit']]
scaled = StandardScaler().fit_transform(features)  # MANDATORY — Euclidean distance breaks without this

# Choose K via silhouette score
best_k, best_score = 2, -1
for k in range(3, 9):
    km = KMeans(n_clusters=k, n_init=10, random_state=42).fit(scaled)
    score = silhouette_score(scaled, km.labels_)
    if score > best_score:
        best_k, best_score = k, score

kmeans = KMeans(n_clusters=best_k, n_init=10, random_state=42).fit(scaled)
wards['cluster'] = kmeans.labels_
```

**Precise role in the pipeline (memorize this exact framing):** K-Means is unsupervised and budget-unaware — it does not decide allocation. Its job is *pre-structuring the decision space* by grouping wards into distinct heat/cost typologies (e.g., "dense low-income high-vulnerability," "coastal moderate-vulnerability," "green suburban low-vulnerability"). Those cluster labels feed into the ILP as a **diversity constraint**, preventing the optimizer from concentrating every intervention in one cheap, dense cluster while ignoring geographically distinct hotspots elsewhere.

### 3.8 PuLP — The Actual Optimizer (ILP, not greedy)

```python
from pulp import LpProblem, LpMaximize, LpVariable, lpSum, LpBinary, PULP_CBC_CMD

def optimize_budget(wards_df, budget):
    prob = LpProblem("BudgetOptimizer", LpMaximize)

    x = {row.ward_id: LpVariable(f"x_{row.ward_id}", cat=LpBinary)
         for row in wards_df.itertuples()}

    # Objective: maximize population-weighted cooling benefit
    prob += lpSum(
        row.predicted_cooling * row.population * x[row.ward_id]
        for row in wards_df.itertuples()
    )

    # Hard constraint: total cost must not exceed budget
    prob += lpSum(row.cost * x[row.ward_id] for row in wards_df.itertuples()) <= budget

    # Diversity constraint from K-Means: at least one ward per cluster
    for cluster_id in wards_df['cluster'].unique():
        cluster_wards = wards_df[wards_df['cluster'] == cluster_id]['ward_id']
        prob += lpSum(x[w] for w in cluster_wards) >= 1

    prob.solve(PULP_CBC_CMD(msg=0))

    selected = [w for w, var in x.items() if var.value() == 1]
    return selected
```

This is a variant of the **0/1 Knapsack Problem** — a classic combinatorial optimization problem, exactly solvable (not approximated) by CBC for a problem this size (~227 binary variables solves in milliseconds to low seconds). Framing it this way in viva ("this is knapsack with an added diversity constraint from clustering") is precise and immediately recognizable to any panelist with an algorithms background.

**Critical distinction to never blur:** ILP is exact optimization, not greedy. A greedy algorithm makes locally-optimal step-by-step choices with no global optimality guarantee. PuLP/CBC finds the provably optimal solution to the stated objective and constraints — assuming the objective/constraint formulation itself is correct, which is the actual place your modeling choices (weights, constraints) live.

### 3.9 FastAPI Backend — Endpoints and Contracts

```python
from fastapi import FastAPI
from pydantic import BaseModel
import pickle

app = FastAPI()
rf_model = pickle.load(open('rf_model.pkl', 'rb'))  # loaded once at startup

class SimulateRequest(BaseModel):
    geometry: dict          # GeoJSON polygon
    intervention_type: str  # "tree_plantation" | "reflective_roofing" | "urban_wetland"

class SimulateResponse(BaseModel):
    predicted_lst_delta: float
    estimated_cost: float
    affected_wards: list[str]

@app.post("/api/simulate", response_model=SimulateResponse)
async def simulate(req: SimulateRequest):
    # 1. ST_Intersects query against PostGIS using req.geometry
    # 2. Pull ward features for intersecting wards
    # 3. Estimate ΔNDVI for the chosen intervention type
    # 4. Feed features + estimated ΔNDVI into rf_model.predict()
    # 5. Compute cost = area × ₹/sqm rate for the intervention type
    ...

@app.get("/api/wards/{city}/heatmap")
async def heatmap(city: str):
    # Returns GeoJSON FeatureCollection with lst_mean/hvi_score as properties
    ...

class OptimizeRequest(BaseModel):
    city: str
    budget: float

@app.post("/api/optimize")
async def optimize(req: OptimizeRequest):
    # 1. Pull ward_df from PostGIS
    # 2. Run K-Means clustering
    # 3. Run PuLP ILP with diversity constraints
    # 4. Return ranked plan
    ...
```

Pydantic validation means malformed requests get rejected with a 422 *before* your business logic runs — you don't hand-write validation. `/docs` auto-generates interactive API documentation — pull this up live in your demo as proof of a working API, not just a slide claim.

### 3.10 React + Leaflet + Turf.js Frontend

Core component breakdown:
- `MapView` — wraps Leaflet, renders base tiles (OpenStreetMap) + ward choropleth (GeoJSON layer, color-scaled by `hvi_score` or `lst_mean`) + Leaflet.Draw toolbar
- `SimulatorPanel` — intervention-type picker, calls `/api/simulate` on `draw:created`, renders returned °C/₹ result
- `OptimizerPanel` — budget slider, calls `/api/optimize`, renders ranked ward table + cluster-coverage indicator
- `App` — holds shared state (`drawnPolygon`, `simulationResult`, `optimizerResult`), passes down to children ("lifting state up")

```javascript
map.on('draw:created', async (e) => {
  const geojson = e.layer.toGeoJSON();
  const areaSqm = turf.area(geojson);          // instant client-side feedback
  setDrawnArea(areaSqm);

  const response = await fetch('/api/simulate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ geometry: geojson.geometry, intervention_type: selectedIntervention })
  });
  const result = await response.json();
  setSimulationResult(result);                  // triggers re-render of colored overlay
});
```

Turf.js computes area **client-side** for instant feedback before the server responds — a UX responsiveness choice, not a substitute for the authoritative server-side PostGIS computation.

---

## 4. Full Request Trace (Rehearse This Cold)

1. User draws polygon in Leaflet → Turf.js computes area client-side instantly
2. React state updates, `POST /api/simulate` fires
3. FastAPI validates request body via Pydantic
4. Backend runs `ST_Intersects` against PostGIS, pulls intersecting ward features
5. Features + estimated intervention ΔNDVI feed into the pre-loaded RF model
6. RF returns predicted ΔLST; backend computes cost from area × rate
7. JSON response returned; React updates state; Leaflet re-renders the zone, colored by predicted cooling magnitude

---

## 5. Build Order (Bottoms-Up, Week by Week)

| Phase | Weeks | Deliverable |
|---|---|---|
| 0. Data foundation | 1-2 | Ward boundaries validated in PostGIS; GEE authenticated, first LST export |
| 1. LST + HVI pipeline | 3-4 | Ward-level LST joined to PostGIS; HVI computed; sanity-checked (Dharavi hot, Aarey cool) |
| 2. RF training | 5-6 | Multi-year training table; RF trained + cross-validated; R²/RMSE reported honestly |
| 3. K-Means + PuLP | 6-7 | Clustering + ILP optimizer tested standalone on sample budgets |
| 4. FastAPI backend | 7-8 | All four endpoints live, tested via `/docs` |
| 5. React frontend | 9-10 | Choropleth first (proves pipeline), then simulator, then optimizer panel |
| 6. Integration + demo prep | 11-12 | End-to-end test scenario ("BMC has ₹50 Cr..."), screenshots for slides |

---

## 6. Concrete Example Outputs (What The Demo Should Show)

**Heatmap (read-only):**
```
Ward: F/North (Dharavi) | Mean LST: 43.2°C | HVI: 0.87 (High)
Population Density: 27,450/km² | Greenery Deficit: 0.71
```

**Simulator (single zone):**
```
Zone Area: 12,400 m² | Ward: L (Kurla) | Intervention: Tree Plantation
Current LST: 41.8°C → Predicted LST: 39.6°C (−2.2°C)
Estimated Cost: ₹1.24 Cr | Confidence Interval: ±0.6°C
```

**Optimizer (budget-constrained plan):**
```
Budget: ₹50 Cr | Objective: Maximize population-weighted cooling
Rank 1: Kurla — Tree Plantation — ₹4.2 Cr — −2.4°C — 182,000 people
Rank 2: Dharavi — Reflective Roofing — ₹3.8 Cr — −1.9°C — 221,000 people
...
Total Allocated: ₹49.8 Cr | Wards Covered: 11 | Cluster Coverage: 5/5
```

---

## 7. Known Weak Points and Prepared Defenses

| Weak Point | Defense |
|---|---|
| No ground-truth intervention data | Framed as a natural experiment (ΔNDVI/ΔLST correlation across years), explicitly acknowledged as correlational, not causal |
| Small training dataset (~700-900 rows) | Regularized RF (`max_depth`, `min_samples_leaf`) + 5-fold CV to avoid overfitting |
| HVI weights are subjective | Stated as a hazard-centric policy choice; sensitivity analysis proposed as future work |
| "Why not just extend BMC's existing report" | They have diagnosis (static reports); we provide the treatment-planning layer (interactive, optimized) |
| K-Means seems redundant with ILP | K-Means enforces diversity constraints the ILP alone wouldn't naturally produce |
| Real-time ILP feasibility | ~227 binary variables solves in ms–low seconds via CBC; finer granularity would need async handling |

---

## 8. Final Output Summary

Three outputs, in order of complexity:
1. **Heat Map** — ward-level LST/HVI choropleth, proof the data pipeline is real
2. **Simulator** — single-zone predicted cooling (°C) + cost (₹) for a proposed intervention
3. **Optimizer** — budget-constrained, mathematically optimal ranked intervention plan, with cooling (°C), cost (₹), and population benefited per ward, plus cluster-coverage diversity proof

Everything runs on free-tier/open-source infrastructure (GEE free tier, PostGIS, scikit-learn, PuLP/CBC, FastAPI, React) — zero licensing cost, fully reproducible by another Indian city given ward boundaries and Landsat coverage.
