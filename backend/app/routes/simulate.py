import os
import csv
import json
import numpy as np
import pandas as pd
import psycopg2
import psycopg2.extras
from typing import List, Literal, Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from dotenv import load_dotenv
from app.ml.clamping import clamp_ndvi_delta
from app.ml.effect import EFFECT_COEF, EFFECT_CI

# Load your existing Docker environment variables
load_dotenv()

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.normpath(os.path.join(SCRIPT_DIR, "..", "..", "..", "data", "processed", "training_table.csv"))

print(f"[STARTUP] Resolved CSV_PATH: {CSV_PATH}")
print(f"[STARTUP] os.path.exists(CSV_PATH): {os.path.exists(CSV_PATH)}")

if not os.path.exists(CSV_PATH):
    raise RuntimeError(f"Training data CSV not found at {CSV_PATH}. Required for P95 ndvi_delta calculation.")

with open(CSV_PATH, "r") as f:
    reader = csv.DictReader(f)
    ndvis = [float(row["delta_ndvi_anom"]) for row in reader if "delta_ndvi_anom" in row]
    if not ndvis:
        raise RuntimeError("No 'delta_ndvi_anom' data found in training CSV.")
    TRAINING_DATA_P95_DELTA_NDVI_ANOM = float(np.percentile(ndvis, 95))
    print(f"[STARTUP] Computed TRAINING_DATA_P95_DELTA_NDVI_ANOM: {TRAINING_DATA_P95_DELTA_NDVI_ANOM}")

router = APIRouter(prefix="/api/simulate", tags=["simulate"])

INTERVENTION_CATALOG = {
    "tree_plantation": {"max_ndvi_delta": 0.15, "impervious_fraction_delta": -0.08, "cost_per_sqm": 50.0},
    "cool_roofing": {"max_ndvi_delta": 0.05, "impervious_fraction_delta": -0.02, "cost_per_sqm": 30.0},
    "urban_wetland": {"max_ndvi_delta": 0.20, "impervious_fraction_delta": -0.15, "cost_per_sqm": 100.0}
}

class SimulateRequest(BaseModel):
    geometry: dict = Field(..., description="GeoJSON polygon dictionary")
    intervention_type: Literal["tree_plantation", "cool_roofing", "urban_wetland"]
    ndvi_delta: float = Field(..., description="Requested NDVI delta by the user")

    @field_validator('geometry')
    @classmethod
    def validate_geometry(cls, v: dict):
        if v.get('type') not in ['Polygon', 'MultiPolygon']:
            raise ValueError('geometry "type" must be Polygon or MultiPolygon')
        if not v.get('coordinates') or not isinstance(v.get('coordinates'), list):
            raise ValueError('geometry "coordinates" must be a non-empty list')
        return v

class SimulateResponse(BaseModel):
    predicted_lst_delta: float
    cooling: float
    cooling_ci_low: float
    cooling_ci_high: float
    zone_scale_effect_c: float
    zone_estimate_assumes_ward_scale_relationship: bool = True
    rf_baseline_anomaly_c: float
    caveat: str
    estimated_cost: float
    confidence_interval: float
    affected_ward_names: List[str]
    clamped: bool
    message: Optional[str] = None
    primary_driver: str
    impervious_fraction_before: float
    impervious_fraction_after: float

