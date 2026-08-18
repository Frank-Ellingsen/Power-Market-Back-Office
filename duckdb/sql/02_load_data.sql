-- Load dimension tables
INSERT INTO DimKraftverk SELECT * FROM read_csv_auto('data/dim_kraftverk.csv');
INSERT INTO DimFeiltype SELECT * FROM read_csv_auto('data/feiltype.csv');

-- Load fact tables
INSERT INTO FactProduction SELECT * FROM read_csv_auto('data/production_day*.csv');
INSERT INTO FactImbalance SELECT * FROM read_csv_auto('data/imbalance.csv');
