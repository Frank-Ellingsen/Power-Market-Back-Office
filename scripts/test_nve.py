import requests
import json

url = "https://api.nve.no/web/Powerplant/GetHydroPowerPlantsInOperation"
try:
    r = requests.get(url, timeout=10)
    print("Status code:", r.status_code)
    data = r.json()
    print("Number of power plants:", len(data))
    if len(data) > 0:
        print("Keys of first plant:", data[0].keys())
        print("Sample data:", json.dumps(data[0], indent=2))
except Exception as e:
    print("Error:", e)
