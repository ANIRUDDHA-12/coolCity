import json
import os

# We use your exact path from the screenshot
FILE_PATH = r"E:\CoolCityAI\coolcity-ai-project-starter\coolcity-ai\data\raw\geoJsonData\mumbai_buildings.geojson"

def inspect_osm_features():
    if not os.path.exists(FILE_PATH):
        print(f"❌ Error: Could not find {FILE_PATH}")
        return

    print(f"📂 Loading 80MB dataset into memory... (This takes about 2-3 seconds)")
    with open(FILE_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    buildings_count = 0
    all_features = set()

    print("🔍 Scanning raw OSM data for building features...")
    
    # Overpass OSM JSON stores everything in a big array called 'elements'
    for feature in data.get('features', []):
        # The tags/attributes are stored inside 'properties' in a GeoJSON
        properties = feature.get('properties', {})
        
        # Check if this shape has the building property
        if properties.get('building'):
            buildings_count += 1
            
            # Collect every unique property column for Random Forest
            for key, value in properties.items():
                # We only care about features that actually have data
                if value is not None:
                    all_features.add(key)

    print("\n" + "=" * 50)
    print(f"🏢 TOTAL BUILDINGS FOUND: {buildings_count:,}")
    print("=" * 50)

if __name__ == "__main__":
    inspect_osm_features()