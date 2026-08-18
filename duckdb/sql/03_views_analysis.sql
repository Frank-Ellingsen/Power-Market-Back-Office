-- Deviation Analysis View
CREATE VIEW vw_avvik AS
SELECT
    timestamp,
    kraftverk,
    measured_mw,
    expected_mw,
    avvik_mw,
    sensor_status,
    CASE
        WHEN ABS(avvik_mw) > 2.0 THEN 'Critical'
        WHEN ABS(avvik_mw) > 1.0 THEN 'Moderate'
        ELSE 'Normal'
    END AS avvik_kategori
FROM FactProduction;

-- Hydrology vs Production View
CREATE VIEW vw_hydro_prod AS
SELECT
    timestamp,
    kraftverk,
    measured_mw,
    tilrenning_m3s,
    magasin_pct
FROM FactProduction;

-- Imbalance Cost and Deviation View
CREATE VIEW vw_imbalance_effect AS
SELECT
    i.timestamp,
    i.kraftverk,
    i.measured_mwh,
    i.reported_mwh,
    i.imbalance_mwh,
    i.spotprice_eur,
    i.imbalance_cost_eur,
    p.avvik_mw,
    p.sensor_status
FROM FactImbalance i
JOIN FactProduction p
  ON i.timestamp = p.timestamp 
 AND i.kraftverk = p.kraftverk;
