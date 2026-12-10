import logging
import pandas as pd
from typing import List
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from psycopg2.extras import RealDictCursor

# Import from other modules
from app.routes.simulate import (
    INTERVENTION_CATALOG,
    TRAINING_DATA_P95_DELTA_NDVI_ANOM,
    get_db_connection,
)
from app.ml.optimizer import cluster_wards, optimize_budget
from app.ml.clamping import clamp_ndvi_delta
from app.ml.effect import EFFECT_COEF, EFFECT_CI

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/optimize", tags=["optimize"])


class OptimizeRequest(BaseModel):
    budget: float


class OptimizedWard(BaseModel):
    ward_name: str
    chosen_intervention: str
    cost: float
    predicted_cooling: float
    cooling_ci_low: float
    cooling_ci_high: float
    rf_baseline_anomaly_c: float
    population_benefited: float
    primary_driver: str
    impervious_fraction_before: float
    impervious_fraction_after: float


class OptimizeResponse(BaseModel):
    selected_wards: List[OptimizedWard]
    total_allocated: float
    cluster_coverage: int


@router.post("/", response_model=OptimizeResponse)
def optimize_interventions(payload: OptimizeRequest, request: Request):
    STANDARD_INTERVENTION_SQM = 10000.0

    model = getattr(request.app.state, "rf_model", None)
    if not model:
        raise HTTPException(status_code=500, detail="Model not loaded")

    scaler = getattr(request.app.state, "feature_scaler", None)
    if not scaler:
        raise HTTPException(status_code=500, detail="Scaler not loaded")

    conn = get_db_connection()
    wards_data = []

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT 
                    ward_id, 
                    ward_name, 
                    population, 
                    area_sqm, 
                    impervious_fraction, 
                    distance_to_coast, 
                    ndvi_mean, 
                    hvi_score 
                FROM wards;
            """)
            rows = cur.fetchall()

            if not rows:
                raise HTTPException(status_code=404, detail="No wards found in database.")

            # 1. Min-max normalize ndvi_mean to compute greenery_deficit
            valid_ndvis = [r['ndvi_mean'] for r in rows if r['ndvi_mean'] is not None]
            min_ndvi = min(valid_ndvis) if valid_ndvis else 0.0
            max_ndvi = max(valid_ndvis) if valid_ndvis else 1.0
            ndvi_range = max_ndvi - min_ndvi if max_ndvi > min_ndvi else 1.0

            for row in rows:
                if row['area_sqm'] is None or row['area_sqm'] <= 0:
                    continue

                population_density = row['population'] / row['area_sqm']
                intervention_area = min(float(row['area_sqm']), STANDARD_INTERVENTION_SQM)
                fraction_treated = intervention_area / float(row['area_sqm'])

                best_intervention = None
                best_cooling_per_rupee = -1.0
                best_cooling = 0.0
                best_cooling_ci_low = 0.0
                best_cooling_ci_high = 0.0
                best_rf_baseline = 0.0
                best_cost = 0.0
                best_cost_per_sqm = 0.0
                best_imperv_after = 0.0

                # Evaluate all catalog interventions
                for inv_name, inv_config in INTERVENTION_CATALOG.items():
                    # Clamping with P95 anomaly ceiling
                    actual_ndvi_delta, _, _ = clamp_ndvi_delta(
                        inv_config["max_ndvi_delta"],
                        inv_config["max_ndvi_delta"],
                        TRAINING_DATA_P95_DELTA_NDVI_ANOM,
                    )

                    simulated_imperv = max(
                        0.0,
                        row['impervious_fraction'] + inv_config["impervious_fraction_delta"]
                    )

                    # RF Model prediction kept for baseline anomaly transparency only
                    X = pd.DataFrame([[
                        actual_ndvi_delta,
                        simulated_imperv,
                        population_density,
                        row['distance_to_coast'],
                        row['area_sqm']
                    ]], columns=[
                        'delta_ndvi_anom', 'impervious_fraction', 'population_density',
                        'distance_to_coast', 'ward_area'
                    ])

                    X_scaled = scaler.transform(X)
                    rf_baseline_anomaly_c = float(model.predict(X_scaled)[0])

                    # OLS-derived cooling calculation: effect_c = EFFECT_COEF * (delta_imperv * fraction_treated)
                    # Negative effect_c means cooling; cooling = -effect_c
                    effect_c = EFFECT_COEF * (inv_config["impervious_fraction_delta"] * fraction_treated)
                    cooling = -effect_c
                    cooling_ci_low = EFFECT_CI[0] * (-inv_config["impervious_fraction_delta"] * fraction_treated)
                    cooling_ci_high = EFFECT_CI[1] * (-inv_config["impervious_fraction_delta"] * fraction_treated)

                    cost = intervention_area * inv_config["cost_per_sqm"]

                    if cost > 0:
                        cooling_per_rupee = cooling / cost
                        if cooling_per_rupee > best_cooling_per_rupee:
                            best_cooling_per_rupee = cooling_per_rupee
                            best_intervention = inv_name
                            best_cooling = cooling
                            best_cooling_ci_low = cooling_ci_low
                            best_cooling_ci_high = cooling_ci_high
                            best_rf_baseline = rf_baseline_anomaly_c
                            best_cost = cost
                            best_cost_per_sqm = inv_config["cost_per_sqm"]
                            # Dilute impervious fraction after to reflect actual ward-wide impact
                            best_imperv_after = max(
                                0.0,
                                row['impervious_fraction'] + (inv_config["impervious_fraction_delta"] * fraction_treated)
                            )

                if best_intervention:
                    raw_ndvi = row['ndvi_mean'] or 0.0
                    normalized_ndvi = (raw_ndvi - min_ndvi) / ndvi_range
                    greenery_deficit = 1.0 - normalized_ndvi

                    wards_data.append({
                        "ward_id": int(row['ward_id']),
                        "ward_name": str(row['ward_name']),
                        "hvi_score": float(row['hvi_score']) if row['hvi_score'] else 0.0,
                        "cost_per_sqm": float(best_cost_per_sqm),
                        "greenery_deficit": float(greenery_deficit),
                        "predicted_cooling": float(best_cooling),
                        "cooling_ci_low": float(best_cooling_ci_low),
                        "cooling_ci_high": float(best_cooling_ci_high),
                        "rf_baseline_anomaly_c": float(best_rf_baseline),
                        "population": int(row['population']),
                        "population_benefited": float(round(row['population'] * fraction_treated)),
                        "cost": float(best_cost),
                        "intervention": str(best_intervention),
                        "impervious_fraction_before": float(row['impervious_fraction']),
                        "impervious_fraction_after": float(best_imperv_after),
                    })
    finally:
        conn.close()

    if not wards_data:
        raise HTTPException(
            status_code=400,
            detail="Could not process ward data (all interventions might have been excluded)."
        )

    wards_df = pd.DataFrame(wards_data)

    # 2. Cluster wards to determine typologies
    clustered_df = cluster_wards(wards_df)

    # 3. Run Integer Linear Programming optimization
    try:
        selected_wards_dicts = optimize_budget(clustered_df, payload.budget)
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Optimization failed (possibly infeasible due to budget constraints): {str(e)}"
        )

    # 4. Compile final response
    selected_wards = []
    total_allocated = 0.0
    distinct_clusters = set()

    for w in selected_wards_dicts:
        selected_wards.append(OptimizedWard(
            ward_name=w["ward_name"],
            chosen_intervention=w["intervention"],
            cost=w["cost"],
            predicted_cooling=w["predicted_cooling"],
            cooling_ci_low=w["cooling_ci_low"],
            cooling_ci_high=w["cooling_ci_high"],
            rf_baseline_anomaly_c=w["rf_baseline_anomaly_c"],
            population_benefited=w.get("population_benefited", w["population"]),
            primary_driver="impervious_fraction_reduction",
            impervious_fraction_before=w["impervious_fraction_before"],
            impervious_fraction_after=w["impervious_fraction_after"]
        ))
        total_allocated += w["cost"]
        distinct_clusters.add(w["cluster"])

    return OptimizeResponse(
        selected_wards=selected_wards,
        total_allocated=total_allocated,
        cluster_coverage=len(distinct_clusters)
    )
