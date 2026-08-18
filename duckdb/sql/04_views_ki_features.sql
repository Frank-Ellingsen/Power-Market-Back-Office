-- Machine Learning Feature Engineering View
CREATE VIEW vw_ki_features AS
SELECT
    timestamp,
    kraftverk,
    measured_mw,
    expected_mw,
    avvik_mw,
    spotprice_nok_mwh,
    tilrenning_m3s,
    magasin_pct,
    sensor_status,
    
    -- Rolling means
    AVG(measured_mw) OVER (
        PARTITION BY kraftverk 
        ORDER BY timestamp 
        ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
    ) AS roll_mean_3h,
    
    AVG(measured_mw) OVER (
        PARTITION BY kraftverk 
        ORDER BY timestamp 
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS roll_mean_6h,
    
    -- Rolling standard deviation
    STDDEV(measured_mw) OVER (
        PARTITION BY kraftverk 
        ORDER BY timestamp 
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS roll_std_6h,
    
    -- Hydrology delta (current - previous hour)
    tilrenning_m3s - LAG(tilrenning_m3s) OVER (
        PARTITION BY kraftverk 
        ORDER BY timestamp
    ) AS delta_tilrenning,
    
    -- Price delta (current - previous hour)
    spotprice_nok_mwh - LAG(spotprice_nok_mwh) OVER (
        PARTITION BY kraftverk 
        ORDER BY timestamp
    ) AS delta_spot
    
FROM FactProduction;
