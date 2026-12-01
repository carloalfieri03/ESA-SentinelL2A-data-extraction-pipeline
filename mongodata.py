"""Turn the raw STAC dump into NDJSON files for the MongoDB collections.

Input:  data/raw_sentinel_data.json (from import.py)
Output: data/acquisitions.ndjson (one document per acquisition, quality metrics and image links embedded)
        data/land_char.ndjson    (land-cover statistics per acquisition)
"""
import json
from datetime import datetime

# Bands kept for each acquisition: blue, green, red, NIR, true-colour preview, scene classification
TARGET_IMAGES = {"B02": "10m", "B03": "10m", "B04": "10m", "B08": "10m", "TCI": "10m", "SCL": "20m"}
CITY_NAME = "Rome"

LAND_CHAR_FIELDS = ["_id", "acq_month", "acq_year", "acq_season", "bbox", "city_name",
                    "grid_code", "water_pct", "vegetation_pct", "dark_area_pct",
                    "not_vegetated_pct", "snow_pct"]
ACQUISITION_FIELDS = ["_id", "acquisition_date", "acq_month", "acq_year", "acq_season", "bbox",
                      "city_name", "platform", "gsd", "grid_code", "instruments", "datatake_id",
                      "processing_facility", "acq_quality", "images"]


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


def to_document(item):
    props = item["properties"]
    stats = props.get("statistics", {})  # scene classification percentages
    # Date parts are pre-computed so queries can group on them without runtime extraction
    acq_date = datetime.fromisoformat(props.get("datetime").replace("Z", "+00:00"))
    return {
        "_id": item.get("id"),
        "bbox": item.get("bbox"),
        "acq_month": acq_date.month,
        "platform": props.get("platform"),
        "acq_year": acq_date.year,
        "acq_season": get_season(acq_date.month),
        "acquisition_date": props.get("datetime"),
        "gsd": props.get("gsd"),
        "grid_code": props.get("grid:code"),
        "instruments": props.get("instruments"),
        "datatake_id": props.get("eopf:datatake_id"),
        "processing_facility": props.get("processing:facility"),
        "city_name": CITY_NAME,
        # quality metrics embedded as a sub-document (the SQL Cloud and Illuminance tables)
        "acq_quality": {
            "high_proba_clouds": stats.get("high_proba_clouds", 0.0),
            "medium_proba_clouds": stats.get("medium_proba_clouds", 0.0),
            "cloud_shadow": stats.get("cloud_shadow", 0.0),
            "thin_cirrus": stats.get("thin_cirrus", 0.0),
            "view_azimuth": props.get("view:sun_azimuth", 0),
            "view_sun_elevation": props.get("view:sun_elevation", 0),
            "view_incidence_angle": props.get("view:incidence_angle", 0),
            "sun_elevation": props.get("view:sun_elevation", 0),
            "orbit_state": props.get("sat:orbit_state", "descending"),
            "nodata_pct": stats.get("nodata", 0.0),
            "unclassified": stats.get("unclassified", 0.0),
        },
        # land cover
        "water_pct": stats.get("water", 0.0),
        "vegetation_pct": stats.get("vegetation", 0.0),
        "dark_area_pct": stats.get("dark_area", 0.0),
        "not_vegetated_pct": stats.get("not_vegetated", 0.0),
        "snow_pct": props.get("eo:snow_cover", 0),
        # 1:N image files embedded as an array (the SQL Images table)
        "images": image_links(item),
    }


def export_to_ndjson(filename, docs, fields):
    # NDJSON: one document per line, the format mongoimport reads directly
    with open(filename, "w") as f:
        for doc in docs:
            f.write(json.dumps({key: doc.get(key) for key in fields}) + "\n")


def main():
    with open("data/raw_sentinel_data.json") as f:
        data = json.load(f)
    docs = [to_document(item) for item in data]
    export_to_ndjson("data/land_char.ndjson", docs, LAND_CHAR_FIELDS)
    export_to_ndjson("data/acquisitions.ndjson", docs, ACQUISITION_FIELDS)
    print(f"NDJSON generated: {len(docs)} documents")


if __name__ == "__main__":
    main()
