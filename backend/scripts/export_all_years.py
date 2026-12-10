import time
import ee
from export_lst import export_lst
from export_ndvi import export_ndvi

def run_with_backoff(func, *args, max_retries=5):
    """
    Executes a function with exponential backoff on failure.
    """
    delay = 5  # Initial delay in seconds
    for attempt in range(max_retries):
        try:
            return func(*args)
        except Exception as e:
            if attempt == max_retries - 1:
                print(f"  [ERROR] Final attempt failed. Exception: {e}")
                raise
            print(f"  [WARNING] Task submission failed: {e}. Retrying in {delay} seconds...")
            time.sleep(delay)
            delay *= 2

def main():
    print("Initializing Google Earth Engine...")
    # Initialize GEE API exactly once at the top of the script
    ee.Initialize(project='coolcity-ai-507610')
    
    years = list(range(2015, 2025))
    total_years = len(years)
    
    for i, year in enumerate(years, 1):
        print(f"\nSubmitting year {year} ({i} of {total_years})...")
        
        start_date = f"{year}-03-01"
        end_date = f"{year}-05-31"
        lst_desc = f"mumbai_lst_{year}"
        ndvi_desc = f"mumbai_ndvi_{year}"
        
        # Submit LST
        print(f"  -> Submitting {lst_desc}...")
        run_with_backoff(export_lst, start_date, end_date, lst_desc)
        
        print("  -> Sleeping for 10 seconds to respect rate limits...")
        time.sleep(10)
        
        # Submit NDVI
        print(f"  -> Submitting {ndvi_desc}...")
        run_with_backoff(export_ndvi, start_date, end_date, ndvi_desc)
        
        print("  -> Sleeping for 10 seconds to respect rate limits...")
        time.sleep(10)
        
    print("\nAll export tasks have been successfully queued!")

if __name__ == "__main__":
    main()
