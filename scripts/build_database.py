import os
import duckdb

def build_db():
    print("Initializing DuckDB database...")
    # Create duckdb directory if it doesn't exist
    os.makedirs('duckdb', exist_ok=True)
    
    db_path = 'duckdb/backoffice.duckdb'
    if os.path.exists(db_path):
        os.remove(db_path) # Start fresh
        
    con = duckdb.connect(db_path)
    
    # 1. Run DDL schema
    print("Creating tables (01_schema.sql)...")
    with open('duckdb/sql/01_schema.sql', 'r', encoding='utf-8') as f:
        con.execute(f.read())
        
    # 2. Load data
    print("Loading datasets from CSV (02_load_data.sql)...")
    with open('duckdb/sql/02_load_data.sql', 'r', encoding='utf-8') as f:
        con.execute(f.read())
        
    # 3. Create views
    print("Creating analytical views (03_views_analysis.sql)...")
    with open('duckdb/sql/03_views_analysis.sql', 'r', encoding='utf-8') as f:
        con.execute(f.read())
        
    # 4. Create KI features view
    print("Creating ML feature view (04_views_ki_features.sql)...")
    with open('duckdb/sql/04_views_ki_features.sql', 'r', encoding='utf-8') as f:
        con.execute(f.read())
        
    con.close()
    print("DuckDB database built successfully.")

if __name__ == '__main__':
    build_db()
