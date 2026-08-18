import os
import sqlite3
import csv

def update_sqlite():
    print("Initializing SQLite Datalake Database...")
    os.makedirs('sqlite', exist_ok=True)
    db_path = 'sqlite/skagerak.db'
    
    if os.path.exists(db_path):
        os.remove(db_path) # Start fresh
        
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 1. Create tables
    print("Creating tables in SQLite...")
    cursor.execute("""
        CREATE TABLE DimPlant (
            PlantId TEXT PRIMARY KEY,
            Name TEXT,
            Watercourse TEXT,
            County TEXT,
            PriceArea TEXT,
            Type TEXT,
            Share_percent REAL,
            Yearly_GWh REAL,
            MW REAL
        );
    """)
    
    cursor.execute("""
        CREATE TABLE DimPriceArea (
            PriceArea TEXT PRIMARY KEY,
            RegionName TEXT
        );
    """)
    
    cursor.execute("""
        CREATE TABLE DimRiver (
            Watercourse TEXT PRIMARY KEY,
            MainBasin TEXT
        );
    """)
    
    cursor.execute("""
        CREATE TABLE FactProduction (
            PlantId TEXT,
            Year INTEGER,
            Month INTEGER,
            Scenario TEXT,
            GWh REAL,
            FOREIGN KEY (PlantId) REFERENCES DimPlant(PlantId)
        );
    """)
    
    cursor.execute("""
        CREATE TABLE mv_pricearea_summary (
            PriceArea TEXT,
            total_GWh REAL,
            total_MW REAL,
            gwh_per_mw REAL
        );
    """)
    
    cursor.execute("""
        CREATE TABLE mv_river_summary (
            Watercourse TEXT,
            total_GWh REAL,
            total_MW REAL,
            gwh_per_mw REAL
        );
    """)
    
    cursor.execute("""
        CREATE TABLE mv_adjusted_production (
            PlantId TEXT,
            Name TEXT,
            Year INTEGER,
            Month INTEGER,
            Scenario TEXT,
            adjusted_GWh REAL
        );
    """)
    
    conn.commit()
    
    # 2. Load DimPlant from updated master CSV
    print("Loading DimPlant from skagerak_master_updated.csv...")
    with open('data/skagerak_master_updated.csv', 'r', encoding='utf-8') as f:
        reader = csv.reader(f, delimiter=';')
        next(reader) # skip header
        # Columns: PlantId, Name, Watercourse, County, PriceArea, Type, Share_percent, Yearly_GWh, MW
        plants_data = []
        for row in reader:
            # Handle empty MW values by converting to None (Null in SQLite)
            mw_val = float(row[8]) if row[8] else None
            plants_data.append((
                row[0], row[1], row[2], row[3], row[4], row[5], 
                float(row[6]), float(row[7]), mw_val
            ))
        cursor.executemany("INSERT INTO DimPlant VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", plants_data)
        
    # 3. Populate DimPriceArea and DimRiver dynamically
    print("Populating DimPriceArea and DimRiver...")
    cursor.execute("""
        INSERT INTO DimPriceArea (PriceArea, RegionName)
        SELECT DISTINCT 
            PriceArea,
            CASE 
                WHEN PriceArea = 'NO1' THEN 'Østlandet'
                WHEN PriceArea = 'NO2' THEN 'Sørlandet/Rogaland'
                WHEN PriceArea = 'NO5' THEN 'Vestland'
            END
        FROM DimPlant;
    """)
    
    cursor.execute("""
        INSERT INTO DimRiver (Watercourse, MainBasin)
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
            END
        FROM DimPlant;
    """)
    
    # 4. Load FactProduction from production CSV
    print("Loading FactProduction...")
    with open('data/skagerak_production.csv', 'r', encoding='utf-8') as f:
        reader = csv.reader(f, delimiter=';')
        next(reader) # skip header
        # Columns: PlantId, Year, Month, Scenario, GWh
        prod_data = []
        for row in reader:
            prod_data.append((row[0], int(row[1]), int(row[2]), row[3], float(row[4])))
        cursor.executemany("INSERT INTO FactProduction VALUES (?, ?, ?, ?, ?)", prod_data)
        
    # 5. Populate summary tables (Materialized Views equivalent)
    print("Populating materialized summaries...")
    cursor.execute("""
        INSERT INTO mv_pricearea_summary
        SELECT 
            PriceArea,
            ROUND(SUM(Yearly_GWh), 1),
            ROUND(SUM(MW), 1),
            ROUND(SUM(Yearly_GWh) / NULLIF(SUM(MW), 0), 2)
        FROM DimPlant
        GROUP BY PriceArea;
    """)
    
    cursor.execute("""
        INSERT INTO mv_river_summary
        SELECT 
            Watercourse,
            ROUND(SUM(Yearly_GWh), 1),
            ROUND(SUM(MW), 1),
            ROUND(SUM(Yearly_GWh) / NULLIF(SUM(MW), 0), 2)
        FROM DimPlant
        GROUP BY Watercourse;
    """)
    
    cursor.execute("""
        INSERT INTO mv_adjusted_production
        SELECT 
            p.PlantId,
            p.Name,
            pr.Year,
            pr.Month,
            pr.Scenario,
            ROUND(pr.GWh * (p.Share_percent / 100.0), 2)
        FROM FactProduction pr
        JOIN DimPlant p ON pr.PlantId = p.PlantId;
    """)
    
    conn.commit()
    
    # 6. Verification
    print("\nVerification of SQLite Datalake Row Counts:")
    tables = [
        'DimPlant', 'DimPriceArea', 'DimRiver', 'FactProduction', 
        'mv_pricearea_summary', 'mv_river_summary', 'mv_adjusted_production'
    ]
    for t in tables:
        cursor.execute(f"SELECT COUNT(*) FROM {t}")
        count = cursor.fetchone()[0]
        print(f"  - {t}: {count} rows")
        
    conn.close()
    print("\nSQLite datalake database synced successfully at sqlite/skagerak.db.")

if __name__ == '__main__':
    update_sqlite()
