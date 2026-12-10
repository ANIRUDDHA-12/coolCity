import os
import rasterio
import numpy as np

# Step up to the project root and into the data folder
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "..", "..", "data", "raw", "geoTiffData") # Adjust if your .tif files are in a different subfolder

years = [2016, 2017, 2019, 2020, 2022, 2023]
file_types = ["lst", "ndvi"]

def check_stats():
    for year in years:
        for ftype in file_types:
            filename = f"mumbai_{ftype}_{year}.tif"
            filepath = os.path.join(DATA_DIR, filename)
            
            if not os.path.exists(filepath):
                print(f"❌ Missing: {filename}")
                continue
                
            try:
                with rasterio.open(filepath) as src:
                    # Read the first band as a numpy array
                    data = src.read(1)
                    
                    # Filter out NoData values or NaNs to get accurate stats
                    if src.nodata is not None:
                        valid_data = data[data != src.nodata]
                    else:
                        valid_data = data[~np.isnan(data)]
                    
                    print(f"📊 {filename.upper()}")
                    print(f"  Shape: {src.shape}")
                    print(f"  Min:   {valid_data.min():.4f}")
                    print(f"  Max:   {valid_data.max():.4f}")
                    print(f"  Mean:  {valid_data.mean():.4f}")
                    print("-" * 35)
            except Exception as e:
                print(f"⚠️ Error reading {filename}: {e}")

if __name__ == "__main__":
    check_stats()