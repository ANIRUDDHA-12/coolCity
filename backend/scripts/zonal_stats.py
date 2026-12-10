import argparse
import json
import os
import psycopg2
import rasterio
from rasterio.mask import mask
import numpy as np
import dotenv
dotenv.load_dotenv()

# --- CONFIGURATION ---
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5433")
DB_NAME = os.getenv("DB_NAME", "potgres")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")



def compute_zonal_stats(tif_path: str, year: int, metric: str):
    if not os.path.exists(tif_path):
        print(f"❌ Error: TIF file not found at {tif_path}")
        return
        
    target_column = f"{metric}_mean"

    print("🔌 Connecting to PostGIS database...")
    try:
        conn = psycopg2.connect(host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASS)
        cur = conn.cursor()
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return

    print("🗺️ Fetching ward geometries directly from PostGIS...")
    cur.execute("SELECT ward_id, ST_AsGeoJSON(geom) FROM wards WHERE geom IS NOT NULL;")
    rows = cur.fetchall()

    if not rows:
        print("❌ No wards found in the database.")
        return

    print(f"🧮 Calculating {target_column.upper()} using Numpy & Rasterio for {len(rows)} wards...")
    
    update_count = 0
    
    with rasterio.open(tif_path) as src:
        for row in rows:
            ward_id = row[0]
            geom = json.loads(row[1])
            
            try:
                # Crop the raster to the exact polygon shape
                out_image, out_transform = mask(src, [geom], crop=True, nodata=np.nan)
                valid_pixels = out_image[~np.isnan(out_image)]
                
                if valid_pixels.size > 0:
                    mean_val = float(np.nanmean(valid_pixels))
                    
                    # UPSERT pattern to ward_metrics_yearly
                    upsert_query = f"""
                        INSERT INTO ward_metrics_yearly (ward_id, year, {target_column})
                        VALUES (%s, %s, %s)
                        ON CONFLICT (ward_id, year)
                        DO UPDATE SET {target_column} = EXCLUDED.{target_column}
                    """
                    
                    cur.execute(upsert_query, (str(ward_id), year, mean_val))
                    update_count += 1
                    print(f"  -> Ward {ward_id}: {target_column} = {mean_val:.3f}")
                else:
                    print(f"  -> Ward {ward_id}: No valid pixels found inside geometry.")
                    
            except ValueError as e:
                print(f"  -> Ward {ward_id}: Geometry does not overlap with the TIF image.")

    conn.commit()
    cur.close()
    conn.close()

    print(f"\n✅ Successfully updated {target_column} for {update_count} wards in the database!")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Universal Zonal Stats Calculator")
    parser.add_argument("--tif", required=True, help="Path to the GeoTIFF file")
    parser.add_argument("--year", required=True, type=int, help="Year of the data")
    parser.add_argument("--metric", required=True, choices=['lst', 'ndvi'], help="Metric to calculate (lst or ndvi)")
    args = parser.parse_args()
    
    compute_zonal_stats(args.tif, args.year, args.metric)