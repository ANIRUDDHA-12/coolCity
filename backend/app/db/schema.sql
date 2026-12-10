-- Live schema (matches CLAUDE.md). Run once against the PostGIS database.
-- The Docker volume already exists, so load it manually:
--   Get-Content backend\app\db\schema.sql | docker exec -i coolcity_postgis psql -U postgres -d coolcity

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS wards (
    ward_id             INTEGER PRIMARY KEY,
    ward_name           VARCHAR,
    geom                GEOMETRY(MultiPolygon, 4326),
    population          INTEGER,
    area_sqm            FLOAT,
    lst_mean            FLOAT,
    ndvi_mean           FLOAT,
    hvi_score           FLOAT,
    impervious_fraction FLOAT,
    distance_to_coast   FLOAT,
    cluster_id          INTEGER
);

CREATE INDEX IF NOT EXISTS idx_wards_geom ON wards USING GIST(geom);

CREATE TABLE IF NOT EXISTS ward_metrics_yearly (
    ward_id   INTEGER NOT NULL REFERENCES wards(ward_id),
    year      INTEGER NOT NULL,
    lst_mean  FLOAT,
    ndvi_mean FLOAT,
    PRIMARY KEY (ward_id, year)
);

-- Run after loading ward boundaries, to catch bad geometries early:
-- UPDATE wards SET geom = ST_MakeValid(geom) WHERE NOT ST_IsValid(geom);
