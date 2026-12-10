import argparse
import ee


def export_ndvi(start_date: str, end_date: str, description: str):
    ee.Initialize(project='coolcity-ai-507610')

    # Mumbai bounding box — replace with a precise ward-union boundary once available
    mumbai_boundary = ee.Geometry.Rectangle([72.77, 18.89, 72.98, 19.28])

    collection = (
        ee.ImageCollection("LANDSAT/LC08/C02/T1_L2")
        .filterBounds(mumbai_boundary)
        .filterDate(start_date, end_date)
        .filter(ee.Filter.lt("CLOUD_COVER", 10))
    )

    composite = collection.median()

    # Landsat Collection 2 Level-2 scaling factors for SR bands
    # Apply factor: multiply by 0.0000275, then subtract 0.2
    nir_scaled = (
        composite.select("SR_B5")
        .multiply(0.0000275)
        .subtract(0.2)
    )
    
    red_scaled = (
        composite.select("SR_B4")
        .multiply(0.0000275)
        .subtract(0.2)
    )

    # Compute NDVI explicitly: (NIR - Red) / (NIR + Red)
    ndvi = (
        nir_scaled.subtract(red_scaled)
        .divide(nir_scaled.add(red_scaled))
        .rename("NDVI")
    )

    task = ee.batch.Export.image.toDrive(
        image=ndvi,
        description=description,
        scale=30,
        region=mumbai_boundary,
        fileFormat="GeoTIFF",
        crs="EPSG:4326",
        maxPixels=1e9,
    )
    task.start()
    print(f"Export task '{description}' started. Check Google Earth Engine Tasks tab or Google Drive for output.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD")
    parser.add_argument("--name", required=True, help="Export description / filename")
    args = parser.parse_args()

    export_ndvi(args.start, args.end, args.name)
