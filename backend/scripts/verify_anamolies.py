import pandas as pd
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
FILE_PATH = os.path.join(SCRIPT_DIR, '..', '..', 'data', 'processed', 'training_table.csv')

def check_anomalies():
    print(f"Reading data from {os.path.abspath(FILE_PATH)}...\n")
    df = pd.read_csv(FILE_PATH)
    
    # Run your exact grouping logic, rounded to 5 decimal places
    anomaly_means = df.groupby(['year_from', 'year_to'])[['delta_ndvi_anom', 'delta_lst_anom']].mean().round(5)
    
    print("ANOMALY MEANS PER YEAR PAIR (Should be exactly 0.0):")
    print("-" * 55)
    print(anomaly_means)
    print("-" * 55)

    # Prove the correlation is now fixed directly in the dataframe
    print("\nCORRELATION CHECK:")
    print(f"Raw LST/NDVI Correlation:   {df['delta_ndvi'].corr(df['delta_lst']):.4f}")
    print(f"Anom LST/NDVI Correlation:  {df['delta_ndvi_anom'].corr(df['delta_lst_anom']):.4f}")

if __name__ == "__main__":
    check_anomalies()