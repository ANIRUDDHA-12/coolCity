import os
import json
import math
import traceback
from scipy.stats import linregress
import psycopg2
import psycopg2.extras
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
import dotenv

dotenv.load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5433")
DB_NAME = os.getenv("DB_NAME", "postgres")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")

router = APIRouter()

_HEATMAP_CACHE = None


@router.get("/api/wards/mumbai/heatmap")
def get_mumbai_heatmap():
    """
    Returns a GeoJSON FeatureCollection of all wards in Mumbai with nested
    multi-year historical metrics, trend_c_per_year, trend_r2, trend_p_value,
    trend_significant, and projected_2030_lst_mean.
    """
    global _HEATMAP_CACHE
    try:
        if _HEATMAP_CACHE is not None:
            return JSONResponse(content=_HEATMAP_CACHE)

        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASS
        )
        try:
            query = """
    SELECT 
        w.ward_id, 
        w.ward_name, 
        ST_AsGeoJSON(w.geom) AS geometry,
        wmy.year, 
        wmy.lst_mean, 
        w.hvi_score 
    FROM wards w
    LEFT JOIN ward_metrics_yearly wmy 
        ON w.ward_id = wmy.ward_id
    WHERE w.geom IS NOT NULL;
"""

            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(query)
                rows = cur.fetchall()

            # In-memory dictionary grouping by ward_id
            wards_map = {}

            for row in rows:
                ward_id = str(row["ward_id"])

                if ward_id not in wards_map:
                    geometry = None
                    geom_str = row.get("geometry")
                    if geom_str:
                        try:
                            geometry = json.loads(geom_str)
                        except (ValueError, TypeError):
                            geometry = None

                    wards_map[ward_id] = {
                        "ward_id": ward_id,
                        "ward_name": str(row["ward_name"]),
                        "geometry": geometry,
                        "history": {}
                    }

                # Only append valid years to the history dictionary
                if row.get("year") is not None:
                    year_str = str(row["year"])
                    raw_lst = row.get("lst_mean")
                    raw_hvi = row.get("hvi_score")

                    wards_map[ward_id]["history"][year_str] = {
                        "lst_mean": round(float(raw_lst), 2) if raw_lst is not None else None,
                        "hvi_score": round(float(raw_hvi), 3) if raw_hvi is not None else None
                    }

            # Build GeoJSON FeatureCollection with safe linear regression trends
            features = []
            for ward_id, data in wards_map.items():
                years = []
                lst_values = []
                for year_str, metrics in data["history"].items():
                    if metrics.get("lst_mean") is not None:
                        try:
                            years.append(int(year_str))
                            lst_values.append(float(metrics["lst_mean"]))
                        except (ValueError, TypeError):
                            continue

                # Safe standard Python type defaults
                trend_c_per_year = 0.0
                trend_r2 = 0.0
                trend_p_value = 1.0
                trend_significant = False
                projected_2030_lst_mean = round(float(lst_values[-1]), 2) if lst_values else 0.0

                # Regression safety check: at least 2 points & isolated try/except block
                if len(years) >= 2:
                    try:
                        reg = linregress(years, lst_values)
                        slope = float(reg.slope)
                        intercept = float(reg.intercept)
                        rvalue = float(reg.rvalue)
                        pvalue = float(reg.pvalue)

                        # Guard against NaN/Inf values
                        if not (math.isnan(slope) or math.isinf(slope) or math.isnan(intercept) or math.isinf(intercept)):
                            trend_c_per_year = round(slope, 3)
                            trend_r2 = round(float(rvalue ** 2), 3) if not math.isnan(rvalue) else 0.0
                            trend_p_value = round(pvalue, 4) if not math.isnan(pvalue) else 1.0
                            trend_significant = bool(trend_p_value < 0.05)
                            projected_2030_lst_mean = round(float(slope * 2030.0 + intercept), 2)
                    except Exception:
                        pass

                feature = {
                    "type": "Feature",
                    "properties": {
                        "ward_id": data["ward_id"],
                        "ward_name": data["ward_name"],
                        "history": data["history"],
                        "trend_c_per_year": float(trend_c_per_year),
                        "projected_2030_lst_mean": float(projected_2030_lst_mean),
                        "trend_p_value": float(trend_p_value),
                        "trend_r2": float(trend_r2),
                        "trend_significant": bool(trend_significant)
                    },
                    "geometry": data["geometry"]
                }
                features.append(feature)

            feature_collection = {
                "type": "FeatureCollection",
                "features": features
            }

            _HEATMAP_CACHE = feature_collection
            return JSONResponse(content=feature_collection)

        finally:
            conn.close()

    except Exception as e:
        print(f"CRITICAL HEATMAP ERROR: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=str(e))
