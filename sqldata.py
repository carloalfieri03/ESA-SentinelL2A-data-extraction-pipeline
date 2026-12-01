"""Turn the raw STAC dump into one CSV per PostgreSQL table (see sql/createDB.sql).

Input:  data/raw_sentinel_data.json (from import.py)
Output: data/mysql_acquisition.csv, mysql_land.csv, mysql_cloud.csv, mysql_illuminance.csv, mysql_images.csv
"""
import json

import pandas as pd

# Bands kept for each acquisition: blue, green, red, NIR, true-colour preview, scene classification
TARGET_IMAGES = {"B02": "10m", "B03": "10m", "B04": "10m", "B08": "10m", "TCI": "10m", "SCL": "20m"}

ACQ_COLUMNS = ["acquisition_id", "acquisition_date", "bbox", "platform", "gsd",
               "grid_code", "instruments", "datatake_id", "processing_facility"]
LAND_COLUMNS = ["acquisition_id", "water_pct", "vegetation_pct", "dark_area_pct",
                "not_vegetated_pct", "nodata_pct", "unclassified", "snow_pct"]
CLOUD_COLUMNS = ["acquisition_id", "high_proba_clouds", "medium_proba_clouds",
                 "cloud_shadow", "thin_cirrus"]
ILLUMINANCE_COLUMNS = ["acquisition_id", "view_azimuth", "view_sun_elevation",
                       "view_incidence_angle", "sun_elevation", "orbit_state"]
IMAGE_COLUMNS = ["acquisition_id", "band_name", "resolution", "file_url"]


def image_urls(item):
    """HTTPS download link of each target band of one STAC item."""
    for band, res in TARGET_IMAGES.items():
        asset_key = f"{band}_{res}"  # STAC asset names carry the resolution: B04_10m, TCI_10m, SCL_20m
        asset = item.get("assets", {}).get(asset_key, {})
        url = asset.get("alternate", {}).get("https", {}).get("href")
        if url:
            yield band, res, url


def main():
    with open("data/raw_sentinel_data.json") as f:
        data = json.load(f)

    rows, image_rows = [], []
    for item in data:
        props = item["properties"]
        stats = props.get("statistics", {})  # scene classification percentages
        rows.append({
            # acquisition
            "acquisition_id": item.get("id"),
            "acquisition_date": props.get("datetime"),
            "bbox": item.get("bbox"),
            "platform": props.get("platform"),
            "gsd": props.get("gsd"),
            "grid_code": props.get("grid:code"),
            "instruments": props.get("instruments"),
            "datatake_id": props.get("eopf:datatake_id"),
            "processing_facility": props.get("processing:facility"),
            # land cover
            "water_pct": stats.get("water", 0.0),
            "vegetation_pct": stats.get("vegetation", 0.0),
            "dark_area_pct": stats.get("dark_area", 0.0),
            "not_vegetated_pct": stats.get("not_vegetated", 0.0),
            "nodata_pct": stats.get("nodata", 0.0),
            "unclassified": stats.get("unclassified", 0.0),
            "snow_pct": props.get("eo:snow_cover", 0),
            # clouds
            "high_proba_clouds": stats.get("high_proba_clouds", 0.0),
            "medium_proba_clouds": stats.get("medium_proba_clouds", 0.0),
            "cloud_shadow": stats.get("cloud_shadow", 0.0),
            "thin_cirrus": stats.get("thin_cirrus", 0.0),
            # illumination and viewing geometry
            "view_azimuth": props.get("view:sun_azimuth", 0),
            "view_sun_elevation": props.get("view:sun_elevation", 0),
            "view_incidence_angle": props.get("view:incidence_angle", 0),
            "sun_elevation": props.get("view:sun_elevation", 0),
            "orbit_state": props.get("sat:orbit_state", "descending"),
        })
        for band, res, url in image_urls(item):
            image_rows.append({"acquisition_id": item.get("id"), "band_name": band,
                               "resolution": res, "file_url": url})

    df = pd.DataFrame(rows)
    df[ACQ_COLUMNS].to_csv("data/mysql_acquisition.csv", index=False)
    df[LAND_COLUMNS].to_csv("data/mysql_land.csv", index=False)
    df[CLOUD_COLUMNS].to_csv("data/mysql_cloud.csv", index=False)
    df[ILLUMINANCE_COLUMNS].to_csv("data/mysql_illuminance.csv", index=False)
    pd.DataFrame(image_rows)[IMAGE_COLUMNS].to_csv("data/mysql_images.csv", index=False)
    print(f"CSVs generated: {len(df)} acquisitions, {len(image_rows)} image files")


if __name__ == "__main__":
    main()
