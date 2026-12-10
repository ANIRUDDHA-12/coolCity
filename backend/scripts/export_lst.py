"""
Offline script — run manually, not part of the live app.
Exports a cloud-free LST composite for Mumbai to Google Drive as a GeoTIFF.

First-time setup:
    pip install earthengine-api
    earthengine authenticate      # opens a browser, one-time auth

Usage:
    python export_lst.py --start 2024-03-01 --end 2024-05-31 --name mumbai_lst_2024
"""
import argparse
import ee


def export_lst(start_date: str, end_date: str, description: str):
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

    # Landsat Collection 2 Level-2 scaling factors for ST_B10 -> Kelvin -> Celsius
    lst_celsius = (
        composite.select("ST_B10")
        .multiply(0.00341802)
        .add(149.0)
        .subtract(273.15)
        .rename("LST_Celsius")
    )

    task = ee.batch.Export.image.toDrive(
        image=lst_celsius,
        description=description,
        scale=30,
        region=mumbai_boundary,
        fileFormat="GeoTIFF",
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

    export_lst(args.start, args.end, args.name)
