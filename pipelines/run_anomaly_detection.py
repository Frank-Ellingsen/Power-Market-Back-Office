import os
import duckdb
import pandas as pd
import numpy as np
import json
from sklearn.ensemble import IsolationForest

def run_ml_pipeline(db_path='duckdb/backoffice.duckdb'):
    print(f"Connecting to DuckDB at {db_path}...")
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Database not found at {db_path}. Run build_database.py first.")
        
    con = duckdb.connect(db_path)
    
    print("Loading features from vw_ki_features view...")
    query = """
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
            roll_mean_3h,
            roll_mean_6h,
            roll_std_6h,
            delta_tilrenning,
            delta_spot
        FROM vw_ki_features
        ORDER BY kraftverk, timestamp
    """
    df = con.execute(query).fetchdf()
    
    # Feature columns for training
    feature_cols = [
        'measured_mw', 'expected_mw', 'avvik_mw', 'spotprice_nok_mwh',
        'tilrenning_m3s', 'magasin_pct', 'roll_mean_3h', 'roll_mean_6h',
        'roll_std_6h', 'delta_tilrenning', 'delta_spot'
    ]
    
    # 1. Preprocess: Fill NaNs (first rows of rolling/lag features)
    X = df[feature_cols].copy().fillna(0.0)
    
    print("Training Isolation Forest model (contamination=0.02)...")
    model = IsolationForest(
        n_estimators=120,
        contamination=0.02,
        random_state=42
    )
    model.fit(X)
    
    print("Predicting anomalies and decision function scores...")
    raw_scores = model.decision_function(X)
    preds = model.predict(X)
    
    # Normalize anomaly score to [0, 1] range where 1 is highly anomalous
    anomaly_scores = -raw_scores
    min_score = anomaly_scores.min()
    max_score = anomaly_scores.max()
    if max_score != min_score:
        normalized_scores = (anomaly_scores - min_score) / (max_score - min_score)
    else:
        normalized_scores = np.zeros_like(anomaly_scores)
        
    df['anomaly_score'] = normalized_scores
    df['anomaly_pred'] = preds
    
    # 2. Local Feature Importance (Top Driver) using Z-scores
    print("Computing local feature importances (Z-scores)...")
    X_mean = X.mean()
    X_std = X.std().replace(0, 1.0)
    z_scores = (X - X_mean) / X_std
    
    top_drivers = []
    importance_jsons = []
    
    for idx in range(len(df)):
        row_z = z_scores.iloc[idx].abs()
        top_feature = row_z.idxmax()
        top_drivers.append(top_feature)
        feat_imp = {feat: round(float(row_z[feat]), 2) for feat in feature_cols}
        importance_jsons.append(json.dumps(feat_imp))
        
    df['top_driver'] = top_drivers
    df['feature_importance_json'] = importance_jsons
    
    # 3. Diagnose Anomaly Classifications & Financial Impact & Action Recommendation
    classifications = []
    actions = []
    impacts_eur = []
    
    eur_nok_rate = 11.20
    
    for idx, row in df.iterrows():
        # Financial impact proxy: ABS(deviation) * (SpotPrice / 11.20) * 1.10 (penalty markup)
        spot_eur = row['spotprice_nok_mwh'] / eur_nok_rate
        impact = abs(row['avvik_mw']) * spot_eur * 1.10
        
        if row['anomaly_pred'] == -1: # Flagged as anomaly
            if row['measured_mw'] < 1.0 and row['expected_mw'] > 5.0:
                cls = 'MEASUREMENT_OUT'
                act = 'Varsle driftssentral: Målepunkt nede. Send tekniker for fysisk inspeksjon.'
            elif row['sensor_status'] == 'COMM_DROP':
                cls = 'COMM_DROP'
                act = 'Statnett/Elhub telemetri-resynk. Sjekk RTU/fiber-samband.'
            elif row['sensor_status'] == 'SENSOR_DRIFT' or (abs(row['avvik_mw']) > 1.5 and row['roll_std_6h'] < 1.0):
                cls = 'SENSOR_DRIFT'
                act = 'Kalibrer turbin-flowmåler og trykksensor. Avstem mot nominell virkningsgrad.'
            else:
                cls = 'UNEXPECTED_DEVIATION'
                act = 'Krafthandel/Dispatch: Juster produksjonsplan eller meld korreksjon før D+5.'
        else:
            cls = 'NORMAL'
            act = 'Ingen aksjon nødvendig (Innenfor toleransegrense).'
            impact = 0.0
            
        classifications.append(cls)
        actions.append(act)
        impacts_eur.append(round(impact, 2))
        
    df['classification'] = classifications
    df['recommended_action'] = actions
    df['financial_impact_eur'] = impacts_eur
    
    # 4. Write back to DuckDB table FactAnomaly
    print("Writing FactAnomaly table to DuckDB...")
    con.execute("""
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
    """)
    
    # Re-create table to handle schema update cleanly if required
    con.execute("DROP TABLE IF EXISTS FactAnomaly;")
    con.execute("""
        CREATE TABLE FactAnomaly (
            timestamp TIMESTAMP,
            kraftverk VARCHAR,
            anomaly_score DOUBLE,
            classification VARCHAR,
            top_driver VARCHAR,
            financial_impact_eur DOUBLE,
            recommended_action VARCHAR,
            feature_importance_json VARCHAR
        );
    """)
    
    insert_df = df[[
        'timestamp', 'kraftverk', 'anomaly_score', 
        'classification', 'top_driver', 'financial_impact_eur',
        'recommended_action', 'feature_importance_json'
    ]].copy()
    
    insert_df['timestamp'] = insert_df['timestamp'].astype(str)
    
    con.execute("INSERT INTO FactAnomaly SELECT * FROM insert_df")
    count = con.execute("SELECT COUNT(*) FROM FactAnomaly").fetchone()[0]
    anom_count = con.execute("SELECT COUNT(*) FROM FactAnomaly WHERE classification != 'NORMAL'").fetchone()[0]
    total_impact = con.execute("SELECT ROUND(SUM(financial_impact_eur), 2) FROM FactAnomaly").fetchone()[0]
    
    print(f"FactAnomaly table written successfully with {count} records.")
    print(f"  - Detected Anomalies: {anom_count}")
    print(f"  - Total Financial Impact at Risk: €{total_impact:,.2f}")
    
    con.close()
    print("ML anomaly pipeline execution finished successfully.")

if __name__ == '__main__':
    run_ml_pipeline()