def get_db_connection():
    try:
        return psycopg2.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=os.getenv("DB_PORT", "5433"),
            dbname=os.getenv("DB_NAME", "coolcity"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASS", "postgres")
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database connection failed: {str(e)}")

@router.post("/", response_model=SimulateResponse)
def simulate_intervention(payload: SimulateRequest, request: Request):
    model = getattr(request.app.state, "rf_model", None)
    if not model:
        raise HTTPException(status_code=500, detail="Model not loaded")

    geom_json = json.dumps(payload.geometry)
    conn = get_db_connection()
    
    try:
        # Use RealDictCursor to access columns by name (row['ward_name'])
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            
            # 1. Validate drawn area
            try:
                cur.execute("SELECT ST_Area(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)::geography)", (geom_json,))
            except psycopg2.errors.InternalError:
                raise HTTPException(status_code=422, detail="Invalid or unparseable GeoJSON geometry")
            total_area = cur.fetchone()['st_area']
            
            if total_area is None or total_area < 2500:
                raise HTTPException(status_code=422, detail="Minimum drawable area is 2500 sqm")

            # 2. Find intersecting wards & retrieve features
            intersection_query = """
                WITH drawn AS (
                    SELECT ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326) AS geom
                ),
                intersecting AS (
                    SELECT 
                        w.ward_name,
                        (w.population / NULLIF(w.area_sqm, 0)) AS population_density,
                        w.impervious_fraction,
                        w.distance_to_coast,
                        w.area_sqm AS ward_area,
                        ST_Area(ST_Intersection(w.geom, drawn.geom)::geography) AS overlap_area
                    FROM wards w, drawn
                    WHERE ST_Intersects(w.geom, drawn.geom)
                )
                SELECT * FROM intersecting;
            """
            
            cur.execute(intersection_query, (geom_json,))
            rows = cur.fetchall()

            if not rows:
                raise HTTPException(status_code=400, detail="Polygon does not intersect with any known ward.")

            # 3. Area-weighted average of features
            total_overlap = 0.0
            weighted_pop_density = 0.0
            weighted_imperv = 0.0
            weighted_dist = 0.0
            weighted_ward_area = 0.0
            affected_wards = []

            for row in rows:
                ward_name = row['ward_name']
                overlap_area = row['overlap_area']
                
                if row['population_density'] is None or row['impervious_fraction'] is None or row['distance_to_coast'] is None or row['ward_area'] is None:
                    raise HTTPException(status_code=500, detail=f"Missing feature data for ward {ward_name}")
                    
                total_overlap += overlap_area
                weighted_pop_density += row['population_density'] * overlap_area
                weighted_imperv += row['impervious_fraction'] * overlap_area
                weighted_dist += row['distance_to_coast'] * overlap_area
                weighted_ward_area += row['ward_area'] * overlap_area
                
                affected_wards.append(ward_name)

            if total_overlap == 0:
                raise HTTPException(status_code=400, detail="Intersection area is virtually zero.")

            final_pop_density = weighted_pop_density / total_overlap
            final_imperv = weighted_imperv / total_overlap
            final_dist = weighted_dist / total_overlap
            final_ward_area = weighted_ward_area / total_overlap

    finally:
        conn.close()

    # 4. Intervention catalog properties
    intervention = INTERVENTION_CATALOG[payload.intervention_type]
    catalog_max = intervention["max_ndvi_delta"]
    cost_per_sqm = intervention["cost_per_sqm"]
    impervious_fraction_delta = intervention["impervious_fraction_delta"]
    
    estimated_cost = total_area * cost_per_sqm

    # Clamp logic
    actual_ndvi_delta, clamped, message = clamp_ndvi_delta(
        payload.ndvi_delta, 
        catalog_max, 
        TRAINING_DATA_P95_DELTA_NDVI_ANOM
    )

    simulated_imperv = max(0.0, final_imperv + impervious_fraction_delta)

    # 5. Predict using the RF model (retained for baseline anomaly transparency)
    X = pd.DataFrame([[actual_ndvi_delta, simulated_imperv, final_pop_density, 
                       final_dist, final_ward_area]], 
                     columns=['delta_ndvi_anom', 'impervious_fraction', 
                              'population_density', 'distance_to_coast', 
                              'ward_area'])

    scaler = getattr(request.app.state, "feature_scaler", None)
    if not scaler:
        raise HTTPException(status_code=500, detail="Scaler not loaded")

    X_scaled = scaler.transform(X)
    rf_predicted_lst_delta = float(model.predict(X_scaled)[0])
    
    # Calculate confidence interval via RF estimators for baseline reference
    preds = np.array([tree.predict(X_scaled)[0] for tree in model.estimators_])
    rf_confidence_interval = float(preds.std())

    # 6. OLS-derived Effect Calculation
    # fraction_treated = zone_area / ward_area (area-weighted)
    fraction_treated = float(total_area) / float(final_ward_area)
    effect_c = EFFECT_COEF * (impervious_fraction_delta * fraction_treated)
    cooling = -effect_c
    cooling_ci_low = EFFECT_CI[0] * (-impervious_fraction_delta * fraction_treated)
    cooling_ci_high = EFFECT_CI[1] * (-impervious_fraction_delta * fraction_treated)

    # Undiluted zone-scale effect
    zone_scale_effect_c = EFFECT_COEF * impervious_fraction_delta
    caveat = (
        "NDVI delta is not statistically significant (p=0.905); cooling effects are driven by "
        "impervious fraction reduction relative to citywide trends."
    )

    # Post-intervention impervious fraction reflects the actual area-weighted dilution
    diluted_imperv_after = max(0.0, final_imperv + (impervious_fraction_delta * fraction_treated))

    return SimulateResponse(
        predicted_lst_delta=float(effect_c),
        cooling=float(cooling),
        cooling_ci_low=float(cooling_ci_low),
        cooling_ci_high=float(cooling_ci_high),
        zone_scale_effect_c=float(zone_scale_effect_c),
        zone_estimate_assumes_ward_scale_relationship=True,
        rf_baseline_anomaly_c=rf_predicted_lst_delta,
        caveat=caveat,
        estimated_cost=float(estimated_cost),
        confidence_interval=rf_confidence_interval,
        affected_ward_names=affected_wards,
        clamped=clamped,
        message=message,
        primary_driver="impervious_fraction_reduction",
        impervious_fraction_before=float(final_imperv),
        impervious_fraction_after=float(diluted_imperv_after)
    )
