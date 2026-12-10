import json
import psycopg2
import os
import urllib.request
from dotenv import load_dotenv
import urllib.parse


load_dotenv()

# --- CONFIGURATION ---
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5433")
DB_NAME = os.getenv("DB_NAME", "potgres")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")




COASTLINE_FILE = "../data/raw/geoJsonData/wards_mumbai.geojson"

def add_static_features():
    print("🔌 Connecting to PostGIS database...")
    try:
        conn = psycopg2.connect(host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASS)
        cur = conn.cursor()
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return

    print("🏗️ Adding static columns to 'wards' table...")
    cur.execute("""
        ALTER TABLE wards 
        ADD COLUMN IF NOT EXISTS distance_to_coast FLOAT,
        ADD COLUMN IF NOT EXISTS area_sqm FLOAT;
    """)

    print("🌊 Downloading exact Coastline directly from OpenStreetMap Servers...")
    # Bounding box for Mumbai
    query = """
    [out:json][timeout:25];
    way["natural"="coastline"](18.88, 72.76, 19.28, 72.98);
    out geom;
    """
    
    url = "http://overpass-api.de/api/interpreter"
    data = urllib.parse.urlencode({'data': query}).encode('utf-8')

    headers = {
        'User-Agent': 'CoolCityAI_Research_Project/1.0',
        'Accept': 'application/json'
    }
    
    try:
        req = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.urlopen(req) as response:
            osm_data = json.loads(response.read().decode('utf-8'))
    except Exception as e:
        print(f"❌ Failed to download coastline data from OSM: {e}")
        return

    print("🗺️ Loading coastal lines into temporary PostGIS table...")
    cur.execute("CREATE TEMP TABLE temp_coastline (geom GEOMETRY(LineString, 4326));")
    
    ways_count = 0
    for element in osm_data.get('elements', []):
        if element.get('type') == 'way':
            coords = []
            for node in element.get('geometry', []):
                # OSM returns pure lon, lat perfectly. No flipped coordinates!
                coords.append(f"{node['lon']} {node['lat']}")
            
            # Draw the LineString
            if len(coords) >= 2:
                wkt = f"LINESTRING({', '.join(coords)})"
                cur.execute("""
                    INSERT INTO temp_coastline (geom) 
                    VALUES (ST_SetSRID(ST_GeomFromText(%s), 4326))
                """, (wkt,))
                ways_count += 1
                
    print(f"✅ Successfully mapped {ways_count} separate coastline segments.")

    print("🧮 Calculating area and true distance to coast (in meters)...")
    
    # Calculate distance from the CENTROID (center) of the ward to the coastline
    update_query = """
        UPDATE wards w
        SET 
            area_sqm = ST_Area(w.geom::geography),
            distance_to_coast = (
                SELECT MIN(ST_Distance(ST_Centroid(w.geom)::geography, tc.geom::geography))
                FROM temp_coastline tc
            );
    """
    cur.execute(update_query)

    print("\n✅ Update complete! Here is the preview:")
    print("-" * 65)
    print(f"{'WARD':<10} | {'DISTANCE TO COAST (Meters)':<30} | {'AREA (Sq Meters)'}")
    print("-" * 65)

    cur.execute("""
        SELECT ward_name, ROUND(distance_to_coast::numeric, 2), ROUND(area_sqm::numeric, 2)
        FROM wards
        ORDER BY distance_to_coast ASC;
    """)
    
    results = cur.fetchall()
    for row in results:
        print(f"{row[0]:<10} | {row[1]:<30} | {row[2]}")

    conn.commit()
    cur.close()
    conn.close()
    print("-" * 65)
    print("🎉 Successfully saved flawless static features to the database!")

if __name__ == "__main__":
    add_static_features()