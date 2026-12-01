# Sentinel-2 Metadata Catalogue: Copernicus STAC → PostgreSQL & MongoDB

A small Earth-observation metadata catalogue for **Rome (2020–2024)**. It downloads Sentinel-2 L2A acquisition metadata from the **Copernicus Data Space STAC API** and models it in two databases:

- a **PostgreSQL** schema, with query optimisation (keys, B-tree and composite indexes, materialized views, query rewrites), with timings measured before and after each change
- a document model in **MongoDB**, migrated from the relational design, with the same ten analytical queries rewritten as aggregation pipelines

The queries answer questions an EO data user would ask: which months give the clearest images, which acquisitions to download for a period with little cloud cover, when data-loss events happened, and how land cover changes by season.

Data Management course project, Sapienza University of Rome, group of 2 (Carlo Alberto Alfieri, Mariapia Sorrentino). Project presentation slides: [docs/presentation.pdf](docs/presentation.pdf).

Repository cleanup and documentation were done with help from Claude (AI); the design, queries and optimisations are our own.

## Dataset

| | |
|---|---|
| Source | [Copernicus Data Space STAC API](https://stac.dataspace.copernicus.eu/v1/), collection `sentinel-2-l2a` |
| Area | Rome bounding box, covered by 3 Sentinel-2 tiles (MGRS 32TQM, 33TTG, 33TUG) |
| Period | January 2020 – December 2024 |
| Size | 1,486 acquisitions (Sentinel-2A: 732, Sentinel-2B: 754) |
| Per acquisition | footprint, platform, tile, processing info; scene-classification percentages (cloud, cirrus, shadow, water, vegetation, snow, no-data); sun and viewing geometry; download links to band files |

## Pipeline

```mermaid
flowchart LR
    A[Copernicus STAC API] -->|import.py| B[raw_sentinel_data.json]
    B -->|sqldata.py| C[5 CSV files]
    B -->|mongodata.py| D[2 NDJSON files]
    C --> E[(PostgreSQL)]
    D --> F[(MongoDB)]
```

- **`import.py`**: queries the STAC API one year at a time, so a gateway timeout on one request doesn't lose the rest, and saves every item as JSON.
- **`sqldata.py`**: flattens each item into rows for the five relational tables.
- **`mongodata.py`**: builds one document per acquisition, with the quality metrics and image links embedded, and pre-computes month, year and season.

## Data model

### PostgreSQL (normalised)

| Table | Relation to `Acquisitions` | Content |
|---|---|---|
| `Acquisitions` | — | id, date, footprint, platform, tile, processing facility |
| `Land` | 1:1 | land-cover percentages, no-data, unclassified |
| `Cloud` | 1:1 | high/medium-probability cloud, cloud shadow, thin cirrus |
| `Illuminance` | 1:1 | sun azimuth and elevation, viewing incidence angle, orbit direction |
| `Images` | 1:N | one row per band file (band, resolution, URL) |
| `dim_cities` | lookup on tile | maps tiles to a city name |

Schema: [sql/createDB.sql](sql/createDB.sql).

### MongoDB (document model)

- **`acquisitions`**: one document per acquisition. The `Cloud` and `Illuminance` rows are embedded as `clouds` and `illuminance` sub-documents, and the `Images` rows as an `images` array.
- **`land_analytics`**: land-cover statistics per acquisition, with the same date and city fields so it can be grouped on its own.

### From SQL to MongoDB

The relational schema avoids duplication but needs up to four joins per query. The document model is designed around the read patterns:

- **Embedding instead of joining.** Data always read together (quality metrics, image links) lives in the same document, so most pipelines need no `$lookup` at all.
- **Pre-computed fields.** Month, year, season and the total cloud obscuration are computed once at load time, instead of `EXTRACT(...)` and sums on every query.
- **The trade-off.** Some fields are duplicated across documents. Updates are rare in an archive of past acquisitions, so read speed matters more.

## Queries and optimisations

Each query is written for both databases: SQL with explanations and timings in [sql/queries.md](sql/queries.md), MongoDB versions in [mongodb/queries.mongodb.js](mongodb/queries.mongodb.js).

| # | Question | SQL techniques | MongoDB techniques |
|---|---|---|---|
| 1 | Best months to acquire images (low clouds, high sun) | primary/foreign keys, indexes on join columns | index on `city_name`, no joins |
| 2 | Seasonal land-cover averages | materialized view | group on pre-computed season |
| 3 | Data-loss events (no-data spikes) | composite expression index on year and month | `$group` + `$expr` filter |
| 4 | Months with above-average vegetation | materialized view + baseline subquery | `$setWindowFields` (window function) |
| 5 | Download links for clear images in a period | multi-table join with filter | compound index, `$unwind` |
| 6 | Platform comparison (Sentinel-2A vs 2B) | aggregation with `HAVING` | indexed `$lookup` |
| 7 | Clear-water images with good illumination | `EXCEPT` set difference | positive filters after `$lookup` |
| 8 | Band inventory by scientific use | `CASE` inside `GROUP BY` | `$switch` |
| 9 | Cloud filter (drop > 50 % cloud) | composite index, anti-join | index on the embedded cloud field |
| 10 | Greenest year | single-pass aggregation with `LIMIT 1` | `$sort` + `$limit` |

### Optimizations measured effects

PostgreSQL optimisations are compared on execution time, the work the database itself does. pgAdmin's end-to-end query time is dominated by client overhead on tables of about 1,500 rows, so it is not a reliable measure at this size.

| Query | Optimisation | Before | After |
|---|---|---|---|
| SQL 1 | keys + indexes on join columns | 1.50 ms | 0.32 ms |
| SQL 2 | materialized view | 0.11 ms | 0.03 ms |
| SQL 3 | composite expression index | 1.42 ms | 0.68 ms |
| SQL 9 | composite index | 0.61 ms | 0.43 ms |
| MongoDB 1 | index on `city_name` | 18 ms | 7 ms |
| MongoDB 6 | index on the `$lookup` key | 6,056 ms | 591 ms |
| MongoDB 9 | index on `clouds.high_proba_clouds` | 5 ms | 2 ms |

## Repository structure

```
.
├── import.py            # STAC API → data/raw_sentinel_data.json
├── sqldata.py           # raw JSON → CSV files for PostgreSQL
├── mongodata.py         # raw JSON → NDJSON files for MongoDB
├── sql/
│   ├── createDB.sql     # final schema
│   └── queries.md       # 10 queries, optimisations, timings, explanations
├── mongodb/
│   └── queries.mongodb.js
├── data/                # NDJSON files used for the MongoDB collections
├── docs/
│   └── presentation.pdf
├── pyproject.toml
└── uv.lock
```

The raw JSON and the CSV files are not committed because of their size; the scripts regenerate them.

## How to reproduce

Requires Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python import.py      # downloads the metadata (a few minutes)
uv run python sqldata.py     # CSV files for PostgreSQL
uv run python mongodata.py   # NDJSON files for MongoDB
```

- **PostgreSQL:** run `sql/createDB.sql`, then load the CSV files into their tables (we used pgAdmin's import tool).
- **MongoDB:** import each NDJSON file into the collection of the same name (`acquisitions`, `land_analytics`), e.g. `mongoimport --db sentinel_data --collection acquisitions --file data/acquisitions.ndjson`.

The NDJSON files in `data/` come from the original download, made before a band-lookup bug was fixed, so they contain links for B02, B03, B04 and B08 only. Re-running the pipeline also adds the true-colour preview (TCI) and the scene-classification map (SCL).
