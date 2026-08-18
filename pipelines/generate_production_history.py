import pandas as pd
import numpy as np

def generate_prod_history():
    print("Generating production history (skagerak_production.csv)...")
    np.random.seed(42)
    
    # Read master file
    master = pd.read_csv('data/skagerak_master.csv', sep=';')
    
    records = []
    years = [2023, 2024, 2025]
    scenarios = ['Normal', 'Tørrår', 'Våtår']
    
    for idx, row in master.iterrows():
        plant_id = row['PlantId']
        base_gwh = float(row['Yearly_GWh'])
        
        for year in years:
            for scenario in scenarios:
                # Determine scenario scaling factor
                if scenario == 'Normal':
                    scale = 1.0 + np.random.normal(0, 0.04)
                elif scenario == 'Tørrår':
                    scale = 0.80 + np.random.normal(0, 0.03)
                elif scenario == 'Våtår':
                    scale = 1.22 + np.random.normal(0, 0.05)
                
                gwh_val = round(base_gwh * scale, 2)
                
                records.append({
                    'PlantId': plant_id,
                    'Year': year,
                    'Month': 12, # Stand-in month
                    'Scenario': scenario,
                    'GWh': gwh_val
                })
                
    df = pd.DataFrame(records)
    df.to_csv('data/skagerak_production.csv', sep=';', index=False)
    print("Generated data/skagerak_production.csv successfully.")

if __name__ == '__main__':
    generate_prod_history()
