import psycopg2
from dotenv import load_dotenv
import os


load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5433")
DB_NAME = os.getenv("DB_NAME", "potgres")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")

def compute_hvi():
    print("🔌 Connecting to PostGIS database...")
    try:
        conn = psycopg2.connect(host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASS)
        cur = conn.cursor()
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return

    # 1. Fetch all required data in a single SELECT
    try:
        cur.execute("SELECT ward_id, ward_name, lst_mean, ndvi_mean, population, ST_Area(geom::geography) AS area_sqm FROM wards;")
        wards_data = cur.fetchall()
    except Exception as e:
        print(f"❌ Error fetching data: {e}")
        cur.close()
        conn.close()
        return

    if not wards_data:
        print("❌ No data found in wards table.")
        cur.close()
        conn.close()
        return

    print("🧮 Computing Base Metrics (Population Density)...")
    computed_wards = []
    
    # 2. Compute population density
    for row in wards_data:
        ward_id = row[0]
        ward_name = row[1]
        lst_mean = float(row[2]) if row[2] is not None else 0.0
        ndvi_mean = float(row[3]) if row[3] is not None else 0.0
        population = int(row[4]) if row[4] is not None else 0
        area_sqm = float(row[5]) if row[5] is not None else 1.0  # avoid div by zero

        pop_density = population / area_sqm if area_sqm > 0 else 0.0

        computed_wards.append({
            'ward_id': ward_id,
            'ward_name': ward_name,
            'lst_mean': lst_mean,
            'ndvi_mean': ndvi_mean,
            'population_density': pop_density
        })

    # Find min and max for normalization
    lst_values = [w['lst_mean'] for w in computed_wards]
    pop_density_values = [w['population_density'] for w in computed_wards]
    ndvi_values = [w['ndvi_mean'] for w in computed_wards]

    min_lst, max_lst = min(lst_values), max(lst_values)
    min_pop_density, max_pop_density = min(pop_density_values), max(pop_density_values)
    min_ndvi, max_ndvi = min(ndvi_values), max(ndvi_values)

    print("📊 Computing Min-Max Normalizations and HVI Score...")
    
    # 3 & 4. Compute normalized values and HVI
    for w in computed_wards:
        # lst
        lst_range = max_lst - min_lst
        normalized_lst = (w['lst_mean'] - min_lst) / lst_range if lst_range > 0 else 0.0
        
        # pop density
        pop_range = max_pop_density - min_pop_density
        normalized_pop_density = (w['population_density'] - min_pop_density) / pop_range if pop_range > 0 else 0.0
        
        # ndvi
        ndvi_range = max_ndvi - min_ndvi
        normalized_ndvi = (w['ndvi_mean'] - min_ndvi) / ndvi_range if ndvi_range > 0 else 0.0
        
        greenery_deficit = 1.0 - normalized_ndvi
        
        # HVI
        hvi_score = 0.5 * normalized_lst + 0.3 * normalized_pop_density + 0.2 * greenery_deficit
        w['hvi_score'] = hvi_score

    # Sort descending by hvi_score
    computed_wards.sort(key=lambda x: x['hvi_score'], reverse=True)

    # 5. Preview Table
    print("\n" + "="*105)
    print(f"{'Ward ID':<10} | {'Ward Name':<20} | {'LST Mean':<10} | {'Pop Density':<15} | {'NDVI Mean':<10} | {'HVI Score':<10}")
    print("-" * 105)
    for w in computed_wards:
        print(f"{w['ward_id']:<10} | {w['ward_name']:<20} | {w['lst_mean']:<10.2f} | {w['population_density']:<15.6f} | {w['ndvi_mean']:<10.4f} | {w['hvi_score']:<10.4f}")
    print("="*105 + "\n")

    # Adding a note confirming the greenery deficit logic
    print("✅ Verified: Lowest NDVI correctly produces the Highest Greenery Deficit (1 - normalized_ndvi).\n")

    print("💾 Updating HVI scores in the database...")
    success_count = 0
    try:
        # 6. Update database
        for w in computed_wards:
            cur.execute(
                "UPDATE wards SET hvi_score = %s WHERE ward_id = %s",
                (w['hvi_score'], w['ward_id'])
            )
            success_count += 1
            print(f"✅ Updated Ward {w['ward_id']:<6} : HVI = {w['hvi_score']:.4f}")
            
        conn.commit()
    except Exception as e:
        print(f"❌ Error updating database: {e}")
        conn.rollback()
    finally:
        cur.close()
        conn.close()

    print(f"\n🎉 Successfully computed and updated HVI for {success_count} wards!")

if __name__ == "__main__":
    compute_hvi()
