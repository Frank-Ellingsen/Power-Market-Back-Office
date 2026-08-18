import os
import sys
import argparse
import subprocess
import duckdb
import datetime

def run_datalake_stage():
    print("\n========================================================")
    print("STAGE 1: KRAFT DATASJØ PIPELINE (NVE & DUCKDB & SQLITE)")
    print("========================================================")
    
    os.makedirs('data/snapshots', exist_ok=True)
    os.makedirs('duckdb', exist_ok=True)
    os.makedirs('sqlite', exist_ok=True)
    
    # 1. Update NVE MW Master
    print("\n[Stage 1.1] Kjører update_skagerak_master.py...")
    subprocess.run([sys.executable, 'pipelines/update_skagerak_master.py'], check=True)
    
    # 2. DuckDB pipeline.sql
    print("\n[Stage 1.2] Kjører DuckDB pipeline.sql...")
    db_path = 'duckdb/skagerak.duckdb'
    sql_path = 'pipelines/pipeline.sql'
    con = duckdb.connect(db_path)
    with open(sql_path, 'r', encoding='utf-8') as f:
        sql_script = f.read()
    con.execute(sql_script)
    
    current_date = datetime.date.today().isoformat()
    print(f"Eksporterer Parquet-snapshots for {current_date}...")
    con.execute(f"COPY (SELECT * FROM dim_plant) TO 'data/snapshots/dim_plant_{current_date}.parquet' (FORMAT PARQUET)")
    con.execute(f"COPY (SELECT * FROM fact_production) TO 'data/snapshots/fact_production_{current_date}.parquet' (FORMAT PARQUET)")
    con.commit()
    con.close()
    
    # 3. Update SQLite Datalake
    print("\n[Stage 1.3] Kjører update_sqlite_datalake.py...")
    subprocess.run([sys.executable, 'pipelines/update_sqlite_datalake.py'], check=True)
    print("-> Stage 1 fullført.")

def run_backoffice_db_stage():
    print("\n========================================================")
    print("STAGE 2: BACK OFFICE DUCKDB & TIME-SERIES BYGGING")
    print("========================================================")
    print("\n[Stage 2.1] Kjører scripts/build_database.py...")
    subprocess.run([sys.executable, 'scripts/build_database.py'], check=True)
    print("-> Stage 2 fullført.")

def run_ml_stage():
    print("\n========================================================")
    print("STAGE 3: ISOLATION FOREST ML AVVIKSDETEKSJON")
    print("========================================================")
    print("\n[Stage 3.1] Kjører pipelines/run_anomaly_detection.py...")
    subprocess.run([sys.executable, 'pipelines/run_anomaly_detection.py'], check=True)
    
    print("\n[Stage 3.2] Oppdaterer SQLite BackOffice-database (scripts/build_sqlite.py)...")
    subprocess.run([sys.executable, 'scripts/build_sqlite.py'], check=True)
    print("-> Stage 3 fullført.")

def run_reporting_stage():
    print("\n========================================================")
    print("STAGE 4: BACK OFFICE MULTI-SPESIALIST RAPPORTERING")
    print("========================================================")
    print("\n[Stage 4.1] Kjører run_back_office_team.py...")
    subprocess.run([sys.executable, 'run_back_office_team.py'], check=True)
    
    print("\n[Stage 4.2] Bygger standalone GitHub Interactive UI (pipelines/generate_github_ui.py)...")
    subprocess.run([sys.executable, 'pipelines/generate_github_ui.py'], check=True)
    print("-> Stage 4 fullført.")

def main():
    parser = argparse.ArgumentParser(description="Skagerak Kraft - Dataplattform & Back Office Orkestrator")
    parser.add_argument('--datalake', action='store_true', help='Kjør kun Datalake-pipeline (NVE, DuckDB, SQLite)')
    parser.add_argument('--backoffice', action='store_true', help='Kjør kun Back Office ETL og rapportering')
    parser.add_argument('--ml', action='store_true', help='Kjør kun ML Anomaly Detection')
    parser.add_argument('--all', action='store_true', help='Kjør full end-to-end pipeline (Standard)')
    
    args = parser.parse_args()
    
    print("========================================================")
    print("SKAGERAK KRAFT - MASTER DATA & BACK OFFICE ORKESTRATOR")
    print("========================================================")
    
    if args.datalake:
        run_datalake_stage()
    elif args.ml:
        run_ml_stage()
    elif args.backoffice:
        run_backoffice_db_stage()
        run_ml_stage()
        run_reporting_stage()
    else:
        # Default: Full end-to-end run
        run_datalake_stage()
        run_backoffice_db_stage()
        run_ml_stage()
        run_reporting_stage()
        
    print("\n========================================================")
    print("=== FULL MASTER PIPELINE FULLFØRT UTEN FEIL ===")
    print("========================================================")

if __name__ == '__main__':
    main()
