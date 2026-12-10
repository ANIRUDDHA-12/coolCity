import json
from pathlib import Path 
import psycopg2
import sys

DB_HOST = "localhost"
DB_PORT = "5433"
DB_NAME = "coolcity"
DB_USER = "postgres"
DB_PASS = "coolcity12" 


BASE_DIR = Path(__file__).resolve().parents[3]  # Adjusts based on folder depth
GEOJSON_FILE = BASE_DIR / "data" / "raw" / "geoJsonData" / "wards_mumbai.geojson"
# GEOJSON_FILE = "wards_mumbai.geojson"

def load_data():
    try:
        print("Connecting to PostGis")
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASS
        )
        cur=conn.cursor()
        print("Connected Succesfully")

        print(f"Reading {GEOJSON_FILE}...")
        with open(GEOJSON_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)

        features=data.get('features', [])
        print(f"Found {len(features)} wards/features in the file.")

        success_count=0
        for feature in features:
            props=feature.get('properties', {})


            ward_name= props.get('Name', props.get('NAME2', props.get('name', 'Unknown')))

            ward_id = str(props.get('OBJECTID', props.get('gid', success_count + 1))) 


            geom_json = json.dumps(feature.get('geometry'))

            insert_query = """
                INSERT INTO wards (ward_id, ward_name, geom)
                VALUES (%s, %s, ST_Multi(ST_Force2D(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))))
                ON CONFLICT (ward_id) DO NOTHING;
            """

            try:
                cur.execute(insert_query, (ward_id, ward_name, geom_json))
                success_count += 1
            except Exception as row_error:
                print(f"Error inserting Ward {ward_name}: {row_error}")
                conn.rollback() # Rollback this specific failed row
                continue

            conn.commit()
        cur.close()
        conn.close()
        print(f"✅ Successfully loaded {success_count} wards into the database!")

    except Exception as e:
        print(f"❌ Critical Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    load_data()