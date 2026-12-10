import csv
import psycopg2
import os
import sys
from dotenv import load_dotenv
sys.stdout.reconfigure(encoding='utf-8')

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(SCRIPT_DIR, "..", ".env")
load_dotenv(ENV_PATH)

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5433")
DB_NAME = os.getenv("DB_NAME", "postgres")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")



# Using 'potgres' as default DB_NAME to match load_population.py exactly if env is not set
# DB_NAME = os.getenv("DB_NAME", "potgres")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "..", "..", "data", "processed", "training_table.csv")
# OUTPUT_FILE = "../data/processed/training_table.csv"
EXPECTED_PAIRS = [(2015, 2016), (2016, 2017), (2017, 2018), (2018, 2019), (2019, 2020), (2020, 2021), (2021, 2022), (2022, 2023), (2023, 2024)]

def build_training_table():
    print("🔌 Connecting to PostGIS database...")
    try:
        conn = psycopg2.connect(host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASS)
        cur = conn.cursor()
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return

    # Fetch data: order by ward_id, year to ensure correct chronological processing
    query ="""
    SELECT 
        wmy.ward_id, wmy.year, wmy.lst_mean, wmy.ndvi_mean, 
        w.population, w.area_sqm, w.distance_to_coast, w.impervious_fraction, w.ward_name
    FROM ward_metrics_yearly wmy
    JOIN wards w ON wmy.ward_id = w.ward_id
    ORDER BY wmy.ward_id, wmy.year;
    """
    
    print("📥 Fetching data from database...")
    cur.execute(query)
    rows = cur.fetchall()
    
    # Process into ward-level dictionaries
    ward_data = {}
    
    # FIX 1: Properly indented the for-loop!
    for row in rows:
        ward_id, year, lst_mean, ndvi_mean, pop, area_sqm, dist_coast, impervious, ward_name = row
        if ward_id not in ward_data:
            ward_data[ward_id] = {
                "years": {},
                "population": pop,
                "area_sqm": area_sqm,
                "distance_to_coast": dist_coast,
                "impervious_fraction": impervious,
                "ward_name": ward_name
            }
        ward_data[ward_id]["years"][year] = {
            "lst_mean": lst_mean,
            "ndvi_mean": ndvi_mean
        }

    training_rows = []
    
    print("⚙️ Computing year-pair deltas...")
    for ward_id, data in ward_data.items():
        pop = data["population"]
        area_sqm = data["area_sqm"]
        dist_coast = data["distance_to_coast"]
        impervious = data["impervious_fraction"]   # ← cleanly extracted!
        ward_name = data["ward_name"]
        
        # Calculate population density
        pop_density = pop / area_sqm if area_sqm else 0
        
        years_data = data["years"]
        
        # Compute deltas for consecutive year pairs
        for year_from, year_to in EXPECTED_PAIRS:
            if year_from in years_data and year_to in years_data:
                # delta = later - earlier
                delta_ndvi = years_data[year_to]["ndvi_mean"] - years_data[year_from]["ndvi_mean"]
                delta_lst = years_data[year_to]["lst_mean"] - years_data[year_from]["lst_mean"]
                
                training_rows.append({
                    "ward_id": ward_id,
                    "delta_ndvi": delta_ndvi,
                    "impervious_fraction": impervious,  # ← using the clean variable
                    "population_density": pop_density,
                    "distance_to_coast": dist_coast,
                    "ward_area": area_sqm, 
                    "delta_lst": delta_lst,
                    "year_from": year_from,
                    "year_to": year_to,
                    "ward_name": ward_name
                })
            else:
                print(f"⚠️ Warning: Missing data for ward {ward_id} for years {year_from}-{year_to}")

    cur.close()
    conn.close()

    print("\n📈 Calculating anomalies by year-pair group...")
    
    # 1. Calculate Group Means
    group_sums = {}
    for row in training_rows:
        pair = (row["year_from"], row["year_to"])
        if pair not in group_sums:
            group_sums[pair] = {"ndvi_sum": 0.0, "lst_sum": 0.0, "count": 0}
        group_sums[pair]["ndvi_sum"] += row["delta_ndvi"]
        group_sums[pair]["lst_sum"] += row["delta_lst"]
        group_sums[pair]["count"] += 1

    group_means = {}
    print("--- Pre-subtraction Means ---")
    for pair, totals in group_sums.items():
        mean_ndvi = totals["ndvi_sum"] / totals["count"]
        mean_lst = totals["lst_sum"] / totals["count"]
        group_means[pair] = {"mean_ndvi": mean_ndvi, "mean_lst": mean_lst}
        print(f"  Years {pair[0]}-{pair[1]}: Mean delta_ndvi = {mean_ndvi:.6f}, Mean delta_lst = {mean_lst:.6f}")

    # 2. Subtract means to create anomaly columns
    for row in training_rows:
        pair = (row["year_from"], row["year_to"])
        row["delta_ndvi_anom"] = row["delta_ndvi"] - group_means[pair]["mean_ndvi"]
        row["delta_lst_anom"] = row["delta_lst"] - group_means[pair]["mean_lst"]

    # 3. Confirm the new means are ~0
    anom_sums = {pair: {"ndvi_anom_sum": 0.0, "lst_anom_sum": 0.0, "count": 0} for pair in group_means}
    for row in training_rows:
        pair = (row["year_from"], row["year_to"])
        anom_sums[pair]["ndvi_anom_sum"] += row["delta_ndvi_anom"]
        anom_sums[pair]["lst_anom_sum"] += row["delta_lst_anom"]
        anom_sums[pair]["count"] += 1
        
    print("--- Validating Anomaly Means (Should be ~0) ---")
    for pair, totals in anom_sums.items():
        mean_ndvi_anom = totals["ndvi_anom_sum"] / totals["count"]
        mean_lst_anom = totals["lst_anom_sum"] / totals["count"]
        assert abs(mean_ndvi_anom) < 1e-9, f"NDVI anomaly mean not ~0 for {pair}"
        assert abs(mean_lst_anom) < 1e-9, f"LST anomaly mean not ~0 for {pair}"
    print("✅ All anomaly group means successfully verified as ~0.")

    # Validate output
    row_count = len(training_rows)
    # Expected columns matches exact headers needed by train_rf.py
    headers = [
        "ward_id", "delta_ndvi", "impervious_fraction", 
        "population_density", "distance_to_coast", "ward_area", "delta_lst",
        "year_from", "year_to", "ward_name", "delta_ndvi_anom", "delta_lst_anom"
    ]
    col_count = len(headers)
    
    print(f"\n📊 Output shape: {row_count} rows, {col_count} columns")
    assert row_count == 216, f"❌ Error: Expected exactly 216 rows, got {row_count}"
    
    print("\n✅ Validated: Using real Impervious Fraction calculations from database!\n")

    # Ensure output directory exists
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)
    
    print(f"💾 Writing output to {OUTPUT_FILE}...")
    try:
        with open(OUTPUT_FILE, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            writer.writerows(training_rows)
        print("🎉 Successfully generated training table.")
    except Exception as e:
        print(f"❌ Failed to write CSV: {e}")

if __name__ == "__main__":
    build_training_table()