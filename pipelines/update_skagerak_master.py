import os
import re
import csv
import requests
import pandas as pd
from datetime import date

# Hardcoded fallback MW capacities in case NVE API is unreachable
FALLBACK_MW = {
    'Bagn': 74.0, 'Bjordalen': 3.1, 'Breive Pumping Station': 10.0, 'Brokke': 330.0, 
    'Dalsfos': 6.4, 'Duge pumped storage power plant': 200.0, 'Eidet': 10.0, 'Finndøla': 100.0, 
    'Fjone': 50.0, 'Grunnåi': 25.0, 'Grytåi': 1.2, 'Grønnvollfoss': 32.0, 
    'Haukrei': 16.0, 'Hekni': 55.0, 'Hjartdøla': 120.0, 'Hjorteland Pumping Station': 5.0, 
    'Hogstad': 16.0, 'Holen': 270.0, 'Hylen': 160.0, 'Hølseter': 3.2, 
    'Jukla': 40.0, 'Kammerfoss': 2.1, 'Kiste': 6.0, 'Kvilldal': 1240.0, 
    'Kvinen': 80.0, 'Langfos': 2.8, 'Mauranger': 250.0, 'Mydalen': 9.2, 
    'Nape': 3.0, 'Rolleivstad Pumping Station': 4.0, 'Roskrepp': 50.0, 'Sagfossen': 1.5, 
    'Saurdal pumped storage power plant': 640.0, 'Skarg': 24.0, 'Skarje Pumping Station': 3.0, 
    'Skollenborg': 96.0, 'Solhom': 120.0, 'Stølsdal pumped storage power plant': 17.0, 
    'Sundsbarm': 103.0, 'Svelgfoss': 92.0, 'Tisleifjord': 3.0, 'Tjørhom': 120.0, 
    'Toklev': 6.0, 'Tonstad': 960.0, 'Tveitereidfos': 3.2, 'Uvdal 1': 100.0, 
    'Uvdal 2': 44.0, 'Vafos': 4.0, 'Vrenga': 25.0, 'Åbjøra': 90.0, 
    'Åna-Sira': 150.0, 'Årlifoss': 22.0
}

# String cleaning helper for name matching
def clean_string(s):
    s = s.lower().strip()
    s = re.sub(r' pumped storage power plant', '', s)
    s = re.sub(r' pumping station', '', s)
    s = re.sub(r' power plant', '', s)
    s = re.sub(r' kraftverk', '', s)
    s = re.sub(r' pumpekraftverk', '', s)
    s = re.sub(r' pumpestasjon', '', s)
    s = re.sub(r' stasjon', '', s)
    s = s.replace('æ', 'ae').replace('ø', 'o').replace('å', 'aa')
    s = s.replace('-', ' ').replace('_', ' ')
    s = re.sub(r'\s+', ' ', s)
    # Roman numeral / number mapping
    if s == 'uvdal 1': s = 'uvdal i'
    elif s == 'uvdal 2': s = 'uvdal ii'
    return s.strip()

def fetch_nve_data():
    url = "https://api.nve.no/web/Powerplant/GetHydroPowerPlantsInOperation"
    print(f"Requesting NVE Powerplant API from {url}...")
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"NVE API call failed or timed out: {e}")
        return None

def main():
    os.makedirs('data', exist_ok=True)
    master_path = 'data/skagerak_master.csv'
    out_path = 'data/skagerak_master_updated.csv'
    
    if not os.path.exists(master_path):
        raise FileNotFoundError(f"Master file not found at {master_path}")
        
    skagerak = pd.read_csv(master_path, sep=';')
    nve_plants = fetch_nve_data()
    
    # Pre-process NVE plants into a dictionary for fast lookup
    nve_lookup = {}
    if nve_plants:
        print("Parsing NVE dataset...")
        for plant in nve_plants:
            nve_name = plant.get('Navn')
            capacity = plant.get('MaksYtelse')
            if nve_name and capacity is not None:
                cleaned = clean_string(nve_name)
                nve_lookup[cleaned] = float(capacity)
                
    # Update MW column in master
    print("Matching master list with NVE capacities...")
    updated_mws = []
    matched_count = 0
    
    for idx, row in skagerak.iterrows():
        name = row['Name']
        cleaned_name = clean_string(name)
        
        # Try to find a match in NVE data
        mw_val = None
        if cleaned_name in nve_lookup:
            mw_val = nve_lookup[cleaned_name]
        else:
            # Try partial string match
            for nve_clean, cap in nve_lookup.items():
                if cleaned_name in nve_clean or nve_clean in cleaned_name:
                    mw_val = cap
                    break
                    
        # Apply override exceptions
        if name == 'Langfos' and 'langfoss' in nve_lookup:
            mw_val = nve_lookup['langfoss']
            
        if mw_val is not None:
            updated_mws.append(mw_val)
            matched_count += 1
        else:
            # Fall back to hardcoded dictionary
            fallback_val = FALLBACK_MW.get(name, 0.0)
            updated_mws.append(fallback_val)
            print(f"  - No NVE API match for '{name}', using fallback: {fallback_val} MW")
            
    skagerak['MW'] = updated_mws
    print(f"Matched {matched_count} out of {len(skagerak)} plants from NVE API.")
    
    # Save the updated master files
    skagerak.to_csv(out_path, sep=';', index=False)
    
    # Create dated backup snapshot
    dated_filename = f"data/skagerak_master_{date.today().isoformat()}.csv"
    skagerak.to_csv(dated_filename, sep=';', index=False)
    
    print(f"Master file successfully updated and saved to {out_path}.")

if __name__ == '__main__':
    main()
