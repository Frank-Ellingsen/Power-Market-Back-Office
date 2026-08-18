-- 1. Staging tables from CSV
CREATE OR REPLACE TABLE stg_dim_plant AS
SELECT * FROM read_csv_auto('data/skagerak_master_updated.csv', delim=';');

CREATE OR REPLACE TABLE stg_fact_production AS
SELECT * FROM read_csv_auto('data/skagerak_production.csv', delim=';');

-- 2. Materialized Dimensions
CREATE OR REPLACE TABLE dim_plant AS
SELECT DISTINCT * FROM stg_dim_plant;

CREATE OR REPLACE TABLE dim_pricearea AS
SELECT DISTINCT
    PriceArea,
    CASE
        WHEN PriceArea = 'NO1' THEN 'Østlandet'
        WHEN PriceArea = 'NO2' THEN 'Sørlandet/Rogaland'
        WHEN PriceArea = 'NO5' THEN 'Vestland'
    END AS RegionName
FROM dim_plant;

CREATE OR REPLACE TABLE dim_river AS
SELECT DISTINCT
    Watercourse,
    CASE
        WHEN Watercourse = 'Skiensvassdraget' THEN 'Skiensvassdraget'
        WHEN Watercourse = 'Sira-Kvina' THEN 'Sira-Kvina'
        WHEN Watercourse = 'Ulla-Førre' THEN 'Ulla-Førre'
        WHEN Watercourse = 'Arendalsvassdraget' THEN 'Arendal'
        WHEN Watercourse = 'Numedalsvassdraget' THEN 'Numedal'
        WHEN Watercourse = 'Begnavassdraget' THEN 'Begna'
        WHEN Watercourse = 'Kragerøvassdraget' THEN 'Kragerø'
        WHEN Watercourse = 'Siljanvassdraget' THEN 'Siljan'
        WHEN Watercourse = 'Folgefonna' THEN 'Hardanger'
        ELSE 'Andre'
    END AS MainBasin
FROM dim_plant;

-- 3. Fact Table with Incremental Refresh (Upsert)
CREATE TABLE IF NOT EXISTS fact_production (
    PlantId VARCHAR,
    Year INTEGER,
    Month INTEGER,
    Scenario VARCHAR,
    GWh DOUBLE
);

-- Delete overlapping rows to enable upsert
DELETE FROM fact_production fp
USING stg_fact_production s
WHERE fp.PlantId = s.PlantId
  AND fp.Year = s.Year
  AND fp.Month = s.Month
  AND fp.Scenario = s.Scenario;

-- Insert new rows
INSERT INTO fact_production
SELECT * FROM stg_fact_production;

-- 4. Materialized Views (Summary Tables)
CREATE OR REPLACE TABLE mv_pricearea_summary AS
SELECT
    PriceArea,
    ROUND(SUM(Yearly_GWh), 1) AS total_GWh,
    ROUND(SUM(MW), 1) AS total_MW,
    ROUND(SUM(Yearly_GWh) / NULLIF(SUM(MW), 0), 2) AS gwh_per_mw
FROM dim_plant
GROUP BY PriceArea;

CREATE OR REPLACE TABLE mv_river_summary AS
SELECT
    Watercourse,
    ROUND(SUM(Yearly_GWh), 1) AS total_GWh,
    ROUND(SUM(MW), 1) AS total_MW,
    ROUND(SUM(Yearly_GWh) / NULLIF(SUM(MW), 0), 2) AS gwh_per_mw
FROM dim_plant
GROUP BY Watercourse;

CREATE OR REPLACE TABLE mv_adjusted_production AS
SELECT
    p.PlantId,
    p.Name,
    pr.Year,
    pr.Month,
    pr.Scenario,
    ROUND(pr.GWh * (p.Share_percent / 100.0), 2) AS adjusted_GWh
FROM fact_production pr
JOIN dim_plant p USING (PlantId);

-- 5. Export daily history snapshots will be handled by run_pipeline.py
