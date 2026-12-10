import os
import rasterio
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "..", "..", "data", "raw", "geoTiffData")

years = [2016, 2017, 2019, 2020,2022, 2023] # Skipping 2022 until you download it

def check_bounds():
    print("🔍 Analyzing NDVI theoretical limits [-1.0, 1.0]...\n")
    for year in years:
        filepath = os.path.join(DATA_DIR, f"mumbai_ndvi_{year}.tif")
        
        if not os.path.exists(filepath):
            continue
            
        with rasterio.open(filepath) as src:
            arr = src.read(1)
            
            # Filter out NoData and NaNs
            if src.nodata is not None:
                valid = arr[arr != src.nodata]
            else:
                valid = arr[~np.isnan(arr)]
            
            # Count pixels strictly less than -1 or greater than 1
            out_of_range = np.sum((valid < -1.0) | (valid > 1.0))
            total_valid = valid.size
            percentage = (out_of_range / total_valid) * 100
            
            print(f"📊 {year} NDVI Anomaly Report:")
            print(f"   Corrupted Pixels: {out_of_range} out of {total_valid}")
            print(f"   Contamination:    {percentage:.4f}%")
            print("-" * 45)

if __name__ == "__main__":
    check_bounds()