"""Turn the raw STAC dump into NDJSON files for the MongoDB collections used in mongodb/queries.mongodb.js.

Input:  data/raw_sentinel_data.json (from import.py)
Output: data/acquisitions.ndjson   one document per acquisition: cloud and illumination metrics and
                                   image links embedded, total cloud obscuration pre-computed
        data/land_analytics.ndjson land-cover statistics per acquisition
"""
import json
from datetime import datetime

# Bands kept for each acquisition: blue, green, red, NIR, true-colour preview, scene classification
TARGET_IMAGES = {"B02": "10m", "B03": "10m", "B04": "10m", "B08": "10m", "TCI": "10m", "SCL": "20m"}
CITY_NAME = "Rome"


def get_season(month):
    if month in (12, 1, 2):
        return "Winter"
    if month in (3, 4, 5):
        return "Spring"
    if month in (6, 7, 8):
        return "Summer"
    return "Autumn"


def image_links(item):
    """HTTPS download link of each target band of one STAC item."""
    links = []
    for band, res in TARGET_IMAGES.items():
        asset_key = f"{band}_{res}"  # STAC asset names carry the resolution: B04_10m, TCI_10m, SCL_20m
        asset = item.get("assets", {}).get(asset_key, {})
        url = asset.get("alternate", {}).get("https", {}).get("href")
        if url:
            links.append({"band_name": band, "resolution": res, "file_url": url})
    return links


def to_documents(item):
    """One STAC item -> (acquisitions document, land_analytics document)."""
    props = item["properties"]
    stats = props.get("statistics", {})  # scene classification percentages
    acq_date = datetime.fromisoformat(props.get("datetime").replace("Z", "+00:00"))

    # Fields shared by both collections; date parts are pre-computed so queries can group on them
    common = {
        "acquisition_id": item.get("id"),
        "acquisition_date": props.get("datetime"),
        "acq_month": acq_date.month,
        "acq_year": acq_date.year,
        "acq_season": get_season(acq_date.month),
        "city_name": CITY_NAME,
        "grid_code": props.get("grid:code"),
        "bbox": item.get("bbox"),
    }

    clouds = {
        "high_proba_clouds": stats.get("high_proba_clouds", 0.0),
        "medium_proba_clouds": stats.get("medium_proba_clouds", 0.0),
        "cloud_shadow": stats.get("cloud_shadow", 0.0),
        "thin_cirrus": stats.get("thin_cirrus", 0.0),
    }
    # Same obscuration score the SQL queries compute at runtime, stored once here
    clouds["total_obscuration"] = round(sum(clouds.values()), 6)

    acquisition = {
        **common,
        "platform": props.get("platform"),
        "gsd": props.get("gsd"),
        "instruments": props.get("instruments"),
        "datatake_id": props.get("eopf:datatake_id"),
        "processing_facility": props.get("processing:facility"),
        "clouds": clouds,  # the SQL Cloud table, embedded
        "illuminance": {   # the SQL Illuminance table, embedded
            "sun_azimuth": props.get("view:sun_azimuth", 0),
            "sun_elevation": props.get("view:sun_elevation", 0),
            "view_incidence_angle": props.get("view:incidence_angle", 0),
            "orbit_state": props.get("sat:orbit_state", "descending"),
        },
        "nodata_pct": stats.get("nodata", 0.0),
        "unclassified": stats.get("unclassified", 0.0),
        "images": image_links(item),  # the SQL Images table (1:N), embedded as an array
    }
    land = {
        **common,
        "water_pct": stats.get("water", 0.0),
        "vegetation_pct": stats.get("vegetation", 0.0),
        "dark_area_pct": stats.get("dark_area", 0.0),
        "not_vegetated_pct": stats.get("not_vegetated", 0.0),
        "snow_pct": props.get("eo:snow_cover", 0),
    }
    return acquisition, land


def export_to_ndjson(filename, docs):
    # NDJSON: one document per line, the format mongoimport reads directly
    with open(filename, "w") as f:
        for doc in docs:
            f.write(json.dumps(doc) + "\n")


def main():
    with open("data/raw_sentinel_data.json") as f:
        data = json.load(f)
    pairs = [to_documents(item) for item in data]
    export_to_ndjson("data/acquisitions.ndjson", [acq for acq, _ in pairs])
    export_to_ndjson("data/land_analytics.ndjson", [land for _, land in pairs])
    print(f"NDJSON generated: {len(pairs)} acquisitions")


if __name__ == "__main__":
    main()
