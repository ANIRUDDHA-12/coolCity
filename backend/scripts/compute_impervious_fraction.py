import os
import json
import argparse
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5433")
DB_NAME = os.getenv("DB_NAME", "potgres")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")



def compute_impervious_fraction(geojson_path: str, assume_yes: bool = False):
    if not os.path.exists(geojson_path):
        print(f"❌ Error: GeoJSON file not found at {geojson_path}")
        return

    print("🔌 Connecting to PostGIS database...")
    try:
        conn = psycopg2.connect(host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASS)
        cur = conn.cursor()
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return

    print("🏗️ Adding impervious_fraction column to wards (if not exists)...")
    cur.execute("ALTER TABLE wards ADD COLUMN IF NOT EXISTS impervious_fraction FLOAT;")

    print(f"📂 Loading GeoJSON data from {geojson_path}...")
    with open(geojson_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    features = data.get('features', [])
    if not features:
        print("❌ No features found in the GeoJSON file.")
        cur.close()
        conn.close()
        return
    
    print(f"🗺️ Extracting {len(features)} building geometries...")
    # Extract geometries as JSON strings for execute_values
    geoms = [(json.dumps(feat['geometry']),) for feat in features if feat.get('geometry')]

    print("📦 Creating temporary table for building footprints...")
    cur.execute("CREATE TEMP TABLE buildings_temp (geom GEOMETRY(Geometry, 4326));")

    print(f"⚡ Batch inserting {len(geoms)} building footprints using execute_values...")
    insert_query = "INSERT INTO buildings_temp (geom) VALUES %s"
    template = "(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))"
    psycopg2.extras.execute_values(cur, insert_query, geoms, template=template, page_size=5000)

    print("🔍 Creating spatial index on temporary table... (this makes intersections fast)")
    cur.execute("CREATE INDEX buildings_temp_geom_idx ON buildings_temp USING GIST (geom);")
    cur.execute("ANALYZE buildings_temp;")

    print("🧮 Computing building area per ward (dissolving overlaps via ST_Union)...")
    print("⏳ This spatial join processes ~104k buildings against 24 wards. Expect it to take 5-15 seconds...")
    
    # Calculate intersecting area
    compute_query = """
        SELECT 
            w.ward_id, 
            w.ward_name,
            w.area_sqm,
            ST_Area(ST_Union(ST_Intersection(w.geom, b.geom))::geography) as total_building_area
        FROM wards w
        JOIN buildings_temp b ON ST_Intersects(w.geom, b.geom)
        GROUP BY w.ward_id, w.ward_name, w.area_sqm
    """
    cur.execute(compute_query)
    results = cur.fetchall()

    if not results:
        print("❌ No intersections found between buildings and wards.")
        cur.close()
        conn.close()
        return
    
    updates = []
    preview_data = []

    print("🔄 Processing results and computing impervious fraction...")
    for row in results:
        ward_id, ward_name, area_sqm, building_area = row
        if area_sqm and area_sqm > 0:
            fraction = building_area / area_sqm
        else:
            fraction = 0.0
            
        if fraction > 1.0:
            print(f"⚠️ WARNING: Ward {ward_name} ({ward_id}) has computed impervious fraction > 1 ({fraction:.4f}). This may indicate a geometry or unit mismatch.")

        updates.append((fraction, str(ward_id)))
        preview_data.append((fraction, str(ward_id), str(ward_name)))
    
    # Sort for preview (descending)
    preview_data.sort(key=lambda x: x[0], reverse=True)

    print("\n📊 PREVIEW: Impervious Fraction by Ward (Sorted Descending)")
    print("-" * 65)
    print(f"{'WARD ID':<10} | {'WARD NAME':<30} | {'IMPERVIOUS FRACTION'}")
    print("-" * 65)
    for frac, wid, wname in preview_data:
        print(f"{wid:<10} | {wname:<30} | {frac:.4f}")
    print("-" * 65)

    proceed = "y" if assume_yes else input("\n❓ Proceed with database update and commit? (y/n): ")
    if proceed.lower().strip() in ['y', 'yes']:
        print("💾 Updating wards table with new fractions...")
        update_query = "UPDATE wards SET impervious_fraction = %s WHERE ward_id = %s;"
        cur.executemany(update_query, updates)
        
        conn.commit()
        print(f"✅ Successfully updated impervious_fraction for {len(updates)} wards!")
    else:
        conn.rollback()
        print("🛑 Operation aborted. No changes were committed to the database.")

    cur.close()
    conn.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Universal Impervious Fraction Calculator")
    parser.add_argument("--geojson", required=True, help="Path to the GeoJSON file of building footprints")
    parser.add_argument("--yes", action="store_true", help="Commit without the interactive y/n prompt")
    args = parser.parse_args()

    compute_impervious_fraction(args.geojson, assume_yes=args.yes)
