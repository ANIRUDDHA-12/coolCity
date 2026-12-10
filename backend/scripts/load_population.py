import csv
import psycopg2
import os
import pandas as pd
import dotenv

dotenv.load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5433")
DB_NAME = os.getenv("DB_NAME", "potgres")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")

DATA_FILE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "raw", "populationData", "mumbai_population.csv"))

def normalize_name(name: str):
    """Cleans ward names to improve matching chances (e.g., 'H/E' -> 'HE')"""
    if not name:
        return ""
    return str(name).strip().upper().replace("/", "").replace("-", "").replace(" ", "")

def load_population():
    if not os.path.exists(DATA_FILE):
        print(f"❌ Error: Data file not found at {DATA_FILE}")
        return

    print("🔌 Connecting to PostGIS database...")
    try:
        conn = psycopg2.connect(host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASS)
        cur = conn.cursor()
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return

    # 1. Fetch all existing wards from the database to cross-reference
    cur.execute("SELECT ward_id, ward_name FROM wards;")
    db_wards = cur.fetchall()
    
    # Create a mapping of normalized database names to their exact DB IDs
    db_ward_map = {normalize_name(name): ward_id for ward_id, name in db_wards}

    print(f"📖 Reading {DATA_FILE}...")
    success_count = 0

    import csv
    try:
        with open(DATA_FILE, mode='r', encoding='utf-8') as file:
            reader = csv.reader(file)
            headers = next(reader) # Skip the header row
            
            for row in reader:
                if len(row) < 2:
                    continue # Skip empty rows
                
                csv_name = str(row[0]).strip()
                pop_val = str(row[1]).strip()
                
                if not csv_name or not pop_val:
                    continue
                    
                clean_csv_name = normalize_name(csv_name)
                population = int(float(pop_val))

                # 2. Match the CSV name to the Database ID
                if clean_csv_name in db_ward_map:
                    target_ward_id = db_ward_map[clean_csv_name]
                    
                    # 3. Execute the SQL UPDATE
                    cur.execute(
                        "UPDATE wards SET population = %s WHERE ward_id = %s",
                        (population, target_ward_id)
                    )
                    print(f"✅ Matched Ward {csv_name}: Added {population} people.")
                    success_count += 1
                else:
                    print(f"⚠️ Warning: Could not find a match for CSV Ward: '{csv_name}'")

    except Exception as e:
        print(f"❌ Error reading file: {e}")
        return

    conn.commit()
    cur.close()
    conn.close()
    
    print(f"\n🎉 Successfully updated population for {success_count} out of 24 wards!")

if __name__ == "__main__":
    load_population()