CREATE TABLE IF NOT EXISTS FactProduction (
    timestamp TIMESTAMP,
    kraftverk VARCHAR,
    measured_mw DOUBLE,
    expected_mw DOUBLE,
    avvik_mw DOUBLE,
    spotprice_nok_mwh DOUBLE,
    tilrenning_m3s DOUBLE,
    magasin_pct DOUBLE,
    sensor_status VARCHAR
);

CREATE TABLE IF NOT EXISTS FactImbalance (
    timestamp TIMESTAMP,
    kraftverk VARCHAR,
    measured_mwh DOUBLE,
    reported_mwh DOUBLE,
    allocated_mwh DOUBLE,
    imbalance_mwh DOUBLE,
    spotprice_eur DOUBLE,
    imbalance_cost_eur DOUBLE
);

CREATE TABLE IF NOT EXISTS DimKraftverk (
    kraftverk VARCHAR PRIMARY KEY,
    region VARCHAR,
    effekt_mw DOUBLE,
    magasin_volum DOUBLE,
    kraftverkstype VARCHAR
);

CREATE TABLE IF NOT EXISTS DimFeiltype (
    feiltype VARCHAR PRIMARY KEY,
    kategori VARCHAR,
    kritikalitet INTEGER
);

CREATE TABLE IF NOT EXISTS FactAnomaly (
    timestamp TIMESTAMP,
    kraftverk VARCHAR,
    anomaly_score DOUBLE,
    classification VARCHAR,
    top_driver VARCHAR,
    financial_impact_eur DOUBLE,
    recommended_action VARCHAR,
    feature_importance_json VARCHAR
);
