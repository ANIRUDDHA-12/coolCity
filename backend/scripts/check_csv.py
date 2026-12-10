import pandas as pd
import os

# The ../ tells Python to step out of the 'scripts' folder before looking for 'data'
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
FILE_PATH = os.path.join(SCRIPT_DIR, '..', '..', 'data', 'processed', 'training_table.csv')

def check_data():
    if not os.path.exists(FILE_PATH):
        print(f"[ERROR] Could not find {FILE_PATH}")
        return

    print(f"Reading data from {FILE_PATH}...\n")
    df = pd.read_csv(FILE_PATH)
    print("[SUCCESS] Data Loaded Successfully!\n")
    
    print("1. DATA SHAPE CHECK:")
    print(f"Current Shape: {df.shape}")
    if df.shape == (216, 10):
        print("[PASS] Expected (216, 10) - 24 wards * 9 time periods = 216 rows, with 10 features.")
    else:
        print("[FAIL] Shape does not match (216, 10)!")
    print("-" * 50)
    
    print("2. MISSING VALUES CHECK:")
    null_counts = df.isnull().sum()
    print(null_counts)
    if null_counts.sum() == 0:
        print("\n[PASS] No missing values found in any column.")
    else:
        print("\n[FAIL] Missing values detected!")
    print("-" * 50)
    
    print("3. STATISTICAL SUMMARY (Eyeball the ranges):")
    # Using round(4) to keep the terminal output perfectly readable
    print(df.describe().round(4))
    print("-" * 50)
    
    print("4. WARD REPETITION CHECK (Impervious Fraction):")
    print("Expecting groups of 9 (each ward repeats across 9 time periods).")
    
    # Finding duplicates keeping all occurrences
    duplicates = df[df['impervious_fraction'].duplicated(keep=False)].sort_values(['impervious_fraction', 'ward_id'])
    
    # Printing the first 27 rows to cleanly show exactly 3 full wards (9 rows each)
    print(duplicates[['ward_id', 'impervious_fraction', 'delta_lst']].head(27))
    print("... (showing first 27 rows)")
    print("-" * 50)

    print("5. TEMPORAL ANOMALY & CORRELATION ANALYSIS:")
    # Grouping by the specific year pairs you just added
    g = df.groupby(['year_from', 'year_to'])
    
    # Calculating the anomaly (deviation from the city-wide mean for that specific time period)
    df['ndvi_anom'] = df['delta_ndvi'] - g['delta_ndvi'].transform('mean')
    df['lst_anom']  = df['delta_lst']  - g['delta_lst'].transform('mean')

    print("Group Means (NDVI vs LST Deltas per time period):")
    print(g[['delta_ndvi', 'delta_lst']].mean())
    print("\n")
    
    print(f"Raw Correlation:         {df['delta_ndvi'].corr(df['delta_lst']):.4f}")
    print(f"Within-Year Correlation: {df['ndvi_anom'].corr(df['lst_anom']):.4f}")
    print("\n")

    print("High NDVI changes (>0.0535) count per year pair:")
    high_ndvi = df[df['delta_ndvi'] > 0.0535][['ward_id', 'year_from', 'year_to']].value_counts(['year_from', 'year_to'])
    print(high_ndvi)
    print("-" * 50)
    
    # Final Go/No-Go based on the original dataframe row count
    if df.shape[0] == 216 and null_counts.sum() == 0:
        print("\n[ALL CHECKS PASSED] You are fully cleared to analyze and train the Random Forest Model!")
    else:
        print("\n[WARNING] Some checks failed. Please review the data before training.")

if __name__ == "__main__":
    check_data()