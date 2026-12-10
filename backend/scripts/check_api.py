import requests

API_URL = "http://127.0.0.1:8000/api/wards/mumbai/heatmap"

def validate_heatmap():
    print(f"Fetching data from {API_URL}...\n")
    try:
        response = requests.get(API_URL)
        response.raise_for_status()
        data = response.json()
        
        # 1. Structure Validation
        if data.get("type") == "FeatureCollection":
            print("[PASS] Valid GeoJSON 'FeatureCollection' structure.")
        else:
            print("[FAIL] Root type is not 'FeatureCollection'.")
            
        # 2. Count Validation
        features = data.get("features", [])
        if len(features) == 24:
            print("[PASS] Exactly 24 ward features found.")
        else:
            print(f"[FAIL] Found {len(features)} features instead of 24.")
            
        # 3. Data Integrity Spot-Check (Hiding the giant geometry payload)
        print("\nSPOT-CHECK SUMMARY (Compare this to pgAdmin):")
        print(f"{'WARD ID':<10} | {'WARD NAME':<10} | {'LST MEAN':<10} | {'HVI SCORE'}")
        print("-" * 55)
        
        # Print the first 5 wards for a clean visual check
        for feature in features[:5]:
            props = feature.get("properties", {})
            w_id = props.get("ward_id", "N/A")
            w_name = props.get("ward_name", "N/A")
            
            # Format numbers to keep the table clean
            lst = f"{props.get('lst_mean', 0):.3f}"
            hvi = f"{props.get('hvi_score', 0):.4f}"
            
            print(f"{str(w_id):<10} | {str(w_name):<10} | {lst:<10} | {hvi}")
            
    except requests.exceptions.ConnectionError:
        print("[ERROR] Could not connect. Make sure Uvicorn is running in another terminal.")
    except Exception as e:
        print(f"[ERROR] Validation failed: {e}")

if __name__ == "__main__":
    validate_heatmap()