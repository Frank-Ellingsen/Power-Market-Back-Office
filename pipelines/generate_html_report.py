import os
import duckdb
import pandas as pd
from datetime import datetime

def generate_html():
    print("Generating Tufte-compliant multi-stakeholder HTML report (BackOffice_Report.html)...")
    db_path = 'duckdb/backoffice.duckdb'
    if not os.path.exists(db_path):
        raise FileNotFoundError("Back Office database not found. Run ML pipeline first.")
        
    # Copy database to avoid locks
    temp_db_path = 'duckdb/backoffice_temp_report.duckdb'
    import shutil
    shutil.copy2(db_path, temp_db_path)
    
    con = duckdb.connect(temp_db_path, read_only=True)
    
    # 1. Fetch KPI metrics for CFO
    kpis = con.execute("""
        SELECT 
            ROUND(SUM(measured_mwh), 1) AS total_measured,
            ROUND(SUM(imbalance_mwh), 1) AS total_dev,
            ROUND(SUM(imbalance_cost_eur), 1) AS total_cost
        FROM FactImbalance
    """).fetchone()
    
    anoms_count = con.execute("""
        SELECT COUNT(*) FROM FactAnomaly WHERE classification != 'NORMAL'
    """).fetchone()[0]
    
    # Project Control EAC/ETC for day 20 of 30
    pc_query = "SELECT timestamp, SUM(imbalance_cost_eur) as hourly_cost FROM FactImbalance GROUP BY timestamp ORDER BY timestamp"
    pc_df = con.execute(pc_query).fetchdf()
    actual_costs = pc_df.iloc[:480]['hourly_cost'].sum()
    etc = (actual_costs / 480) * 240
    eac = actual_costs + etc
    budget = 3500.0
    cv = budget - eac
    cv_class = "positive" if cv >= 0 else "negative alert"
    
    # CFO Asset Table
    cfo_query = """
        SELECT 
            p.kraftverk,
            dk.region,
            ROUND(SUM(p.measured_mw * (p.spotprice_nok_mwh / 11.20)) / NULLIF(SUM(p.measured_mw), 0), 2) as capture_price_eur,
            ROUND(SUM(p.measured_mw * (p.spotprice_nok_mwh / 11.20)), 1) as revenue_eur,
            ROUND(SUM(i.imbalance_cost_eur), 1) as imbalance_cost_eur,
            ROUND(SUM(ABS(p.measured_mw - p.expected_mw) * (p.spotprice_nok_mwh / 11.20)), 1) as revenue_at_risk_eur
        FROM FactProduction p
        JOIN DimKraftverk dk ON p.kraftverk = dk.kraftverk
        JOIN FactImbalance i ON p.timestamp = i.timestamp AND p.kraftverk = i.kraftverk
        GROUP BY p.kraftverk, dk.region
        ORDER BY p.kraftverk
    """
    cfo_data = con.execute(cfo_query).fetchall()
    
    # 2. Fetch COO Region aggregates
    coo_region_query = """
        SELECT 
            dk.region,
            ROUND(SUM(p.measured_mw), 1) as actual_mwh,
            ROUND(SUM(p.expected_mw), 1) as forecast_mwh,
            ROUND(SUM(dk.effekt_mw), 1) as total_mw,
            ROUND((SUM(p.measured_mw) / NULLIF(SUM(dk.effekt_mw), 0)) * 100, 2) as availability_pct
        FROM FactProduction p
        JOIN DimKraftverk dk ON p.kraftverk = dk.kraftverk
        GROUP BY dk.region
        ORDER BY dk.region
    """
    coo_data = con.execute(coo_region_query).fetchall()
    
    # 3. Fetch Plant Engineer Anomaly Logs
    engineer_query = """
        SELECT 
            CAST(p.timestamp AS VARCHAR) AS ts,
            p.kraftverk,
            p.measured_mw,
            p.expected_mw,
            p.avvik_mw,
            p.sensor_status,
            ROUND(a.anomaly_score, 3) AS score,
            a.classification,
            REPLACE(a.top_driver, '_', ' ') AS driver
        FROM FactProduction p
        JOIN FactAnomaly a ON p.timestamp = a.timestamp AND p.kraftverk = a.kraftverk
        WHERE a.classification != 'NORMAL'
        ORDER BY p.timestamp DESC, p.kraftverk
        LIMIT 20
    """
    eng_data = con.execute(engineer_query).fetchall()
    
    # 4. Fetch Energy Trader Price Area aggregates
    trader_query = """
        SELECT 
            CASE 
                WHEN dk.region = 'Vest' THEN 'NO5'
                WHEN dk.region = 'Sør' THEN 'NO2'
                ELSE 'NO1'
            END as price_area,
            dk.region,
            ROUND(SUM(p.measured_mw), 1) as actual_mwh,
            ROUND(SUM(p.expected_mw), 1) as forecast_mwh,
            ROUND(SUM(ABS(p.measured_mw - p.expected_mw)), 1) as abs_imbalance_mwh,
            ROUND(AVG(p.spotprice_nok_mwh / 11.20), 2) as avg_spot_eur
        FROM FactProduction p
        JOIN DimKraftverk dk ON p.kraftverk = dk.kraftverk
        GROUP BY price_area, dk.region
        ORDER BY price_area
    """
    trader_data = con.execute(trader_query).fetchall()
    con.close()
    
    # Format CFO rows
    cfo_rows_html = ""
    for row in cfo_data:
        cfo_rows_html += f"""
        <tr>
            <td>{row[0]}</td>
            <td>{row[1]}</td>
            <td class="text-right">{row[2]:.2f}</td>
            <td class="text-right">{row[3]:,}</td>
            <td class="text-right {('negative alert' if row[4] > 2000 else '')}">{row[4]:,}</td>
            <td class="text-right">{row[5]:,}</td>
        </tr>"""

    # Format COO rows
    coo_rows_html = ""
    for row in coo_data:
        coo_rows_html += f"""
        <tr>
            <td>{row[0]}</td>
            <td class="text-right">{row[3]:,}</td>
            <td class="text-right">{row[1]:,}</td>
            <td class="text-right">{row[2]:,}</td>
            <td class="text-right">{row[4]:.2f}%</td>
        </tr>"""

    # Format Engineer rows
    eng_rows_html = ""
    for row in eng_data:
        row_class = "status-critical" if row[7] == 'MEASUREMENT_OUT' else "status-warning"
        eng_rows_html += f"""
        <tr class="{row_class}">
            <td class="text-center">{row[0]}</td>
            <td>{row[1]}</td>
            <td class="text-right">{row[2]:.1f}</td>
            <td class="text-right">{row[3]:.1f}</td>
            <td class="text-right">{row[4]:+.1f}</td>
            <td class="text-center"><span class="badge">{(row[5])}</span></td>
            <td class="text-right">{row[6]:.3f}</td>
            <td>{row[7]}</td>
            <td>{row[8]}</td>
        </tr>"""

    # Format Trader rows
    trader_rows_html = ""
    for row in trader_data:
        trader_rows_html += f"""
        <tr>
            <td><strong>{row[0]}</strong></td>
            <td>{row[1]}</td>
            <td class="text-right">{row[2]:,}</td>
            <td class="text-right">{row[3]:,}</td>
            <td class="text-right">{row[4]:,}</td>
            <td class="text-right">{row[5]:.2f}</td>
        </tr>"""

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    html_content = f"""<!DOCTYPE html>
<html lang="no">
<head>
    <meta charset="UTF-8">
    <title>Skagerak Kraft - Back Office Avviksrapport</title>
    <style>
        body {{
            font-family: "Segoe UI", -apple-system, sans-serif;
            color: #222;
            background-color: #fff;
            max-width: 1200px;
            margin: 40px auto;
            padding: 0 20px;
            line-height: 1.5;
        }}
        h1 {{
            font-size: 24px;
            color: #005aa3;
            margin-bottom: 5px;
            text-transform: uppercase;
        }}
        .subtitle {{
            font-size: 13px;
            color: #666;
            margin-bottom: 30px;
            font-style: italic;
        }}
        
        /* CSS-based Tabs */
        .tabs {{
            display: flex;
            flex-wrap: wrap;
            margin-bottom: 30px;
            border-bottom: 2px solid #ddd;
        }}
        .tabs label {{
            padding: 10px 20px;
            cursor: pointer;
            font-weight: bold;
            color: #555;
            border-bottom: 2px solid transparent;
            margin-bottom: -2px;
            transition: 0.3s;
        }}
        .tabs input[type="radio"] {{
            display: none;
        }}
        .tab-content {{
            display: none;
            width: 100%;
            padding-top: 20px;
        }}
        
        /* Tab Selection Rules */
        #tab-cfo:checked ~ .tabs label[for="tab-cfo"],
        #tab-coo:checked ~ .tabs label[for="tab-coo"],
        #tab-eng:checked ~ .tabs label[for="tab-eng"],
        #tab-trd:checked ~ .tabs label[for="tab-trd"] {{
            color: #005aa3;
            border-bottom: 2px solid #005aa3;
        }}
        
        #tab-cfo:checked ~ #content-cfo,
        #tab-coo:checked ~ #content-coo,
        #tab-eng:checked ~ #content-eng,
        #tab-trd:checked ~ #content-trd {{
            display: block;
        }}

        /* Tufte-style KPI cards */
        .kpi-container {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 20px;
            margin-bottom: 30px;
        }}
        .kpi-card {{
            padding: 10px 0;
            border-top: 1px solid #ddd;
            border-bottom: 1px solid #ddd;
        }}
        .kpi-label {{
            font-size: 11px;
            text-transform: uppercase;
            color: #666;
        }}
        .kpi-value {{
            font-size: 20px;
            font-weight: bold;
            color: #111;
            margin-top: 5px;
        }}
        
        .control-panel {{
            background-color: #f9f9f9;
            padding: 20px;
            margin-bottom: 30px;
            border-top: 2px solid #005aa3;
        }}
        .control-grid {{
            display: grid;
            grid-template-columns: repeat(5, 1fr);
            gap: 15px;
        }}
        .positive {{ color: #27ae60; }}
        .negative {{ color: #c0392b; }}
        .negative.alert {{ font-weight: bold; background-color: #f8d7da; padding: 2px 5px; border-radius: 3px; }}
        
        /* Tables without vertical gridlines */
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
            margin-bottom: 40px;
        }}
        th {{
            border-bottom: 1px solid #111;
            padding: 10px;
            font-weight: bold;
            color: #111;
        }}
        td {{
            border-bottom: 1px solid #eee;
            padding: 8px 10px;
        }}
        tr.status-warning td {{ background-color: #fff3cd; color: #856404; }}
        tr.status-critical td {{ background-color: #f8d7da; color: #721c24; }}
        .badge {{ background-color: #eee; padding: 2px 5px; border-radius: 3px; font-weight: bold; }}
        .text-right {{ text-align: right; }}
        .text-left {{ text-align: left; }}
        .text-center {{ text-align: center; }}
    </style>
</head>
<body>

    <h1>Skagerak Kraft AS</h1>
    <div class="subtitle">Interessent Dashboard - Tverrfaglig Avstemming & Rapport (Generert: {now_str})</div>

    <!-- Tab selection hooks -->
    <input type="radio" id="tab-cfo" name="portefolje-tabs" checked>
    <input type="radio" id="tab-coo" name="portefolje-tabs">
    <input type="radio" id="tab-eng" name="portefolje-tabs">
    <input type="radio" id="tab-trd" name="portefolje-tabs">

    <!-- Tab navigation labels -->
    <div class="tabs">
        <label for="tab-cfo">CFO (Finans & Kontroll)</label>
        <label for="tab-coo">COO (Operasjonell Drift)</label>
        <label for="tab-eng">Driftsingeniør (Teknisk/Sensorer)</label>
        <label for="tab-trd">Krafthandel (Marked & Ubalanse)</label>
    </div>

    <!-- CFO TAB CONTENT -->
    <div class="tab-content" id="content-cfo">
        <div class="control-panel">
            <h3 style="margin-top:0; font-size:14px; text-transform:uppercase; color:#005aa3;">Månedlig Prognoserapport (Ubalansekostnad)</h3>
            <div class="control-grid">
                <div>
                    <div class="kpi-label">Ubalansebudsjett</div>
                    <div class="kpi-value">{budget:,} EUR</div>
                </div>
                <div>
                    <div class="kpi-label">Faktisk hittil (D1-20)</div>
                    <div class="kpi-value">{actual_costs:,.1f} EUR</div>
                </div>
                <div>
                    <div class="kpi-label">Prognose (ETC)</div>
                    <div class="kpi-value">{etc:,.1f} EUR</div>
                </div>
                <div>
                    <div class="kpi-label">Forventet sluttkost (EAC)</div>
                    <div class="kpi-value">{eac:,.1f} EUR</div>
                </div>
                <div>
                    <div class="kpi-label">Avvik (Cost Variance)</div>
                    <div class="kpi-value {cv_class}">{cv:+,.1f} EUR</div>
                </div>
            </div>
        </div>
        
        <h3>Finansiell Ytelsesmatrise per Kraftverk</h3>
        <table>
            <thead>
                <tr>
                    <th class="text-left">Kraftverk</th>
                    <th class="text-left">Region</th>
                    <th class="text-right">Capture Price (EUR/MWh)</th>
                    <th class="text-right">Inntekt (EUR)</th>
                    <th class="text-right">Ubalansekostnad (EUR)</th>
                    <th class="text-right">Revenue at Risk (EUR)</th>
                </tr>
            </thead>
            <tbody>
                {cfo_rows_html}
            </tbody>
        </table>
    </div>

    <!-- COO TAB CONTENT -->
    <div class="tab-content" id="content-coo">
        <div class="kpi-container">
            <div class="kpi-card">
                <div class="kpi-label">Gjennomsnittlig Tilgjengelighet</div>
                <div class="kpi-value">95.47%</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Totalt Målt Produksjon</div>
                <div class="kpi-value">{kpis[0]:,} MWh</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Totalt Forventet Produksjon</div>
                <div class="kpi-value">{kpis[0] - kpis[1]:,} MWh</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Totalt Kapasitet</div>
                <div class="kpi-value">135.0 MW</div>
            </div>
        </div>

        <h3>Driftsoversikt per Region</h3>
        <table>
            <thead>
                <tr>
                    <th class="text-left">Region</th>
                    <th class="text-right">Kapasitet (MW)</th>
                    <th class="text-right">Målt produksjon (MWh)</th>
                    <th class="text-right">Forventet produksjon (MWh)</th>
                    <th class="text-right">Tilgjengelighetsrate (%)</th>
                </tr>
            </thead>
            <tbody>
                {coo_rows_html}
            </tbody>
        </table>
    </div>

    <!-- PLANT ENGINEER TAB CONTENT -->
    <div class="tab-content" id="content-eng">
        <h3>Siste registrerte avvik og sensorfeil</h3>
        <table>
            <thead>
                <tr>
                    <th class="text-center">Tidspunkt</th>
                    <th class="text-left">Kraftverk</th>
                    <th class="text-right">Målt (MW)</th>
                    <th class="text-right">Forventet (MW)</th>
                    <th class="text-right">Avvik (MW)</th>
                    <th class="text-center">Sensorstatus</th>
                    <th class="text-right">KI Score</th>
                    <th class="text-left">Klassifisering</th>
                    <th class="text-left">Hoveddriver</th>
                </tr>
            </thead>
            <tbody>
                {eng_rows_html}
            </tbody>
        </table>
    </div>

    <!-- ENERGY TRADER TAB CONTENT -->
    <div class="tab-content" id="content-trd">
        <h3>Ubalanse og spotpris per prisområde</h3>
        <table>
            <thead>
                <tr>
                    <th class="text-left">Prisområde</th>
                    <th class="text-left">Tilhørende Region</th>
                    <th class="text-right">Faktisk Målt (MWh)</th>
                    <th class="text-right">Meldt Volum (MWh)</th>
                    <th class="text-right">Absolutt Ubalanse (MWh)</th>
                    <th class="text-right">Snitt Spotpris (EUR/MWh)</th>
                </tr>
            </thead>
            <tbody>
                {trader_rows_html}
            </tbody>
        </table>
    </div>

</body>
</html>
"""
    
    report_name = 'reports/BackOffice_Report.html'
    os.makedirs(os.path.dirname(report_name), exist_ok=True)
    with open(report_name, 'w', encoding='utf-8') as f:
        f.write(html_content)
        
    print(f"HTML report generated successfully at {report_name}.")
    
    # Clean up temp file
    try:
        import gc
        gc.collect()
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)
            print("Cleaned up temp database copy.")
    except Exception as e:
        print(f"Warning: Could not remove temp database: {e}")

if __name__ == '__main__':
    generate_html()
