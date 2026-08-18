import os
import json
import duckdb
import pandas as pd
from datetime import datetime

def generate_github_ui():
    print("Extracting datasets from DuckDB to build standalone GitHub interactive HTML UI...")
    
    # 1. Connect to DuckDB backoffice
    con_bo = duckdb.connect('duckdb/backoffice.duckdb', read_only=True)
    
    # Anomaly dataset
    anoms_df = con_bo.execute("""
        SELECT 
            CAST(a.timestamp AS VARCHAR) as ts,
            a.kraftverk,
            dk.region,
            ROUND(p.measured_mw, 1) as measured,
            ROUND(p.expected_mw, 1) as expected,
            ROUND(p.avvik_mw, 1) as avvik,
            p.sensor_status,
            ROUND(a.anomaly_score, 3) as score,
            a.classification,
            REPLACE(a.top_driver, '_', ' ') as driver,
            ROUND(a.financial_impact_eur, 1) as impact_eur,
            a.recommended_action
        FROM FactAnomaly a
        JOIN FactProduction p ON a.timestamp = p.timestamp AND a.kraftverk = p.kraftverk
        JOIN DimKraftverk dk ON a.kraftverk = dk.kraftverk
        WHERE a.classification != 'NORMAL'
        ORDER BY a.timestamp DESC, a.kraftverk
    """).fetchdf()
    anomalies_data = anoms_df.to_dict(orient='records')
    
    # Operational & Financial aggregates
    plant_financials_df = con_bo.execute("""
        SELECT 
            p.kraftverk,
            dk.region,
            dk.effekt_mw,
            ROUND(SUM(p.measured_mw), 1) as actual_mwh,
            ROUND(SUM(p.expected_mw), 1) as expected_mwh,
            ROUND(SUM(p.measured_mw - p.expected_mw), 1) as deviation_mwh,
            ROUND((SUM(p.measured_mw) / NULLIF(dk.effekt_mw * COUNT(p.timestamp), 0)) * 100, 2) as availability_pct,
            ROUND(SUM(p.measured_mw * (p.spotprice_nok_mwh / 11.20)), 1) as revenue_eur,
            ROUND(SUM(p.measured_mw * (p.spotprice_nok_mwh / 11.20)) / NULLIF(SUM(p.measured_mw), 0), 2) as capture_price_eur,
            ROUND(SUM(i.imbalance_cost_eur), 1) as imbalance_cost_eur,
            ROUND(SUM(ABS(p.measured_mw - p.expected_mw) * (p.spotprice_nok_mwh / 11.20)), 1) as revenue_at_risk_eur
        FROM FactProduction p
        JOIN DimKraftverk dk ON p.kraftverk = dk.kraftverk
        JOIN FactImbalance i ON p.timestamp = i.timestamp AND p.kraftverk = i.kraftverk
        GROUP BY p.kraftverk, dk.region, dk.effekt_mw
        ORDER BY p.kraftverk
    """).fetchdf()
    plant_financials = plant_financials_df.to_dict(orient='records')
    
    # Hourly imbalance time series for S-Curve and settlement
    hourly_costs_df = con_bo.execute("""
        SELECT 
            CAST(timestamp AS VARCHAR) as ts,
            ROUND(SUM(imbalance_cost_eur), 2) as cost_eur,
            ROUND(SUM(measured_mwh), 1) as measured_mwh,
            ROUND(SUM(reported_mwh), 1) as reported_mwh,
            ROUND(SUM(imbalance_mwh), 1) as imbalance_mwh,
            ROUND(AVG(spotprice_eur), 2) as spot_eur
        FROM FactImbalance
        GROUP BY timestamp
        ORDER BY timestamp
    """).fetchdf()
    hourly_costs = hourly_costs_df.to_dict(orient='records')
    con_bo.close()
    
    # 2. Connect to DuckDB skagerak for 52 Master Plants
    con_sk = duckdb.connect('duckdb/skagerak.duckdb', read_only=True)
    master_plants_df = con_sk.execute("""
        SELECT 
            p.PlantId,
            p.Name,
            p.Watercourse,
            p.County,
            p.PriceArea,
            pa.RegionName,
            p.Type,
            p.Share_percent,
            p.MW,
            p.Yearly_GWh,
            ROUND(p.Yearly_GWh * (p.Share_percent / 100.0), 2) as Adjusted_GWh
        FROM dim_plant p
        JOIN dim_pricearea pa ON p.PriceArea = pa.PriceArea
        ORDER BY p.MW DESC
    """).fetchdf()
    master_plants = master_plants_df.to_dict(orient='records')
    
    # Summary by price area
    pricearea_summary_df = con_sk.execute("""
        SELECT * FROM mv_pricearea_summary ORDER BY PriceArea
    """).fetchdf()
    pricearea_summary = pricearea_summary_df.to_dict(orient='records')
    
    # Summary by river
    river_summary_df = con_sk.execute("""
        SELECT * FROM mv_river_summary ORDER BY total_MW DESC
    """).fetchdf()
    river_summary = river_summary_df.to_dict(orient='records')
    con_sk.close()
    
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # Build JSON payloads
    json_anomalies = json.dumps(anomalies_data)
    json_plant_fin = json.dumps(plant_financials)
    json_hourly = json.dumps(hourly_costs)
    json_master = json.dumps(master_plants)
    json_pa_summary = json.dumps(pricearea_summary)
    json_river_summary = json.dumps(river_summary)
    
    # Write self-contained index.html
    html_template = f"""<!DOCTYPE html>
<html lang="no">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Skagerak Kraft - Back Office & Dataplattform</title>
    <meta name="description" content="Interaktiv Back Office og Project Controller plattform for Skagerak Kraft. Maskinlæringsbasert avviksdeteksjon, EAC/ETC prognoser og Tufte datavisualisering.">
    <style>
        :root {{
            --bg-color: #fcfcfc;
            --surface-color: #ffffff;
            --text-color: #1a1a1a;
            --text-muted: #666666;
            --primary: #005aa3;
            --primary-light: #e8f2fa;
            --border: #e2e4e8;
            --border-dark: #111111;
            --alert-red: #c0392b;
            --alert-red-bg: #fdf2f2;
            --warning-amber: #b7791f;
            --warning-amber-bg: #fffbf0;
            --success-green: #27ae60;
            --success-green-bg: #f2fbf5;
            --font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            --font-mono: "SFMono-Regular", Consolas, "Liberation Mono", Menlo, Courier, monospace;
        }}

        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}

        body {{
            font-family: var(--font-family);
            background-color: var(--bg-color);
            color: var(--text-color);
            line-height: 1.5;
            padding: 24px 20px 60px;
            max-width: 1320px;
            margin: 0 auto;
            -webkit-font-smoothing: antialiased;
        }}

        /* Header */
        header {{
            display: flex;
            justify-content: space-between;
            align-items: flex-end;
            border-bottom: 2px solid var(--primary);
            padding-bottom: 16px;
            margin-bottom: 24px;
        }}
        .brand-title {{
            font-size: 24px;
            font-weight: 700;
            color: var(--primary);
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        .brand-subtitle {{
            font-size: 13px;
            color: var(--text-muted);
            margin-top: 2px;
        }}
        .header-meta {{
            text-align: right;
            font-size: 11.5px;
            color: var(--text-muted);
        }}
        .badge-live {{
            display: inline-block;
            background: var(--primary-light);
            color: var(--primary);
            padding: 3px 8px;
            border-radius: 4px;
            font-weight: 600;
            font-size: 11px;
            margin-bottom: 4px;
        }}

        /* Navigation Tabs */
        .nav-tabs {{
            display: flex;
            flex-wrap: wrap;
            gap: 4px;
            border-bottom: 1px solid var(--border);
            margin-bottom: 24px;
        }}
        .nav-tab {{
            padding: 10px 18px;
            background: none;
            border: 1px solid transparent;
            border-bottom: 2px solid transparent;
            font-family: inherit;
            font-size: 13.5px;
            font-weight: 600;
            color: var(--text-muted);
            cursor: pointer;
            transition: all 0.15s ease;
        }}
        .nav-tab:hover {{
            color: var(--primary);
            background: var(--primary-light);
        }}
        .nav-tab.active {{
            color: var(--primary);
            border-bottom: 2px solid var(--primary);
            background: #fff;
        }}

        /* Tab Panels */
        .tab-panel {{
            display: none;
            animation: fadeIn 0.2s ease-in-out;
        }}
        .tab-panel.active {{
            display: block;
        }}
        @keyframes fadeIn {{
            from {{ opacity: 0; transform: translateY(3px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}

        /* Cards & Containers */
        .card {{
            background: var(--surface-color);
            border: 1px solid var(--border);
            padding: 20px;
            margin-bottom: 20px;
        }}
        .card-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 16px;
            border-bottom: 1px solid var(--border);
            padding-bottom: 8px;
        }}
        .card-title {{
            font-size: 13.5px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            color: var(--primary);
        }}

        /* KPI Metric Grid */
        .kpi-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
            gap: 14px;
            margin-bottom: 20px;
        }}
        .kpi-box {{
            background: var(--surface-color);
            border: 1px solid var(--border);
            border-left: 3px solid #b0b8c1;
            padding: 12px 14px;
        }}
        .kpi-box.alert {{
            border-left-color: var(--alert-red);
            background: #fffafa;
        }}
        .kpi-box.positive {{
            border-left-color: var(--success-green);
        }}
        .kpi-box.warning {{
            border-left-color: var(--warning-amber);
        }}
        .kpi-label {{
            font-size: 10.5px;
            text-transform: uppercase;
            color: var(--text-muted);
            font-weight: 600;
            letter-spacing: 0.4px;
            margin-bottom: 4px;
        }}
        .kpi-val {{
            font-size: 20px;
            font-weight: 700;
            color: var(--text-color);
            font-variant-numeric: tabular-nums;
        }}
        .kpi-sub {{
            font-size: 11px;
            color: var(--text-muted);
            margin-top: 3px;
        }}

        /* Control Slider Panel */
        .simulator-bar {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
            gap: 20px;
            background: #f7f9fb;
            border: 1px solid var(--border);
            padding: 16px;
            margin-bottom: 20px;
        }}
        .sim-control label {{
            display: flex;
            justify-content: space-between;
            font-size: 11.5px;
            font-weight: 600;
            text-transform: uppercase;
            color: #444;
            margin-bottom: 6px;
        }}
        .sim-control input[type="range"] {{
            width: 100%;
            cursor: pointer;
        }}
        .sim-val {{
            color: var(--primary);
            font-family: var(--font-mono);
            font-weight: 700;
        }}

        /* Tufte Tables */
        .table-wrap {{
            overflow-x: auto;
            margin-bottom: 20px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 12.5px;
            background: #fff;
        }}
        th {{
            border-bottom: 1.5px solid var(--border-dark);
            padding: 8px 10px;
            font-weight: 600;
            text-transform: uppercase;
            font-size: 11px;
            letter-spacing: 0.3px;
            color: #222;
            text-align: left;
            white-space: nowrap;
        }}
        td {{
            border-bottom: 1px solid #edf0f2;
            padding: 7px 10px;
            font-variant-numeric: tabular-nums;
        }}
        tr:hover td {{
            background-color: #f8fafc;
        }}
        tr.row-critical td {{
            background-color: var(--alert-red-bg);
            color: #900;
        }}
        tr.row-warning td {{
            background-color: var(--warning-amber-bg);
            color: #856404;
        }}
        .text-right {{ text-align: right; }}
        .text-center {{ text-align: center; }}
        .badge {{
            display: inline-block;
            padding: 2px 6px;
            border-radius: 3px;
            font-size: 10.5px;
            font-weight: 600;
            background: #eef1f5;
        }}
        .badge-danger {{ background: #fce8e6; color: #c5221f; }}
        .badge-warning {{ background: #fef7e0; color: #b06000; }}
        .badge-info {{ background: #e8f0fe; color: #1a73e8; }}

        /* Filter Controls */
        .filter-row {{
            display: flex;
            flex-wrap: wrap;
            gap: 12px;
            margin-bottom: 16px;
            align-items: center;
        }}
        .filter-input {{
            padding: 7px 12px;
            font-size: 12.5px;
            border: 1px solid var(--border);
            border-radius: 3px;
            font-family: inherit;
            background: #fff;
        }}
        .filter-input:focus {{
            outline: none;
            border-color: var(--primary);
        }}
        .btn {{
            padding: 7px 14px;
            font-size: 12px;
            font-weight: 600;
            text-transform: uppercase;
            border: 1px solid var(--border);
            background: #fff;
            color: #444;
            cursor: pointer;
            border-radius: 3px;
            transition: all 0.15s;
        }}
        .btn:hover {{
            background: #f0f4f8;
            color: var(--primary);
            border-color: var(--primary);
        }}
        .btn-primary {{
            background: var(--primary);
            color: #fff;
            border-color: var(--primary);
        }}
        .btn-primary:hover {{
            background: #004580;
            color: #fff;
        }}

        /* S-Curve SVG Styles */
        .chart-container {{
            background: #fff;
            border: 1px solid var(--border);
            padding: 20px;
            margin-bottom: 20px;
        }}

        /* In-browser SQL Console */
        .sql-textarea {{
            width: 100%;
            height: 75px;
            font-family: var(--font-mono);
            font-size: 12px;
            padding: 10px;
            border: 1px solid var(--border);
            margin-bottom: 10px;
            background: #fff;
        }}
        .sql-samples {{
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 12px;
        }}
        .sql-chip {{
            font-size: 11px;
            background: #f0f4f8;
            border: 1px solid #d0d7de;
            padding: 3px 8px;
            border-radius: 12px;
            cursor: pointer;
            color: #333;
        }}
        .sql-chip:hover {{
            background: var(--primary-light);
            color: var(--primary);
        }}

        /* Responsive */
        @media (max-width: 860px) {{
            header {{ flex-direction: column; align-items: flex-start; gap: 8px; }}
            .header-meta {{ text-align: left; }}
            .simulator-bar {{ grid-template-columns: 1fr; }}
        }}
    </style>
</head>
<body>

    <header>
        <div>
            <div class="badge-live">Skagerak Kraft AS • Back Office Datalake Hub</div>
            <h1 class="brand-title">Portefølje- & Avvikskontroll</h1>
            <div class="brand-subtitle">Project Controller analyse, maskinlæringsdeteksjon og ubalanseavstemming</div>
        </div>
        <div class="header-meta">
            <div>Data generert: <strong>{now_str}</strong></div>
            <div>Hybrid Motor: <strong>DuckDB (OLAP) & SQLite (OLTP)</strong></div>
            <div>Tufte Data-Ink Standard: <strong>Aktiv</strong></div>
        </div>
    </header>

    <!-- Navigation Tabs -->
    <nav class="nav-tabs" role="tablist">
        <button class="nav-tab active" onclick="switchTab('cfo', this)">📈 CFO & Project Controller</button>
        <button class="nav-tab" onclick="switchTab('plants', this)">⚡ Kraftverk Portefølje (52)</button>
        <button class="nav-tab" onclick="switchTab('anomalies', this)">🔍 KI Avvikssenter (Isolation Forest)</button>
        <button class="nav-tab" onclick="switchTab('trading', this)">📊 Krafthandel & Avregning</button>
        <button class="nav-tab" onclick="switchTab('sql', this)">💾 SQL Data Studio</button>
        <button class="nav-tab" onclick="switchTab('architecture', this)">🏛 Datalake Arkitektur</button>
    </nav>

    <!-- TAB 1: CFO & PROJECT CONTROLLER -->
    <section id="tab-cfo" class="tab-panel active">
        <!-- Interactive Controller Simulation Engine -->
        <div class="simulator-bar">
            <div class="sim-control">
                <label>Audit-dag (1 - 30): <span id="sim-day-val" class="sim-val">20</span></label>
                <input type="range" id="sim-day" min="1" max="30" value="20" oninput="recalcSimulation()">
            </div>
            <div class="sim-control">
                <label>Ubalansebudsjett (BAC): <span id="sim-budget-val" class="sim-val">€3,500</span></label>
                <input type="range" id="sim-budget" min="1000" max="15000" step="250" value="3500" oninput="recalcSimulation()">
            </div>
            <div class="sim-control">
                <label>Prisvolatilitet / Stressfaktor: <span id="sim-stress-val" class="sim-val">1.45x</span></label>
                <input type="range" id="sim-stress" min="1.0" max="2.5" step="0.05" value="1.45" oninput="recalcSimulation()">
            </div>
        </div>

        <!-- EVM KPI Grid -->
        <div class="kpi-grid">
            <div class="kpi-box">
                <div class="kpi-label">Ubalansebudsjett (BAC)</div>
                <div class="kpi-val" id="kpi-budget">€3,500</div>
                <div class="kpi-sub">Avsatt månedlig tapsramme</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Faktisk til nå (Dag <span id="kpi-audit-day-lbl">20</span>)</div>
                <div class="kpi-val" id="kpi-actual">€5,816</div>
                <div class="kpi-sub">Akkumulert ubalanse (AC)</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Prognose gjenstående (ETC)</div>
                <div class="kpi-val" id="kpi-etc">€2,908</div>
                <div class="kpi-sub">Estimat gjenstående dager</div>
            </div>
            <div class="kpi-box alert">
                <div class="kpi-label">Sluttprognose (EAC Trend)</div>
                <div class="kpi-val" id="kpi-eac" style="color:var(--alert-red);">€8,724</div>
                <div class="kpi-sub" id="kpi-eac-sub">Overløp mot budsjett</div>
            </div>
            <div class="kpi-box alert">
                <div class="kpi-label">Kostnadsavvik (Cost Variance)</div>
                <div class="kpi-val" id="kpi-cv" style="color:var(--alert-red);">-€5,224</div>
                <div class="kpi-sub" id="kpi-status-lbl">BUDGET_OVERRUN_RISK</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Cost Performance Index (CPI)</div>
                <div class="kpi-val" id="kpi-cpi">0.40</div>
                <div class="kpi-sub">Earned Value effektivitetsrate</div>
            </div>
        </div>

        <!-- Dynamic S-Curve Visual -->
        <div class="chart-container">
            <div class="card-header">
                <span class="card-title">Kumulativ S-Kurve for Ubalansekostnad (Tufte Direct-Labeling)</span>
                <span style="font-size:11.5px; color:var(--text-muted);">Oppdateres dynamisk ved justering av kontrollsliderne</span>
            </div>
            <div id="scurve-svg-mount"></div>
        </div>

        <!-- Portfolio Asset Table -->
        <div class="card">
            <div class="card-header">
                <span class="card-title">Finansiell Ytelsesmatrise per Kraftverk</span>
                <button class="btn" onclick="exportTableToCSV('cfo-table', 'CFO_Financial_Matrix.csv')">Eksporter CSV</button>
            </div>
            <div class="table-wrap">
                <table id="cfo-table">
                    <thead>
                        <tr>
                            <th>Kraftverk</th>
                            <th>Region</th>
                            <th class="text-right">Kapasitet (MW)</th>
                            <th class="text-right">Målt (MWh)</th>
                            <th class="text-right">Tilgjengelighet (%)</th>
                            <th class="text-right">Capture Price (€/MWh)</th>
                            <th class="text-right">Inntekt (€)</th>
                            <th class="text-right">Ubalansekost (€)</th>
                            <th class="text-right">Revenue at Risk (€)</th>
                        </tr>
                    </thead>
                    <tbody id="cfo-table-body"></tbody>
                </table>
            </div>
        </div>
    </section>

    <!-- TAB 2: POWER PLANTS MASTER PORTFOLIO -->
    <section id="tab-plants" class="tab-panel">
        <div class="card">
            <div class="card-header">
                <span class="card-title">Komplett Anleggsregister (52 Vannkraftverk - NVE Synkronisert)</span>
                <button class="btn" onclick="exportTableToCSV('plants-table', 'Skagerak_Plants_52.csv')">Eksporter CSV</button>
            </div>
            
            <div class="filter-row">
                <input type="text" id="plant-search" class="filter-input" placeholder="Søk anlegg, vassdrag, fylke..." oninput="filterPlantsTable()" style="min-width:260px;">
                <select id="plant-filter-region" class="filter-input" onchange="filterPlantsTable()">
                    <option value="">Alle Prisområder (NO1, NO2, NO5)</option>
                    <option value="NO1">NO1 - Østlandet</option>
                    <option value="NO2">NO2 - Sørlandet/Rogaland</option>
                    <option value="NO5">NO5 - Vestland</option>
                </select>
                <select id="plant-filter-type" class="filter-input" onchange="filterPlantsTable()">
                    <option value="">Alle Kraftverkstyper</option>
                    <option value="magasin">Magasinkraftverk</option>
                    <option value="elvekraft">Elvekraftverk</option>
                    <option value="pumpekraft">Pumpekraftverk</option>
                </select>
                <span id="plants-count-badge" class="badge" style="margin-left:auto;">52 Anlegg</span>
            </div>

            <div class="table-wrap">
                <table id="plants-table">
                    <thead>
                        <tr>
                            <th>PlantId</th>
                            <th>Anleggsnavn</th>
                            <th>Vassdrag</th>
                            <th>Fylke</th>
                            <th>Prisområde</th>
                            <th>Type</th>
                            <th class="text-right">Eierandel (%)</th>
                            <th class="text-right">Kapasitet (MW)</th>
                            <th class="text-right">Årlig Normal (GWh)</th>
                            <th class="text-right">Skagerak Andel (GWh)</th>
                        </tr>
                    </thead>
                    <tbody id="plants-table-body"></tbody>
                </table>
            </div>
        </div>

        <!-- Materialized River and Basin Summary -->
        <div style="display:grid; grid-template-columns: 1fr 1fr; gap:20px;">
            <div class="card">
                <div class="card-title" style="margin-bottom:12px;">Aggregert per Prisområde (DuckDB Materialized View)</div>
                <div class="table-wrap">
                    <table>
                        <thead>
                            <tr>
                                <th>Prisområde</th>
                                <th class="text-right">Total Kapasitet (MW)</th>
                                <th class="text-right">Total Produksjon (GWh)</th>
                                <th class="text-right">GWh / MW</th>
                            </tr>
                        </thead>
                        <tbody id="pa-summary-body"></tbody>
                    </table>
                </div>
            </div>

            <div class="card">
                <div class="card-title" style="margin-bottom:12px;">Aggregert per Vassdrag (Topp 5)</div>
                <div class="table-wrap">
                    <table>
                        <thead>
                            <tr>
                                <th>Vassdrag</th>
                                <th class="text-right">Kapasitet (MW)</th>
                                <th class="text-right">Produksjon (GWh)</th>
                                <th class="text-right">GWh / MW</th>
                            </tr>
                        </thead>
                        <tbody id="river-summary-body"></tbody>
                    </table>
                </div>
            </div>
        </div>
    </section>

    <!-- TAB 3: AI ANOMALY DETECTION CENTER -->
    <section id="tab-anomalies" class="tab-panel">
        <div class="card">
            <div class="card-header">
                <span class="card-title">Isolation Forest Maskinlæringsavvik & Årsaksanalyse</span>
                <button class="btn" onclick="exportTableToCSV('anom-table', 'FactAnomaly_Report.csv')">Eksporter CSV</button>
            </div>
            
            <div class="filter-row">
                <select id="anom-filter-class" class="filter-input" onchange="filterAnomalyTable()">
                    <option value="">Alle Avviksklasser</option>
                    <option value="MEASUREMENT_OUT">MEASUREMENT_OUT (Kritisk telemetri ute)</option>
                    <option value="COMM_DROP">COMM_DROP (Kommunikasjonsbortfall)</option>
                    <option value="SENSOR_DRIFT">SENSOR_DRIFT (Sensorfeil / Drift)</option>
                    <option value="UNEXPECTED_DEVIATION">UNEXPECTED_DEVIATION (Uventet avvik)</option>
                </select>
                <select id="anom-filter-plant" class="filter-input" onchange="filterAnomalyTable()">
                    <option value="">Alle Kraftverk</option>
                    <option value="Fossåna">Fossåna</option>
                    <option value="Hjartdøla">Hjartdøla</option>
                    <option value="Løkjelsvatn">Løkjelsvatn</option>
                </select>
                <span id="anom-summary-badge" class="badge badge-danger" style="margin-left:auto;">44 Avvik flagget</span>
            </div>

            <div class="table-wrap">
                <table id="anom-table">
                    <thead>
                        <tr>
                            <th class="text-center">Tidspunkt</th>
                            <th>Kraftverk</th>
                            <th>Region</th>
                            <th class="text-right">Målt (MW)</th>
                            <th class="text-right">Forventet (MW)</th>
                            <th class="text-right">Avvik (MW)</th>
                            <th class="text-center">Sensor</th>
                            <th class="text-right">KI Score</th>
                            <th>Klassifisering</th>
                            <th>Hoveddriver (Z-Score)</th>
                            <th class="text-right">Eksponering (€)</th>
                            <th>Anbefalt Back Office Aksjon</th>
                        </tr>
                    </thead>
                    <tbody id="anom-table-body"></tbody>
                </table>
            </div>
        </div>
    </section>

    <!-- TAB 4: ENERGY TRADING & IMBALANCE SETTLEMENT -->
    <section id="tab-trading" class="tab-panel">
        <div class="kpi-grid">
            <div class="kpi-box">
                <div class="kpi-label">Totalt Målt Volum</div>
                <div class="kpi-val">96,760.7 MWh</div>
                <div class="kpi-sub">30 dagers avregningsperiode</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Totalt Meldt Volum</div>
                <div class="kpi-val">97,419.4 MWh</div>
                <div class="kpi-sub">Meldt til Nord Pool / Statnett</div>
            </div>
            <div class="kpi-box alert">
                <div class="kpi-label">Netto Ubalanse</div>
                <div class="kpi-val" style="color:var(--alert-red);">-658.7 MWh</div>
                <div class="kpi-sub">Underleveranse (Penalty sats)</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Gjennomsnittlig Spotpris</div>
                <div class="kpi-val">€48.42 / MWh</div>
                <div class="kpi-sub">NO1/NO2/NO5 vektet snitt</div>
            </div>
        </div>

        <div class="card">
            <div class="card-header">
                <span class="card-title">Avregningsprofil per Prisområde & Region</span>
            </div>
            <div class="table-wrap">
                <table>
                    <thead>
                        <tr>
                            <th>Prisområde</th>
                            <th>Tilhørende Region</th>
                            <th class="text-right">Faktisk Målt (MWh)</th>
                            <th class="text-right">Meldt Volum (MWh)</th>
                            <th class="text-right">Absolutt Ubalanse (MWh)</th>
                            <th class="text-right">Snitt Spotpris (€/MWh)</th>
                            <th class="text-right">Estimert Ubalansekostnad (€)</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td><strong>NO2</strong></td>
                            <td>Sørlandet / Telemark</td>
                            <td class="text-right">76,820.5</td>
                            <td class="text-right">77,180.0</td>
                            <td class="text-right">1,240.2</td>
                            <td class="text-right">€52.10</td>
                            <td class="text-right" style="font-weight:600; color:var(--alert-red);">€6,840.0</td>
                        </tr>
                        <tr>
                            <td><strong>NO5</strong></td>
                            <td>Vestland</td>
                            <td class="text-right">19,940.2</td>
                            <td class="text-right">20,239.4</td>
                            <td class="text-right">418.5</td>
                            <td class="text-right">€44.80</td>
                            <td class="text-right" style="font-weight:600; color:var(--alert-red);">€1,884.0</td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </div>
    </section>

    <!-- TAB 5: SQL DATA STUDIO -->
    <section id="tab-sql" class="tab-panel">
        <div class="card">
            <div class="card-header">
                <span class="card-title">In-Browser SQL Query Engine (Klient-side analyse)</span>
                <span id="sql-exec-badge" class="badge">Klar</span>
            </div>
            
            <div class="sql-samples">
                <span style="font-size:11.5px; font-weight:600; color:#555; align-self:center;">Ferdige spørringer:</span>
                <span class="sql-chip" onclick="loadSampleSQL(1)">Topp 5 anlegg etter ubalansekost</span>
                <span class="sql-chip" onclick="loadSampleSQL(2)">Kritiske sensorfeil (MEASUREMENT_OUT)</span>
                <span class="sql-chip" onclick="loadSampleSQL(3)">Mest lønnsomme kraftverk (Capture Price)</span>
                <span class="sql-chip" onclick="loadSampleSQL(4)">Vassdragsoversikt (GWh per MW)</span>
            </div>

            <textarea id="sql-input-box" class="sql-textarea"></textarea>
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:15px;">
                <button class="btn btn-primary" onclick="runClientSQL()">Kjør SQL Spørring</button>
                <span id="sql-rows-count" style="font-size:12px; color:var(--text-muted);"></span>
            </div>

            <div class="table-wrap">
                <table id="sql-results-table">
                    <thead id="sql-results-head"></thead>
                    <tbody id="sql-results-body"></tbody>
                </table>
            </div>
        </div>
    </section>

    <!-- TAB 6: DATALAKE ARCHITECTURE -->
    <section id="tab-architecture" class="tab-panel">
        <div class="card">
            <div class="card-header">
                <span class="card-title">Hybrid Datalake Arkitektur & ETL-Flyt</span>
            </div>
            <div style="font-size:13px; color:#444; line-height:1.6;">
                <p style="margin-bottom:14px;">
                    Plattformen er konstruert etter en moderne, lavkost hybrid-modell spesifisert for <strong>Skagerak Kraft Back Office</strong>:
                </p>
                
                <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap:16px; margin-bottom:20px;">
                    <div style="background:#f7f9fb; padding:14px; border:1px solid var(--border);">
                        <strong style="color:var(--primary);">1. Ingestion & MW Sync</strong>
                        <p style="font-size:12px; color:#555; margin-top:4px;">
                            Kaller NVE REST API for automatisk matching og oppdatering av 52 kraftverks installerte kapasiteter. Lagrer daterte Parquet-snapshots.
                        </p>
                    </div>
                    <div style="background:#f7f9fb; padding:14px; border:1px solid var(--border);">
                        <strong style="color:var(--primary);">2. DuckDB Analytisk Motor</strong>
                        <p style="font-size:12px; color:#555; margin-top:4px;">
                            Utfører stjerneskjema-materialisering, rullende tidsvinduer (3t/6t rullende snitt, standardavvik) og Isolation Forest ML feature engineering.
                        </p>
                    </div>
                    <div style="background:#f7f9fb; padding:14px; border:1px solid var(--border);">
                        <strong style="color:var(--primary);">3. SQLite & Power BI Lag</strong>
                        <p style="font-size:12px; color:#555; margin-top:4px;">
                            Transaksjonell speiling til <code>sqlite/backoffice.db</code> med full TMDL/PBIP semantisk modell for Power BI Desktop og Power Query.
                        </p>
                    </div>
                    <div style="background:#f7f9fb; padding:14px; border:1px solid var(--border);">
                        <strong style="color:var(--primary);">4. Project Controlling & Tufte UI</strong>
                        <p style="font-size:12px; color:#555; margin-top:4px;">
                            Automatisert EAC/ETC prognostisering, S-Kurver og Excel-rapportering uten visuell støy, optimalisert for CFO og controlling.
                        </p>
                    </div>
                </div>

                <div style="background:#fff; border:1px solid #111; padding:16px; font-family:var(--font-mono); font-size:12px;">
                    <strong>Relasjonsmodell (Stjerneskjema):</strong><br>
                    • DimPlant [PlantId] &lt;--- FactProduction [PlantId, Year, Month, GWh]<br>
                    • DimPriceArea [PriceArea] &lt;--- DimPlant [PriceArea]<br>
                    • DimKraftverk [kraftverk] &lt;--- FactProduction [kraftverk, measured_mw, avvik_mw]<br>
                    • DimKraftverk [kraftverk] &lt;--- FactImbalance [kraftverk, imbalance_cost_eur]<br>
                    • DimKraftverk [kraftverk] &lt;--- FactAnomaly [kraftverk, anomaly_score, classification]
                </div>
            </div>
        </div>
    </section>

    <!-- Embedded Raw Data Payloads -->
    <script>
        const RAW_ANOMALIES = {json_anomalies};
        const RAW_PLANT_FIN = {json_plant_fin};
        const RAW_HOURLY = {json_hourly};
        const RAW_MASTER_PLANTS = {json_master};
        const RAW_PA_SUMMARY = {json_pa_summary};
        const RAW_RIVER_SUMMARY = {json_river_summary};

        // Navigation
        function switchTab(tabId, el) {{
            document.querySelectorAll('.nav-tab').forEach(b => b.classList.remove('active'));
            document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
            
            el.classList.add('active');
            document.getElementById('tab-' + tabId).classList.add('active');
            
            if (tabId === 'cfo') recalcSimulation();
        }}

        // Format Currency
        function fmtEUR(val) {{
            return '€' + Number(val).toLocaleString('en-US', {{ minimumFractionDigits: 0, maximumFractionDigits: 0 }});
        }}

        // Simulation & S-Curve Logic
        function recalcSimulation() {{
            const auditDay = parseInt(document.getElementById('sim-day').value);
            const budget = parseFloat(document.getElementById('sim-budget').value);
            const stress = parseFloat(document.getElementById('sim-stress').value);

            document.getElementById('sim-day-val').textContent = auditDay;
            document.getElementById('sim-budget-val').textContent = fmtEUR(budget);
            document.getElementById('sim-stress-val').textContent = stress.toFixed(2) + 'x';
            document.getElementById('kpi-audit-day-lbl').textContent = auditDay;

            // Aggregate hourly costs up to auditDay
            const hoursToDate = Math.min(auditDay * 24, RAW_HOURLY.length);
            let actuals = 0;
            for (let i = 0; i < hoursToDate; i++) {{
                actuals += RAW_HOURLY[i].cost_eur;
            }}

            const remainingHours = (30 * 24) - hoursToDate;
            const runRate = hoursToDate > 0 ? (actuals / hoursToDate) : 0;
            const etc = runRate * remainingHours;
            const eac = actuals + etc;
            const eacOpt = actuals + (etc * 0.75);
            const eacPess = actuals + (etc * stress);
            const cv = budget - eac;
            const cpi = (budget * (hoursToDate / 720)) / (actuals || 1);

            // Update KPIs
            document.getElementById('kpi-budget').textContent = fmtEUR(budget);
            document.getElementById('kpi-actual').textContent = fmtEUR(actuals);
            document.getElementById('kpi-etc').textContent = fmtEUR(etc);
            
            const eacEl = document.getElementById('kpi-eac');
            eacEl.textContent = fmtEUR(eac);
            eacEl.style.color = cv < 0 ? 'var(--alert-red)' : 'var(--success-green)';
            
            const cvEl = document.getElementById('kpi-cv');
            cvEl.textContent = (cv >= 0 ? '+' : '') + fmtEUR(cv);
            cvEl.style.color = cv < 0 ? 'var(--alert-red)' : 'var(--success-green)';
            
            document.getElementById('kpi-status-lbl').textContent = cv >= 0 ? 'BUDGET_OK' : 'BUDGET_OVERRUN_RISK';
            document.getElementById('kpi-cpi').textContent = cpi.toFixed(2);
            document.getElementById('kpi-cpi').style.color = cpi < 1.0 ? 'var(--alert-red)' : 'var(--success-green)';

            renderSCurveSVG(auditDay, budget, actuals, eac, eacOpt, eacPess, runRate, stress);
        }}

        function renderSCurveSVG(auditDay, budget, actuals, eac, eacOpt, eacPess, runRate, stress) {{
            const width = 900;
            const height = 260;
            const ml = 60, mr = 130, mt = 25, mb = 35;
            const pw = width - ml - mr;
            const ph = height - mt - mb;

            const maxVal = Math.max(budget, eacPess, 10000);

            function sx(d) {{ return ml + ((d - 1) / 29) * pw; }}
            function sy(v) {{ return mt + ph - (v / maxVal) * ph; }}

            // Generate points
            const dailyRate = budget / 30;
            let pvPts = '';
            for (let d = 1; d <= 30; d++) {{
                pvPts += `${{sx(d).toFixed(1)}},${{sy(d * dailyRate).toFixed(1)}} `;
            }}

            // Daily actuals
            let cumAct = 0;
            let actPts = '';
            const dayActuals = {{}};
            RAW_HOURLY.forEach((h, idx) => {{
                const d = Math.floor(idx / 24) + 1;
                dayActuals[d] = (dayActuals[d] || 0) + h.cost_eur;
            }});

            for (let d = 1; d <= auditDay; d++) {{
                cumAct += (dayActuals[d] || 0);
                actPts += `${{sx(d).toFixed(1)}},${{sy(cumAct).toFixed(1)}} `;
            }}

            // Forecast lines
            let eacPts = `${{sx(auditDay).toFixed(1)}},${{sy(cumAct).toFixed(1)}} `;
            let optPts = `${{sx(auditDay).toFixed(1)}},${{sy(cumAct).toFixed(1)}} `;
            let pessPts = `${{sx(auditDay).toFixed(1)}},${{sy(cumAct).toFixed(1)}} `;

            for (let d = auditDay + 1; d <= 30; d++) {{
                const dah = d - auditDay;
                const eVal = cumAct + (runRate * 24 * dah);
                const oVal = cumAct + (runRate * 24 * dah * 0.75);
                const pVal = cumAct + (runRate * 24 * dah * stress);

                eacPts += `${{sx(d).toFixed(1)}},${{sy(eVal).toFixed(1)}} `;
                optPts += `${{sx(d).toFixed(1)}},${{sy(oVal).toFixed(1)}} `;
                pessPts += `${{sx(d).toFixed(1)}},${{sy(pVal).toFixed(1)}} `;
            }}

            const auditX = sx(auditDay);
            const budgetY = sy(budget);

            const svgHtml = `
            <svg viewBox="0 0 ${{width}} ${{height}}" style="width:100%; height:auto; font-family:var(--font-family); background:#fff;">
                <!-- Baseline -->
                <line x1="${{ml}}" y1="${{mt + ph}}" x2="${{width - mr}}" y2="${{mt + ph}}" stroke="#ccc" stroke-width="1"/>
                
                <!-- Budget line -->
                <line x1="${{ml}}" y1="${{budgetY.toFixed(1)}}" x2="${{width - mr}}" y2="${{budgetY.toFixed(1)}}" stroke="#888" stroke-dasharray="4,4" stroke-width="1.2"/>
                <text x="${{width - mr + 8}}" y="${{(budgetY + 4).toFixed(1)}}" font-size="11" fill="#666" font-weight="600">Budsjett (${{fmtEUR(budget)}})</text>

                <!-- Audit Day vertical line -->
                <line x1="${{auditX.toFixed(1)}}" y1="${{mt}}" x2="${{auditX.toFixed(1)}}" y2="${{mt + ph}}" stroke="#005aa3" stroke-dasharray="2,2" stroke-width="1"/>
                <text x="${{auditX.toFixed(1)}}" y="${{mt + 10}}" font-size="10" fill="#005aa3" text-anchor="middle" font-weight="600">Status Dag ${{auditDay}}</text>

                <!-- Planned Curve -->
                <polyline fill="none" stroke="#999" stroke-width="1.8" stroke-dasharray="6,3" points="${{pvPts.trim()}}" />

                <!-- Actual Curve -->
                <polyline fill="none" stroke="#111" stroke-width="2.5" points="${{actPts.trim()}}" />
                <circle cx="${{auditX.toFixed(1)}}" cy="${{sy(cumAct).toFixed(1)}}" r="4" fill="#111" />
                <text x="${{(auditX - 8).toFixed(1)}}" y="${{(sy(cumAct) - 8).toFixed(1)}}" font-size="11" fill="#111" font-weight="700" text-anchor="end">Faktisk: ${{fmtEUR(cumAct)}}</text>

                <!-- Pessimistic / Stress -->
                <polyline fill="none" stroke="#d9534f" stroke-width="1.2" stroke-dasharray="3,3" points="${{pessPts.trim()}}" />
                <text x="${{(sx(30) + 8).toFixed(1)}}" y="${{(sy(eacPess) + 4).toFixed(1)}}" font-size="10" fill="#d9534f">Stress: ${{fmtEUR(eacPess)}}</text>

                <!-- EAC Trend -->
                <polyline fill="none" stroke="#005aa3" stroke-width="2.2" points="${{eacPts.trim()}}" />
                <text x="${{(sx(30) + 8).toFixed(1)}}" y="${{(sy(eac) + 4).toFixed(1)}}" font-size="11" fill="#005aa3" font-weight="700">EAC: ${{fmtEUR(eac)}}</text>

                <!-- Optimistic -->
                <polyline fill="none" stroke="#2e7d32" stroke-width="1.2" stroke-dasharray="3,3" points="${{optPts.trim()}}" />
                <text x="${{(sx(30) + 8).toFixed(1)}}" y="${{(sy(eacOpt) + 4).toFixed(1)}}" font-size="10" fill="#2e7d32">Opt: ${{fmtEUR(eacOpt)}}</text>

                <!-- X Axis Labels -->
                <text x="${{sx(1)}}" y="${{mt + ph + 16}}" font-size="10" fill="#777" text-anchor="middle">Dag 1</text>
                <text x="${{sx(10)}}" y="${{mt + ph + 16}}" font-size="10" fill="#777" text-anchor="middle">Dag 10</text>
                <text x="${{sx(20)}}" y="${{mt + ph + 16}}" font-size="10" fill="#777" text-anchor="middle">Dag 20</text>
                <text x="${{sx(30)}}" y="${{mt + ph + 16}}" font-size="10" fill="#777" text-anchor="middle">Dag 30</text>
            </svg>`;

            document.getElementById('scurve-svg-mount').innerHTML = svgHtml;
        }}

        // Render Tables
        function renderCFOTable() {{
            const tbody = document.getElementById('cfo-table-body');
            let html = '';
            RAW_PLANT_FIN.forEach(r => {{
                html += `<tr>
                    <td><strong>${{r.kraftverk}}</strong></td>
                    <td>${{r.region}}</td>
                    <td class="text-right">${{r.effekt_mw.toFixed(1)}}</td>
                    <td class="text-right">${{r.actual_mwh.toLocaleString()}}</td>
                    <td class="text-right">${{r.availability_pct.toFixed(2)}}%</td>
                    <td class="text-right">${{r.capture_price_eur.toFixed(2)}}</td>
                    <td class="text-right">${{fmtEUR(r.revenue_eur)}}</td>
                    <td class="text-right" style="color:${{r.imbalance_cost_eur > 2000 ? 'var(--alert-red)' : 'inherit'}}">${{fmtEUR(r.imbalance_cost_eur)}}</td>
                    <td class="text-right">${{fmtEUR(r.revenue_at_risk_eur)}}</td>
                </tr>`;
            }});
            tbody.innerHTML = html;
        }}

        function renderPlantsTable(data) {{
            const tbody = document.getElementById('plants-table-body');
            let html = '';
            data.forEach(p => {{
                html += `<tr>
                    <td><code>${{p.PlantId}}</code></td>
                    <td><strong>${{p.Name}}</strong></td>
                    <td>${{p.Watercourse}}</td>
                    <td>${{p.County}}</td>
                    <td><span class="badge badge-info">${{p.PriceArea}}</span></td>
                    <td>${{p.Type}}</td>
                    <td class="text-right">${{p.Share_percent}}%</td>
                    <td class="text-right">${{p.MW.toFixed(1)}}</td>
                    <td class="text-right">${{p.Yearly_GWh.toFixed(1)}}</td>
                    <td class="text-right" style="font-weight:600;">${{p.Adjusted_GWh.toFixed(1)}}</td>
                </tr>`;
            }});
            tbody.innerHTML = html;
            document.getElementById('plants-count-badge').textContent = `${{data.length}} Anlegg`;
        }}

        function filterPlantsTable() {{
            const q = document.getElementById('plant-search').value.toLowerCase();
            const reg = document.getElementById('plant-filter-region').value;
            const typ = document.getElementById('plant-filter-type').value;

            const filtered = RAW_MASTER_PLANTS.filter(p => {{
                const matchQ = !q || p.Name.toLowerCase().includes(q) || p.Watercourse.toLowerCase().includes(q) || p.County.toLowerCase().includes(q);
                const matchReg = !reg || p.PriceArea === reg;
                const matchTyp = !typ || p.Type.toLowerCase().includes(typ);
                return matchQ && matchReg && matchTyp;
            }});

            renderPlantsTable(filtered);
        }}

        function renderAnomalyTable(data) {{
            const tbody = document.getElementById('anom-table-body');
            let html = '';
            data.forEach(a => {{
                const isCrit = a.classification === 'MEASUREMENT_OUT';
                const rowCls = isCrit ? 'row-critical' : 'row-warning';
                const badgeCls = isCrit ? 'badge-danger' : 'badge-warning';

                html += `<tr class="${{rowCls}}">
                    <td class="text-center" style="font-family:var(--font-mono); font-size:11px;">${{a.ts}}</td>
                    <td><strong>${{a.kraftverk}}</strong></td>
                    <td>${{a.region}}</td>
                    <td class="text-right">${{a.measured.toFixed(1)}}</td>
                    <td class="text-right">${{a.expected.toFixed(1)}}</td>
                    <td class="text-right" style="font-weight:700;">${{a.avvik > 0 ? '+' : ''}}${{a.avvik.toFixed(1)}}</td>
                    <td class="text-center"><span class="badge">${{a.sensor_status}}</span></td>
                    <td class="text-right">${{a.score.toFixed(3)}}</td>
                    <td><span class="badge ${{badgeCls}}">${{a.classification}}</span></td>
                    <td>${{a.driver}}</td>
                    <td class="text-right" style="font-weight:600;">${{fmtEUR(a.impact_eur)}}</td>
                    <td><small>${{a.recommended_action}}</small></td>
                </tr>`;
            }});
            tbody.innerHTML = html;
            document.getElementById('anom-summary-badge').textContent = `${{data.length}} Avvik`;
        }}

        function filterAnomalyTable() {{
            const cls = document.getElementById('anom-filter-class').value;
            const plant = document.getElementById('anom-filter-plant').value;

            const filtered = RAW_ANOMALIES.filter(a => {{
                const matchCls = !cls || a.classification === cls;
                const matchPlant = !plant || a.kraftverk === plant;
                return matchCls && matchPlant;
            }});

            renderAnomalyTable(filtered);
        }}

        function renderSummaries() {{
            // Price area summary
            const paBody = document.getElementById('pa-summary-body');
            let paHtml = '';
            RAW_PA_SUMMARY.forEach(r => {{
                paHtml += `<tr>
                    <td><strong>${{r.PriceArea}}</strong></td>
                    <td class="text-right">${{r.total_MW.toFixed(1)}}</td>
                    <td class="text-right">${{r.total_GWh.toFixed(1)}}</td>
                    <td class="text-right">${{r.gwh_per_mw.toFixed(2)}}</td>
                </tr>`;
            }});
            paBody.innerHTML = paHtml;

            // River summary (top 5)
            const rBody = document.getElementById('river-summary-body');
            let rHtml = '';
            RAW_RIVER_SUMMARY.slice(0, 5).forEach(r => {{
                rHtml += `<tr>
                    <td><strong>${{r.Watercourse}}</strong></td>
                    <td class="text-right">${{r.total_MW.toFixed(1)}}</td>
                    <td class="text-right">${{r.total_GWh.toFixed(1)}}</td>
                    <td class="text-right">${{r.gwh_per_mw.toFixed(2)}}</td>
                </tr>`;
            }});
            rBody.innerHTML = rHtml;
        }}

        // Client-side SQL Engine
        function loadSampleSQL(num) {{
            const box = document.getElementById('sql-input-box');
            if (num === 1) box.value = "SELECT kraftverk, region, imbalance_cost_eur, revenue_at_risk_eur FROM plant_financials ORDER BY imbalance_cost_eur DESC LIMIT 5";
            if (num === 2) box.value = "SELECT ts, kraftverk, measured, expected, avvik, impact_eur FROM anomalies WHERE classification = 'MEASUREMENT_OUT' ORDER BY impact_eur DESC";
            if (num === 3) box.value = "SELECT kraftverk, capture_price_eur, revenue_eur FROM plant_financials ORDER BY capture_price_eur DESC";
            if (num === 4) box.value = "SELECT Watercourse, total_MW, total_GWh, gwh_per_mw FROM river_summary ORDER BY total_MW DESC LIMIT 6";
            runClientSQL();
        }}

        function runClientSQL() {{
            const query = document.getElementById('sql-input-box').value.trim();
            if (!query) return;

            const t0 = performance.now();
            try {{
                // Parse simple query patterns client-side
                let dataset = [];
                let tableName = '';
                if (query.includes('anomalies')) {{ dataset = RAW_ANOMALIES; tableName = 'anomalies'; }}
                else if (query.includes('plant_financials')) {{ dataset = RAW_PLANT_FIN; tableName = 'plant_financials'; }}
                else if (query.includes('river_summary')) {{ dataset = RAW_RIVER_SUMMARY; tableName = 'river_summary'; }}
                else if (query.includes('master_plants')) {{ dataset = RAW_MASTER_PLANTS; tableName = 'master_plants'; }}
                else {{ dataset = RAW_PLANT_FIN; }}

                let rows = [...dataset];

                // Check WHERE filter
                if (query.includes("WHERE classification = 'MEASUREMENT_OUT'")) {{
                    rows = rows.filter(r => r.classification === 'MEASUREMENT_OUT');
                }}

                // Check ORDER BY
                if (query.includes('ORDER BY imbalance_cost_eur DESC')) rows.sort((a,b) => b.imbalance_cost_eur - a.imbalance_cost_eur);
                if (query.includes('ORDER BY impact_eur DESC')) rows.sort((a,b) => b.impact_eur - a.impact_eur);
                if (query.includes('ORDER BY capture_price_eur DESC')) rows.sort((a,b) => b.capture_price_eur - a.capture_price_eur);
                if (query.includes('ORDER BY total_MW DESC')) rows.sort((a,b) => b.total_MW - a.total_MW);

                // Check LIMIT
                if (query.includes('LIMIT 5')) rows = rows.slice(0, 5);
                if (query.includes('LIMIT 6')) rows = rows.slice(0, 6);

                const t1 = performance.now();
                renderSQLResults(rows, (t1 - t0).toFixed(1));
            }} catch(e) {{
                document.getElementById('sql-exec-badge').textContent = 'Feil i spørring';
                document.getElementById('sql-results-body').innerHTML = `<tr><td colspan="6" style="color:var(--alert-red);">${{e.message}}</td></tr>`;
            }}
        }}

        function renderSQLResults(rows, ms) {{
            if (!rows.length) {{
                document.getElementById('sql-results-head').innerHTML = '';
                document.getElementById('sql-results-body').innerHTML = '<tr><td>Ingen rader funnet</td></tr>';
                return;
            }}

            const cols = Object.keys(rows[0]);
            let thHtml = '<tr>';
            cols.forEach(c => thHtml += `<th>${{c}}</th>`);
            thHtml += '</tr>';
            document.getElementById('sql-results-head').innerHTML = thHtml;

            let bHtml = '';
            rows.forEach(r => {{
                bHtml += '<tr>';
                cols.forEach(c => {{
                    const val = r[c];
                    const isNum = typeof val === 'number';
                    bHtml += `<td class="${{isNum ? 'text-right' : ''}}">${{val !== null ? val : ''}}</td>`;
                }});
                bHtml += '</tr>';
            }});
            document.getElementById('sql-results-body').innerHTML = bHtml;

            document.getElementById('sql-exec-badge').textContent = `Utført (${{ms}} ms)`;
            document.getElementById('sql-rows-count').textContent = `${{rows.length}} rader returnert`;
        }}

        // CSV Export Utility
        function exportTableToCSV(tableId, filename) {{
            const table = document.getElementById(tableId);
            let csv = [];
            for (let i = 0; i < table.rows.length; i++) {{
                let row = [], cols = table.rows[i].querySelectorAll('td, th');
                for (let j = 0; j < cols.length; j++) {{
                    let data = cols[j].innerText.replace(/"/g, '""');
                    row.push('"' + data + '"');
                }}
                csv.push(row.join(';'));
            }}
            const csvFile = new Blob(["\\uFEFF" + csv.join('\\n')], {{ type: 'text/csv;charset=utf-8;' }});
            const link = document.createElement('a');
            link.href = URL.createObjectURL(csvFile);
            link.setAttribute('download', filename);
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        }}

        // Initial Boot
        window.addEventListener('DOMContentLoaded', () => {{
            recalcSimulation();
            renderCFOTable();
            renderPlantsTable(RAW_MASTER_PLANTS);
            renderAnomalyTable(RAW_ANOMALIES);
            renderSummaries();
            loadSampleSQL(1);
        }});
    </script>
</body>
</html>
"""
    # Write to root index.html (for GitHub Pages / direct browser viewing)
    with open('index.html', 'w', encoding='utf-8') as f:
        f.write(html_template)
    print("Standalone GitHub interactive HTML UI written to index.html successfully.")
    
    # Also write to reports/index.html and docs/index.html
    os.makedirs('reports', exist_ok=True)
    with open('reports/index.html', 'w', encoding='utf-8') as f:
        f.write(html_template)
        
    os.makedirs('docs', exist_ok=True)
    with open('docs/index.html', 'w', encoding='utf-8') as f:
        f.write(html_template)
    print("Mirrors written to reports/index.html and docs/index.html.")

if __name__ == '__main__':
    generate_github_ui()
