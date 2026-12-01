"""Download Sentinel-2 L2A metadata for an area of interest from the Copernicus Data Space STAC API.

Output: data/raw_sentinel_data.json (all STAC items) and data/single_file.json (one item, for inspection).
"""
import json
import time
from pathlib import Path

import pystac_client

STAC_URL = "https://stac.dataspace.copernicus.eu/v1/"
COLLECTION = "sentinel-2-l2a"
YEARS = ["2020", "2021", "2022", "2023", "2024"]

RAW_FILE = Path("data/raw_sentinel_data.json")
SAMPLE_FILE = Path("data/single_file.json")

REDOWNLOAD = False  # True deletes the existing downloads and fetches everything again

# Area of interest: Rome (GeoJSON polygon, lon/lat)
AOI = {
    "type": "Polygon",
    "coordinates": [
        [[12.314987, 41.797936], [12.66861, 41.797936], [12.66861, 42.005938],
         [12.314987, 42.005938], [12.314987, 41.797936]]
    ],
}
# Milan, used in an earlier run:
# [[9.297867, 45.482281], [9.264908, 45.543389], [9.106979, 45.537137],
#  [9.07608, 45.451461], [9.197617, 45.423998], [9.297867, 45.482281]]


def fetch_items():
    print("Connecting to Copernicus STAC API...")
    catalog = pystac_client.Client.open(STAC_URL)
    items = []

    # One search per year keeps each request small enough to avoid gateway timeouts
    for year in YEARS:
        print(f"\n--- Fetching metadata for {year} ---")
        search = catalog.search(
            collections=[COLLECTION],
            intersects=AOI,
            datetime=f"{year}-01-01/{year}-12-31",
        )
        try:
            for item in search.items():
                items.append(item.to_dict())
                if len(items) % 50 == 0:
                    print(f"Fetched {len(items)} items so far...")
                    time.sleep(1)  # be gentle with the public API
        except Exception as e:
            # A 504 on one year should not lose the years already downloaded
            print(f"Warning: error while fetching {year}: {e}. Moving on to the next year.")
            time.sleep(5)

    return items


def main():
    if REDOWNLOAD:
        for f in (RAW_FILE, SAMPLE_FILE):
            if f.exists():
                f.unlink()
                print(f"Deleted {f}")

    if RAW_FILE.exists():
        print(f"{RAW_FILE} already exists: set REDOWNLOAD = True to fetch it again.")
        return

    items = fetch_items()
    print(f"\nExtraction complete: {len(items)} Sentinel-2 acquisitions found.")
    if not items:
        print("No data fetched. Check the API status and the area of interest.")
        return

    RAW_FILE.parent.mkdir(parents=True, exist_ok=True)
    SAMPLE_FILE.write_text(json.dumps(items[0], indent=4))
    RAW_FILE.write_text(json.dumps(items, indent=4))
    print(f"Saved {RAW_FILE}")


if __name__ == "__main__":
    main()
