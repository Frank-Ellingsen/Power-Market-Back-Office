import os
import sqlite3
import csv
import glob
import duckdb

def build_sqlite_db():
    print("Initializing SQLite database...")
    # Create sqlite directory if it doesn't exist
    os.makedirs('sqlite', exist_ok=True)
    
    db_path = 'sqlite/backoffice.db'
    if os.path.exists(db_path):
        os.remove(db_path) # Start fresh
        
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 1. Create tables with appropriate types
    print("Creating tables in SQLite...")
    cursor.execute("""
        CREATE TABLE DimKraftverk (
            kraftverk TEXT PRIMARY KEY,
            region TEXT,
            effekt_mw REAL,
            magasin_volum REAL,
            kraftverkstype TEXT
        );
    """)
    
    cursor.execute("""
        CREATE TABLE DimFeiltype (
            feiltype TEXT PRIMARY KEY,
            kategori TEXT,
            kritikalitet INTEGER
        );
    """)
    
    cursor.execute("""
        CREATE TABLE FactProduction (
            timestamp TEXT,
            kraftverk TEXT,
            measured_mw REAL,
            expected_mw REAL,
            avvik_mw REAL,
            spotprice_nok_mwh REAL,
            tilrenning_m3s REAL,
            magasin_pct REAL,
            sensor_status TEXT,
            FOREIGN KEY (kraftverk) REFERENCES DimKraftverk(kraftverk),
            FOREIGN KEY (sensor_status) REFERENCES DimFeiltype(feiltype)
        );
    """)
    
    cursor.execute("""
        CREATE TABLE FactImbalance (
            timestamp TEXT,
            kraftverk TEXT,
            measured_mwh REAL,
            reported_mwh REAL,
            allocated_mwh REAL,
            imbalance_mwh REAL,
            spotprice_eur REAL,
            imbalance_cost_eur REAL,
            FOREIGN KEY (kraftverk) REFERENCES DimKraftverk(kraftverk)
        );
    """)
    
    cursor.execute("""
        CREATE TABLE FactAnomaly (
            timestamp TEXT,
            kraftverk TEXT,
            anomaly_score REAL,
            classification TEXT,
            top_driver TEXT,
            financial_impact_eur REAL,
            recommended_action TEXT,
            feature_importance_json TEXT,
            FOREIGN KEY (kraftverk) REFERENCES DimKraftverk(kraftverk)
        );
    """)
    
    conn.commit()
    
    # 2. Load Dimensions from CSV using standard csv module
    print("Loading DimKraftverk...")
    with open('data/dim_kraftverk.csv', 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader) # skip header
        cursor.executemany("INSERT INTO DimKraftverk VALUES (?, ?, ?, ?, ?)", reader)
        
    print("Loading DimFeiltype...")
    with open('data/feiltype.csv', 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader) # skip header
        cursor.executemany("INSERT INTO DimFeiltype VALUES (?, ?, ?)", reader)
        
    # 3. Load FactProduction day by day
    print("Loading FactProduction...")
    production_files = glob.glob('data/production_day*.csv')
    for fpath in sorted(production_files):
        with open(fpath, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            next(reader) # skip header
            cursor.executemany("INSERT INTO FactProduction VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", reader)
            
    # 4. Load FactImbalance
    print("Loading FactImbalance...")
    with open('data/imbalance.csv', 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader) # skip header
        cursor.executemany("INSERT INTO FactImbalance VALUES (?, ?, ?, ?, ?, ?, ?, ?)", reader)
        
    # 5. Extract FactAnomaly from DuckDB and load into SQLite
    duckdb_path = 'duckdb/backoffice.duckdb'
    if os.path.exists(duckdb_path):
        print("Extracting anomaly predictions from DuckDB...")
        con_ddb = duckdb.connect(duckdb_path)
        anoms = con_ddb.execute("""
            SELECT 
                CAST(timestamp AS VARCHAR), 
                kraftverk, 
                anomaly_score, 
                classification, 
                top_driver, 
                financial_impact_eur,
                recommended_action,
                feature_importance_json 
            FROM FactAnomaly
        """).fetchall()
        con_ddb.close()
        
        print("Loading FactAnomaly into SQLite...")
        cursor.executemany("INSERT INTO FactAnomaly VALUES (?, ?, ?, ?, ?, ?, ?, ?)", anoms)
    else:
        print("Warning: DuckDB database not found, skipping FactAnomaly load.")
        
    conn.commit()
    
    # 6. Verify row counts in SQLite
    print("\nVerification of SQLite Row Counts:")
    tables = ['DimKraftverk', 'DimFeiltype', 'FactProduction', 'FactImbalance', 'FactAnomaly']
    for t in tables:
        cursor.execute(f"SELECT COUNT(*) FROM {t}")
        count = cursor.fetchone()[0]
        print(f"  - {t}: {count} rows")
        
    conn.close()
    print("\nSQLite database built and verified successfully at sqlite/backoffice.db.")

if __name__ == '__main__':
    build_sqlite_db()
