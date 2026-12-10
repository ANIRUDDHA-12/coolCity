import urllib.request
import urllib.parse
import json
import os
import time

OUTPUT_FILE = "../data/raw/geoJsonData/mumbai_buildings.json"

def download_buildings():
    print("🌍 Preparing to download Mumbai buildings using Grid-Chunking...")
    print("⚠️  Bypassing the 504 Gateway Timeout by slicing Mumbai into 4 zones!\n")

    # The exact Mumbai bounding box you provided
    min_lat, max_lat = 18.88, 19.28
    min_lon, max_lon = 72.76, 72.98
    
    # Calculate the midpoints to create a 2x2 grid
    mid_lat = (min_lat + max_lat) / 2
    mid_lon = (min_lon + max_lon) / 2
    
    # Define the 4 smaller bounding boxes [south, west, north, east]
    quadrants = [
        ("South-West", min_lat, min_lon, mid_lat, mid_lon),
        ("South-East", min_lat, mid_lon, mid_lat, max_lon),
        ("North-West", mid_lat, min_lon, max_lat, mid_lon),
        ("North-East", mid_lat, mid_lon, max_lat, max_lon)
    ]

    master_elements = []
    seen_ids = set() # To ensure buildings on the borders aren't counted twice

    url = "http://overpass-api.de/api/interpreter"
    headers = {
        'User-Agent': 'CoolCityAI_Research_Project/1.0',
        'Accept': 'application/json'
    }
    
    # Ensure the output directory exists
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    for name, s, w, n, e in quadrants:
        print(f"⏳ Downloading Zone: {name} ({s:.2f}, {w:.2f}, {n:.2f}, {e:.2f})...")
        
        query = f"""
        [out:json][timeout:300];
        (
          way["building"]({s},{w},{n},{e});
          relation["building"]({s},{w},{n},{e});
        );
        out body;
        >;
        out skel qt;
        """
        
        data = urllib.parse.urlencode({'data': query}).encode('utf-8')
        
        try:
            req = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req) as response:
                chunk_data = json.loads(response.read().decode('utf-8'))
                
                # Add unique elements to our master list
                count = 0
                for element in chunk_data.get('elements', []):
                    if element['id'] not in seen_ids:
                        seen_ids.add(element['id'])
                        master_elements.append(element)
                        count += 1
                        
                print(f"  ✅ Success! Found {count:,} unique features in {name}.")
                
            # Sleep for 5 seconds between requests so the Overpass API doesn't ban us
            time.sleep(5)
            
        except Exception as err:
            print(f"  ❌ FAILED on {name} Zone. Error: {err}")
            print("  💾 Force-saving the buildings we ALREADY collected instead of losing them!")
            break

    print("\n📦 Stitching the grid together and saving...")
    
    # Package everything back into the standard OSM JSON format
    final_json = {
        "version": 0.6,
        "generator": "CoolCityAI Python Grid-Chunker",
        "elements": master_elements
    }
    
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(final_json, f)
        
    file_size_mb = os.path.getsize(OUTPUT_FILE) / (1024 * 1024)
    print(f"\n🎉 MASSIVE SUCCESS! Downloaded {file_size_mb:.2f} MB of building data.")
    print(f"🏢 Total Unique Features Extracted: {len(master_elements):,}")
    print(f"📁 Saved perfectly to: {OUTPUT_FILE}")

if __name__ == "__main__":
    download_buildings()