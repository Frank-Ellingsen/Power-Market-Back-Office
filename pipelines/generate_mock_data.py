import os
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

def generate_data():
    np.random.seed(42)
    start_date = datetime(2026, 8, 1)
    days = 30
    hours = days * 24
    
    # 1. Create Directories
    os.makedirs('data', exist_ok=True)
    
    # 2. DimKraftverk
    dim_kraftverk = pd.DataFrame({
        'kraftverk': ['Fossåna', 'Hjartdøla', 'Løkjelsvatn'],
        'region': ['Telemark', 'Telemark', 'Vestland'],
        'effekt_mw': [45.0, 65.0, 30.0],
        'magasin_volum': [120.0, 180.0, 90.0],
        'kraftverkstype': ['magasin', 'magasin', 'elvekraft']
    })
    dim_kraftverk.to_csv('data/dim_kraftverk.csv', index=False)
    
    # 3. DimFeiltype
    dim_feiltype = pd.DataFrame({
        'feiltype': ['OK', 'COMM_DROP', 'SENSOR_DRIFT', 'MEASUREMENT_OUT'],
        'kategori': ['Normal', 'Kommunikasjon', 'Sensor', 'Målepunkt ute'],
        'kritikalitet': [1, 2, 2, 3]
    })
    dim_feiltype.to_csv('data/feiltype.csv', index=False)
    
    # 4. Generate Production Data Day by Day
    records = []
    
    # Base profiles for the 3 power plants
    base_prod = {'Fossåna': 42.0, 'Hjartdøla': 63.0, 'Løkjelsvatn': 28.0}
    inflow_base = {'Fossåna': 50.0, 'Hjartdøla': 70.0, 'Løkjelsvatn': 32.0}
    magasin_base = {'Fossåna': 78.0, 'Hjartdøla': 82.0, 'Løkjelsvatn': 74.0}
    
    timestamps = [start_date + timedelta(hours=i) for i in range(hours)]
    
    # Spot price profile NO2 (hourly variation)
    base_prices = [
        400, 380, 370, 390, 420, 480, 550, 600, 620, 610, 590, 580,
        570, 580, 590, 600, 610, 630, 650, 640, 580, 520, 460, 420
    ]
    
    for ts in timestamps:
        hour = ts.hour
        # Base price for the hour + daily trend + random walk
        day_idx = (ts - start_date).days
        price_trend = 10.0 * np.sin(day_idx / 5.0)
        spot_price = base_prices[hour] + price_trend + np.random.normal(0, 15)
        spot_price = round(max(50.0, spot_price), 2)
        
        for kv in ['Fossåna', 'Hjartdøla', 'Løkjelsvatn']:
            expected = base_prod[kv] + np.random.normal(0, 0.5)
            # Differentiate expected based on hour (higher expected during peak price hours)
            if hour in [7, 8, 9, 10, 16, 17, 18, 19]:
                expected += 2.0
            expected = round(expected, 2)
            
            measured = expected + np.random.normal(0, 0.2)
            status = 'OK'
            
            # Inject Specific Anomalies on Day 5 and Day 15
            # Fossåna: COMM_DROP on Day 5 from 10:00 to 12:00
            if kv == 'Fossåna' and day_idx == 4 and hour in [10, 11]:
                measured = expected - 2.5 + np.random.normal(0, 0.1)
                status = 'COMM_DROP'
            
            # Hjartdøla: SENSOR_DRIFT on Day 15 from 08:00 to 14:00 (gradual drift downwards)
            elif kv == 'Hjartdøla' and day_idx == 14 and 8 <= hour <= 13:
                drift_amount = (hour - 7) * 0.4
                measured = expected - drift_amount
                status = 'SENSOR_DRIFT'
                
            # Løkjelsvatn: MEASUREMENT_OUT on Day 25 from 06:00 to 18:00 (measured is 0)
            elif kv == 'Løkjelsvatn' and day_idx == 24 and 6 <= hour <= 17:
                measured = 0.0
                status = 'MEASUREMENT_OUT'
                
            # Generic small random faults (1% probability)
            elif np.random.random() < 0.005 and day_idx not in [4, 14, 24]:
                fault_type = np.random.choice(['COMM_DROP', 'SENSOR_DRIFT', 'MEASUREMENT_OUT'])
                if fault_type == 'COMM_DROP':
                    measured = expected - 1.5
                    status = 'COMM_DROP'
                elif fault_type == 'SENSOR_DRIFT':
                    measured = expected - 2.0
                    status = 'SENSOR_DRIFT'
                elif fault_type == 'MEASUREMENT_OUT':
                    measured = 0.0
                    status = 'MEASUREMENT_OUT'
            
            measured = round(max(0.0, measured), 2)
            deviation = round(measured - expected, 2)
            
            inflow = inflow_base[kv] + np.random.normal(0, 2)
            # Inflow reacts to rain/trends
            inflow += 10.0 * np.sin(day_idx / 3.0)
            inflow = round(max(5.0, inflow), 2)
            
            magasin = magasin_base[kv] - (measured * 0.01) + (inflow * 0.005)
            magasin = round(min(100.0, max(10.0, magasin)), 2)
            
            records.append({
                'timestamp': ts.strftime('%Y-%m-%d %H:%M:%S'),
                'kraftverk': kv,
                'measured_mw': measured,
                'expected_mw': expected,
                'avvik_mw': deviation,
                'spotprice_nok_mwh': spot_price,
                'tilrenning_m3s': inflow,
                'magasin_pct': magasin,
                'sensor_status': status
            })

    df_all = pd.DataFrame(records)
    
    # Save into day-by-day files
    for day in range(1, days + 1):
        day_str_start = (start_date + timedelta(days=day-1)).strftime('%Y-%m-%d 00:00:00')
        day_str_end = (start_date + timedelta(days=day-1)).strftime('%Y-%m-%d 23:59:59')
        df_day = df_all[(df_all['timestamp'] >= day_str_start) & (df_all['timestamp'] <= day_str_end)]
        df_day.to_csv(f'data/production_day{day}.csv', index=False)
        
    print(f"Generated {days} production files in data/ directory.")
    
    # 5. Generate Imbalance Data
    imbalance_records = []
    eur_nok_rate = 11.20
    
    for idx, row in df_all.iterrows():
        measured_mwh = row['measured_mw']
        reported_mwh = row['expected_mw']
        allocated_mwh = reported_mwh
        imbalance_mwh = round(measured_mwh - allocated_mwh, 2)
        
        spot_eur = round(row['spotprice_nok_mwh'] / eur_nok_rate, 2)
        
        if imbalance_mwh < 0:
            imbalance_cost = -imbalance_mwh * spot_eur * 1.10
        else:
            imbalance_cost = -imbalance_mwh * spot_eur * 0.90
            
        imbalance_cost = round(imbalance_cost, 2)
        
        imbalance_records.append({
            'timestamp': row['timestamp'],
            'kraftverk': row['kraftverk'],
            'measured_mwh': measured_mwh,
            'reported_mwh': reported_mwh,
            'allocated_mwh': allocated_mwh,
            'imbalance_mwh': imbalance_mwh,
            'spotprice_eur': spot_eur,
            'imbalance_cost_eur': imbalance_cost
        })
        
    df_imbalance = pd.DataFrame(imbalance_records)
    df_imbalance.to_csv('data/imbalance.csv', index=False)
    print("Generated imbalance.csv in data/ directory.")

if __name__ == '__main__':
    generate_data()
