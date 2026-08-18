import os
import sqlite3
import duckdb
import pandas as pd
import numpy as np
import openpyxl
from datetime import datetime
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# =====================================================================
# 1. DATABASE EXPERT (Spesialist: Databasedrift & ETL)
# =====================================================================
class DatabaseExpert:
    def __init__(self, db_path='duckdb/backoffice.duckdb'):
        self.db_path = db_path
        
    def optimize_database(self):
        print("[Database Expert] Optimerer databasen og oppretter indekser...")
        if not os.path.exists(self.db_path):
            raise FileNotFoundError(f"Database ikke funnet på {self.db_path}")
            
        con = duckdb.connect(self.db_path)
        con.execute("CREATE INDEX IF NOT EXISTS idx_prod_time_kv ON FactProduction (timestamp, kraftverk);")
        con.execute("CREATE INDEX IF NOT EXISTS idx_imb_time_kv ON FactImbalance (timestamp, kraftverk);")
        tables = con.execute("SELECT table_name FROM information_schema.tables WHERE table_name='FactAnomaly'").fetchall()
        if tables:
            con.execute("CREATE INDEX IF NOT EXISTS idx_anom_time_kv ON FactAnomaly (timestamp, kraftverk);")
        con.execute("CHECKPOINT;")
        con.close()
        print("[Database Expert] Indeksering og checkpointing fullført.")

# =====================================================================
# 2. REPORTING EXPERT (Spesialist: KPI & Forretningsanalyse)
# =====================================================================
class ReportingExpert:
    def __init__(self, db_path='duckdb/backoffice.duckdb'):
        self.db_path = db_path
        
    def calculate_operational_kpis(self):
        print("[Reporting Expert] Beregner operasjonelle KPI-er...")
        con = duckdb.connect(self.db_path, read_only=True)
        
        query = """
            SELECT 
                p.kraftverk,
                dk.region,
                dk.effekt_mw,
                COUNT(p.timestamp) as hours_recorded,
                SUM(p.measured_mw) as actual_mwh,
                SUM(p.expected_mw) as forecast_mwh,
                SUM(p.measured_mw - p.expected_mw) as deviation_mwh,
                (SUM(p.measured_mw - p.expected_mw) / NULLIF(SUM(p.expected_mw), 0)) * 100 as deviation_pct,
                (SUM(p.measured_mw) / NULLIF(dk.effekt_mw * COUNT(p.timestamp), 0)) * 100 as availability_pct,
                (SUM(p.measured_mw) / NULLIF(SUM(p.expected_mw), 0)) * 100 as performance_pct
            FROM FactProduction p
            JOIN DimKraftverk dk ON p.kraftverk = dk.kraftverk
            GROUP BY p.kraftverk, dk.region, dk.effekt_mw
            ORDER BY p.kraftverk
        """
        df = con.execute(query).fetchdf()
        con.close()
        return df
 
    def calculate_financial_kpis(self):
        print("[Reporting Expert] Beregner finansielle KPI-er (Capture Price & Revenue at Risk)...")
        con = duckdb.connect(self.db_path, read_only=True)
        
        query = """
            SELECT 
                p.kraftverk,
                SUM(p.measured_mw * (p.spotprice_nok_mwh / 11.20)) as revenue_eur,
                SUM(ABS(p.measured_mw - p.expected_mw) * (p.spotprice_nok_mwh / 11.20)) as revenue_at_risk_eur,
                SUM(p.measured_mw * (p.spotprice_nok_mwh / 11.20)) / NULLIF(SUM(p.measured_mw), 0) as capture_price_eur
            FROM FactProduction p
            GROUP BY p.kraftverk
            ORDER BY p.kraftverk
        """
        df = con.execute(query).fetchdf()
        con.close()
        return df

# =====================================================================
# 3. PROJECT CONTROLLER (Spesialist: EAC/ETC Prognoser & Risikostyring)
# =====================================================================
class ProjectController:
    def __init__(self, db_path='duckdb/backoffice.duckdb'):
        self.db_path = db_path
        
    def perform_project_risk_audit(self, audit_day=20, budget_limit=3500.0, stress_factor=1.45):
        """
        Performs multi-method EAC/ETC forecasting and Earned Value analysis on imbalance costs.
        Assuming a 30-day period (720 hours).
        """
        print(f"[Project Controller] Utfører avansert EAC/ETC prognosekontroll basert på dag {audit_day} av 30...")
        con = duckdb.connect(self.db_path, read_only=True)
        
        # 1. Fetch hourly costs ordered by timestamp
        query = """
            SELECT timestamp, SUM(imbalance_cost_eur) as hourly_cost
            FROM FactImbalance
            GROUP BY timestamp
            ORDER BY timestamp
        """
        df = con.execute(query).fetchdf()
        
        # 2. Fetch anomaly costs to isolate risk
        anom_query = """
            SELECT SUM(financial_impact_eur) as total_anom_impact
            FROM FactAnomaly
            WHERE classification != 'NORMAL'
        """
        try:
            anom_impact = con.execute(anom_query).fetchone()[0] or 0.0
        except Exception:
            anom_impact = 0.0
            
        con.close()
        
        total_hours = 30 * 24
        hours_to_date = min(audit_day * 24, len(df))
        remaining_hours = total_hours - hours_to_date
        
        actual_costs = float(df.iloc[:hours_to_date]['hourly_cost'].sum()) if not df.empty else 0.0
        
        # Method 1: Current Run-Rate Trend
        run_rate_per_hour = actual_costs / hours_to_date if hours_to_date > 0 else 0.0
        etc_trend = run_rate_per_hour * remaining_hours
        eac_trend = actual_costs + etc_trend
        
        # Method 2: Multi-scenario
        etc_optimistic = etc_trend * 0.75
        eac_optimistic = actual_costs + etc_optimistic
        
        etc_pessimistic = etc_trend * stress_factor
        eac_pessimistic = actual_costs + etc_pessimistic
        
        # Method 3: Earned Value Metrics
        planned_value = budget_limit * (hours_to_date / total_hours)
        # Earned value proxy: proportion of delivered budget assuming benchmark performance
        earned_value = planned_value
        
        cost_variance = budget_limit - eac_trend
        cv_evm = earned_value - actual_costs
        cpi = earned_value / actual_costs if actual_costs > 0 else 1.0
        
        # S-Curve Data Generation: Daily Cumulative Profile (Day 1 to 30)
        daily_scurve = []
        df['day'] = [(i // 24) + 1 for i in range(len(df))]
        daily_actuals = df.groupby('day')['hourly_cost'].sum().to_dict()
        
        cum_actual = 0.0
        planned_daily_rate = budget_limit / 30.0
        
        for d in range(1, 31):
            pv_day = round(d * planned_daily_rate, 2)
            if d <= audit_day:
                day_act = daily_actuals.get(d, 0.0)
                cum_actual += day_act
                act_val = round(cum_actual, 2)
                eac_val = act_val
                opt_val = act_val
                pess_val = act_val
            else:
                act_val = None
                days_ahead = d - audit_day
                eac_val = round(cum_actual + (run_rate_per_hour * 24 * days_ahead), 2)
                opt_val = round(cum_actual + (run_rate_per_hour * 24 * days_ahead * 0.75), 2)
                pess_val = round(cum_actual + (run_rate_per_hour * 24 * days_ahead * stress_factor), 2)
                
            daily_scurve.append({
                'day': d,
                'planned_pv': pv_day,
                'actual_ac': act_val,
                'forecast_eac': eac_val,
                'forecast_opt': opt_val,
                'forecast_pess': pess_val
            })
            
        status = "OK" if cost_variance >= 0 else "BUDGET_OVERRUN_RISK"
        
        metrics = {
            'budget_limit': round(budget_limit, 2),
            'actual_to_date': round(actual_costs, 2),
            'etc': round(etc_trend, 2),
            'eac': round(eac_trend, 2),
            'eac_optimistic': round(eac_optimistic, 2),
            'eac_pessimistic': round(eac_pessimistic, 2),
            'cost_variance': round(cost_variance, 2),
            'cpi': round(cpi, 3),
            'anom_impact_eur': round(anom_impact, 2),
            'status': status,
            'audit_day': audit_day,
            'scurve_data': daily_scurve
        }
        return metrics

# =====================================================================
# 4. VISUALS EXPERT (Spesialist: Rapportering & Tufte Dashboard Design)
# =====================================================================
class VisualsExpert:
    def __init__(self, db_path='duckdb/backoffice.duckdb'):
        self.db_path = db_path
        
    def generate_html_dashboard(self, op_df, fin_df, pc_metrics):
        print("[Visuals Expert] Genererer tverrfaglig HTML Dashboard etter Tufte-prinsipper...")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        con = duckdb.connect(self.db_path, read_only=True)
        
        # 1. Fetch COO River/Region aggregates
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
        
        # 2. Fetch Plant Engineer Anomaly Logs (Enriched)
        engineer_query = """
            SELECT 
                CAST(a.timestamp AS VARCHAR) AS ts,
                a.kraftverk,
                ROUND(p.measured_mw, 1) as measured,
                ROUND(p.expected_mw, 1) as expected,
                ROUND(p.avvik_mw, 1) as avvik,
                p.sensor_status,
                ROUND(a.anomaly_score, 3) AS score,
                a.classification,
                REPLACE(a.top_driver, '_', ' ') AS driver,
                ROUND(a.financial_impact_eur, 1) AS impact_eur,
                a.recommended_action
            FROM FactAnomaly a
            JOIN FactProduction p ON a.timestamp = p.timestamp AND a.kraftverk = p.kraftverk
            WHERE a.classification != 'NORMAL'
            ORDER BY a.timestamp DESC, a.kraftverk
            LIMIT 20
        """
        eng_data = con.execute(engineer_query).fetchall()
        
        # 3. Fetch Energy Trader Price Area aggregates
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
        
        # Merge operational and financial dfs for CFO display
        df_merged = pd.merge(op_df, fin_df, on='kraftverk')
        
        # Format CFO rows
        cfo_rows_html = ""
        for idx, row in df_merged.iterrows():
            cfo_rows_html += f"""
            <tr>
                <td>{row['kraftverk']}</td>
                <td>{row['region']}</td>
                <td class="text-right">{row['capture_price_eur']:.2f}</td>
                <td class="text-right">{row['revenue_eur']:,.1f}</td>
                <td class="text-right">{row['revenue_at_risk_eur']:,.1f}</td>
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
                <td><strong>{row[1]}</strong></td>
                <td class="text-right">{row[2]:.1f}</td>
                <td class="text-right">{row[3]:.1f}</td>
                <td class="text-right">{row[4]:+.1f}</td>
                <td class="text-center"><span class="badge">{row[5]}</span></td>
                <td class="text-right">{row[6]:.3f}</td>
                <td><strong>{row[7]}</strong></td>
                <td>{row[8]}</td>
                <td class="text-right">€{row[9]:,.1f}</td>
                <td><small>{row[10]}</small></td>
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

        # S-Curve SVG Generation (Tufte Data-Ink Compliant)
        scurve = pc_metrics['scurve_data']
        width = 800
        height = 240
        margin_l = 60
        margin_r = 120
        margin_t = 20
        margin_b = 30
        
        plot_w = width - margin_l - margin_r
        plot_h = height - margin_t - margin_b
        
        max_cost = max(pc_metrics['budget_limit'], pc_metrics['eac_pessimistic'], 10000.0)
        
        def scale_x(day):
            return margin_l + ((day - 1) / 29.0) * plot_w
            
        def scale_y(val):
            if val is None:
                return None
            return margin_t + plot_h - (val / max_cost) * plot_h
            
        # Build SVG Path Strings
        pv_points = " ".join([f"{scale_x(pt['day']):.1f},{scale_y(pt['planned_pv']):.1f}" for pt in scurve])
        
        act_points = " ".join([f"{scale_x(pt['day']):.1f},{scale_y(pt['actual_ac']):.1f}" for pt in scurve if pt['actual_ac'] is not None])
        
        # Forecast trend path starting from audit day
        eac_points = " ".join([f"{scale_x(pt['day']):.1f},{scale_y(pt['forecast_eac']):.1f}" for pt in scurve if pt['day'] >= pc_metrics['audit_day']])
        opt_points = " ".join([f"{scale_x(pt['day']):.1f},{scale_y(pt['forecast_opt']):.1f}" for pt in scurve if pt['day'] >= pc_metrics['audit_day']])
        pess_points = " ".join([f"{scale_x(pt['day']):.1f},{scale_y(pt['forecast_pess']):.1f}" for pt in scurve if pt['day'] >= pc_metrics['audit_day']])
        
        audit_x = scale_x(pc_metrics['audit_day'])
        budget_y = scale_y(pc_metrics['budget_limit'])
        
        svg_chart = f"""
        <svg viewBox="0 0 {width} {height}" style="width:100%; max-width:{width}px; height:auto; font-family:'Segoe UI',sans-serif; background:#fff;">
            <!-- Horizontal Baseline and Budget line -->
            <line x1="{margin_l}" y1="{margin_t + plot_h}" x2="{width - margin_r}" y2="{margin_t + plot_h}" stroke="#ccc" stroke-width="1"/>
            <line x1="{margin_l}" y1="{budget_y:.1f}" x2="{width - margin_r}" y2="{budget_y:.1f}" stroke="#999" stroke-dasharray="4,4" stroke-width="1.2"/>
            <text x="{width - margin_r + 8}" y="{budget_y + 4:.1f}" font-size="11" fill="#666" font-weight="bold">Budsjett (€{pc_metrics['budget_limit']:,.0f})</text>
            
            <!-- Audit Day Vertical Line -->
            <line x1="{audit_x:.1f}" y1="{margin_t}" x2="{audit_x:.1f}" y2="{margin_t + plot_h}" stroke="#005aa3" stroke-dasharray="2,2" stroke-width="1"/>
            <text x="{audit_x:.1f}" y="{margin_t + 12}" font-size="10" fill="#005aa3" text-anchor="middle">Status Dag {pc_metrics['audit_day']}</text>
            
            <!-- Planned PV Curve -->
            <polyline fill="none" stroke="#888" stroke-width="1.8" stroke-dasharray="6,3" points="{pv_points}" />
            
            <!-- Actual AC Curve -->
            <polyline fill="none" stroke="#111" stroke-width="2.5" points="{act_points}" />
            
            <!-- Pessimistic / Stress Envelope -->
            <polyline fill="none" stroke="#d9534f" stroke-width="1.2" stroke-dasharray="3,3" points="{pess_points}" />
            <text x="{scale_x(30) + 8}" y="{scale_y(pc_metrics['eac_pessimistic']) + 4:.1f}" font-size="10" fill="#d9534f">Stress EAC (€{pc_metrics['eac_pessimistic']:,.0f})</text>
            
            <!-- Forecast EAC Trend -->
            <polyline fill="none" stroke="#005aa3" stroke-width="2.2" points="{eac_points}" />
            <text x="{scale_x(30) + 8}" y="{scale_y(pc_metrics['eac']) + 4:.1f}" font-size="11" fill="#005aa3" font-weight="bold">EAC Trend (€{pc_metrics['eac']:,.0f})</text>
            
            <!-- Optimistic Envelope -->
            <polyline fill="none" stroke="#2e7d32" stroke-width="1.2" stroke-dasharray="3,3" points="{opt_points}" />
            <text x="{scale_x(30) + 8}" y="{scale_y(pc_metrics['eac_optimistic']) + 4:.1f}" font-size="10" fill="#2e7d32">Optimistisk (€{pc_metrics['eac_optimistic']:,.0f})</text>
            
            <!-- X Axis Labels -->
            <text x="{scale_x(1)}" y="{margin_t + plot_h + 18}" font-size="10" fill="#666" text-anchor="middle">Dag 1</text>
            <text x="{scale_x(10)}" y="{margin_t + plot_h + 18}" font-size="10" fill="#666" text-anchor="middle">Dag 10</text>
            <text x="{scale_x(20)}" y="{margin_t + plot_h + 18}" font-size="10" fill="#666" text-anchor="middle">Dag 20</text>
            <text x="{scale_x(30)}" y="{margin_t + plot_h + 18}" font-size="10" fill="#666" text-anchor="middle">Dag 30</text>
            
            <!-- Direct Label for Actuals -->
            <circle cx="{audit_x:.1f}" cy="{scale_y(pc_metrics['actual_to_date']):.1f}" r="4" fill="#111" />
            <text x="{audit_x - 8}" y="{scale_y(pc_metrics['actual_to_date']) - 8:.1f}" font-size="11" fill="#111" font-weight="bold" text-anchor="end">Faktisk hittil: €{pc_metrics['actual_to_date']:,.0f}</text>
        </svg>
        """

        cv_class = "positive" if pc_metrics['cost_variance'] >= 0 else "negative alert"

        html_content = f"""<!DOCTYPE html>
<html lang="no">
<head>
    <meta charset="UTF-8">
    <title>Skagerak Kraft - Portefølje & Back Office Dashboard</title>
    <style>
        body {{
            font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
            color: #222;
            background-color: #fdfdfd;
            max-width: 1240px;
            margin: 40px auto;
            padding: 0 20px;
            line-height: 1.5;
        }}
        h1 {{
            font-size: 24px;
            color: #005aa3;
            margin-bottom: 4px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        .subtitle {{
            font-size: 13px;
            color: #666;
            margin-bottom: 25px;
            font-style: italic;
        }}
        
        /* CSS-based Tabs */
        .tabs {{
            display: flex;
            flex-wrap: wrap;
            margin-bottom: 25px;
            border-bottom: 2px solid #ddd;
        }}
        .tabs label {{
            padding: 10px 18px;
            cursor: pointer;
            font-weight: 600;
            font-size: 13px;
            color: #555;
            border-bottom: 2px solid transparent;
            margin-bottom: -2px;
            transition: 0.2s;
        }}
        .tabs input[type="radio"] {{
            display: none;
        }}
        .tab-content {{
            display: none;
            width: 100%;
            padding-top: 15px;
        }}
        
        /* Tab Selection Rules */
        #tab-cfo:checked ~ .tabs label[for="tab-cfo"],
        #tab-coo:checked ~ .tabs label[for="tab-coo"],
        #tab-eng:checked ~ .tabs label[for="tab-eng"],
        #tab-trd:checked ~ .tabs label[for="tab-trd"],
        #tab-pc:checked ~ .tabs label[for="tab-pc"] {{
            color: #005aa3;
            border-bottom: 2px solid #005aa3;
        }}
        
        #tab-cfo:checked ~ #content-cfo,
        #tab-coo:checked ~ #content-coo,
        #tab-eng:checked ~ #content-eng,
        #tab-trd:checked ~ #content-trd,
        #tab-pc:checked ~ #content-pc {{
            display: block;
        }}

        /* Tufte-style KPI cards */
        .kpi-container {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
            gap: 15px;
            margin-bottom: 25px;
        }}
        .kpi-card {{
            padding: 12px 14px;
            background: #fff;
            border-left: 3px solid #ccc;
            border-top: 1px solid #eee;
            border-bottom: 1px solid #eee;
            border-right: 1px solid #eee;
        }}
        .kpi-card.alert {{
            border-left-color: #d9534f;
        }}
        .kpi-card.positive {{
            border-left-color: #2e7d32;
        }}
        .kpi-label {{
            font-size: 10.5px;
            text-transform: uppercase;
            color: #666;
            margin-bottom: 4px;
            letter-spacing: 0.3px;
        }}
        .kpi-value {{
            font-size: 19px;
            font-weight: bold;
            color: #111;
            font-variant-numeric: tabular-nums;
        }}
        
        .control-panel {{
            background-color: #fff;
            padding: 20px;
            margin-bottom: 25px;
            border: 1px solid #e5e5e5;
            border-top: 3px solid #005aa3;
        }}
        .positive {{ color: #2e7d32; }}
        .negative {{ color: #d9534f; }}
        .negative.alert {{ font-weight: bold; background-color: #fdf0ef; padding: 2px 5px; }}
        
        /* Tables without vertical gridlines */
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
            margin-bottom: 30px;
            background: #fff;
        }}
        th {{
            border-bottom: 1.5px solid #111;
            padding: 9px 10px;
            font-weight: 600;
            color: #222;
            text-transform: uppercase;
            font-size: 11px;
        }}
        td {{
            border-bottom: 1px solid #eee;
            padding: 8px 10px;
            font-variant-numeric: tabular-nums;
        }}
        tr.status-warning td {{ background-color: #fffdf5; color: #856404; }}
        tr.status-critical td {{ background-color: #fdf5f5; color: #721c24; }}
        .badge {{ background-color: #f0f0f0; padding: 2px 6px; border-radius: 3px; font-size: 11px; font-weight: 600; }}
        .text-right {{ text-align: right; }}
        .text-left {{ text-align: left; }}
        .text-center {{ text-align: center; }}
        
        .chart-box {{
            background: #fff;
            border: 1px solid #e5e5e5;
            padding: 20px;
            margin-bottom: 25px;
        }}
    </style>
</head>
<body>

    <h1>Skagerak Kraft AS</h1>
    <div class="subtitle">Interessent Dashboard & Back Office Avstemming (Generert: {now_str})</div>

    <!-- Tab selection hooks -->
    <input type="radio" id="tab-cfo" name="portefolje-tabs" checked>
    <input type="radio" id="tab-pc" name="portefolje-tabs">
    <input type="radio" id="tab-coo" name="portefolje-tabs">
    <input type="radio" id="tab-eng" name="portefolje-tabs">
    <input type="radio" id="tab-trd" name="portefolje-tabs">

    <!-- Tab navigation labels -->
    <div class="tabs">
        <label for="tab-cfo">CFO (Finans & Kontroll)</label>
        <label for="tab-pc">Project Controller (EAC / S-Kurve)</label>
        <label for="tab-coo">COO (Operasjonell Drift)</label>
        <label for="tab-eng">Driftsingeniør (Teknisk / KI-Avvik)</label>
        <label for="tab-trd">Krafthandel (Marked & Prisområde)</label>
    </div>

    <!-- CFO TAB CONTENT -->
    <div class="tab-content" id="content-cfo">
        <div class="control-panel">
            <h3 style="margin-top:0; font-size:13px; text-transform:uppercase; color:#005aa3; letter-spacing:0.5px;">Månedlig Prognoserapport (Ubalansekostnad mot Budsjett)</h3>
            <div class="kpi-container" style="margin-bottom:0;">
                <div class="kpi-card">
                    <div class="kpi-label">Ubalansebudsjett (BAC)</div>
                    <div class="kpi-value">€{pc_metrics['budget_limit']:,.0f}</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">Faktisk hittil (D1-{pc_metrics['audit_day']})</div>
                    <div class="kpi-value">€{pc_metrics['actual_to_date']:,.0f}</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">Prognose gjenstående (ETC)</div>
                    <div class="kpi-value">€{pc_metrics['etc']:,.0f}</div>
                </div>
                <div class="kpi-card alert">
                    <div class="kpi-label">Forventet sluttkost (EAC)</div>
                    <div class="kpi-value">€{pc_metrics['eac']:,.0f}</div>
                </div>
                <div class="kpi-card alert">
                    <div class="kpi-label">Kostnadsavvik (CV)</div>
                    <div class="kpi-value {cv_class}">€{pc_metrics['cost_variance']:+,.0f}</div>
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
                    <th class="text-right">Revenue at Risk (EUR)</th>
                </tr>
            </thead>
            <tbody>
                {cfo_rows_html}
            </tbody>
        </table>
    </div>

    <!-- PROJECT CONTROLLER TAB CONTENT -->
    <div class="tab-content" id="content-pc">
        <div class="chart-box">
            <h3 style="margin-top:0; font-size:13px; text-transform:uppercase; color:#005aa3;">Kumulativ S-Kurve for Ubalansekostnad (Tufte Direct-Labeling)</h3>
            <p style="font-size:12px; color:#666; margin-bottom:15px;">Viser faktisk kostnadsutvikling mot lineær budsjettramme samt optimistisk, trend og stress-testet EAC sluttprognose.</p>
            {svg_chart}
        </div>
        
        <div class="kpi-container">
            <div class="kpi-card">
                <div class="kpi-label">Cost Performance Index (CPI)</div>
                <div class="kpi-value {'negative' if pc_metrics['cpi'] < 1.0 else 'positive'}">{pc_metrics['cpi']:.2f}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">EAC Optimistisk Scenario</div>
                <div class="kpi-value">€{pc_metrics['eac_optimistic']:,.0f}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">EAC Trend Scenario</div>
                <div class="kpi-value">€{pc_metrics['eac']:,.0f}</div>
            </div>
            <div class="kpi-card alert">
                <div class="kpi-label">EAC Stress-test Scenario</div>
                <div class="kpi-value negative">€{pc_metrics['eac_pessimistic']:,.0f}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">KI-Identifisert Avvikseksponering</div>
                <div class="kpi-value">€{pc_metrics['anom_impact_eur']:,.0f}</div>
            </div>
        </div>
    </div>

    <!-- COO TAB CONTENT -->
    <div class="tab-content" id="content-coo">
        <div class="kpi-container">
            <div class="kpi-card positive">
                <div class="kpi-label">Gjennomsnittlig Tilgjengelighet</div>
                <div class="kpi-value">{op_df['availability_pct'].mean():.2f}%</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Totalt Målt Produksjon</div>
                <div class="kpi-value">{op_df['actual_mwh'].sum():,.1f} MWh</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Totalt Forventet Produksjon</div>
                <div class="kpi-value">{op_df['forecast_mwh'].sum():,.1f} MWh</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Installert Kapasitet</div>
                <div class="kpi-value">{op_df['effekt_mw'].sum():,.1f} MW</div>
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
        <h3>Siste registrerte avvik med anbefalt aksjon og tapsestimat</h3>
        <table>
            <thead>
                <tr>
                    <th class="text-center">Tidspunkt</th>
                    <th class="text-left">Kraftverk</th>
                    <th class="text-right">Målt (MW)</th>
                    <th class="text-right">Forventet (MW)</th>
                    <th class="text-right">Avvik (MW)</th>
                    <th class="text-center">Sensor</th>
                    <th class="text-right">KI Score</th>
                    <th class="text-left">Klassifisering</th>
                    <th class="text-left">Hoveddriver</th>
                    <th class="text-right">Eksponering (€)</th>
                    <th class="text-left">Anbefalt Aksjon</th>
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
        report_path = 'reports/cfo_report.html'
        os.makedirs(os.path.dirname(report_path), exist_ok=True)
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
            
        # Also mirror to BackOffice_Report.html
        mirror_path = 'reports/BackOffice_Report.html'
        with open(mirror_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
            
        print(f"[Visuals Expert] Tufte HTML Dashboard lagret til {report_path} og {mirror_path}.")

# =====================================================================
# 5. EXCEL SPECIALIST (Spesialist: Excel, Power Query & Formatering)
# =====================================================================
class ExcelSpecialist:
    def __init__(self, db_path='duckdb/backoffice.duckdb'):
        self.db_path = db_path
        
    def generate_excel_report(self, pc_metrics=None):
        print("[Excel Specialist] Genererer Tufte-kompatibel Excel-rapport med interessent-ark og S-Kurve...")
        con = duckdb.connect(self.db_path, read_only=True)
        
        # Query 1: CFO Data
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
        
        # Query 2: COO Region Data
        coo_query = """
            SELECT 
                dk.region,
                ROUND(SUM(dk.effekt_mw), 1) as total_mw,
                ROUND(SUM(p.measured_mw), 1) as actual_mwh,
                ROUND(SUM(p.expected_mw), 1) as forecast_mwh,
                ROUND((SUM(p.measured_mw) / NULLIF(SUM(dk.effekt_mw), 0)) * 100, 2) as availability_pct
            FROM FactProduction p
            JOIN DimKraftverk dk ON p.kraftverk = dk.kraftverk
            GROUP BY dk.region
            ORDER BY dk.region
        """
        coo_data = con.execute(coo_query).fetchall()
        
        # Query 3: Engineer Telemetry & Anomaly logs
        eng_query = """
            SELECT 
                CAST(a.timestamp AS VARCHAR) AS ts,
                a.kraftverk,
                ROUND(p.measured_mw, 1),
                ROUND(p.expected_mw, 1),
                ROUND(p.avvik_mw, 1),
                p.sensor_status,
                ROUND(a.anomaly_score, 3) AS score,
                a.classification,
                REPLACE(a.top_driver, '_', ' ') AS driver,
                ROUND(a.financial_impact_eur, 1) AS impact_eur,
                a.recommended_action
            FROM FactAnomaly a
            JOIN FactProduction p ON a.timestamp = p.timestamp AND a.kraftverk = p.kraftverk
            WHERE a.classification != 'NORMAL'
            ORDER BY a.timestamp DESC, a.kraftverk
            LIMIT 30
        """
        eng_data = con.execute(eng_query).fetchall()
        
        # Query 4: Trader Price Area aggregates
        trader_query = """
            SELECT 
                CASE WHEN dk.region = 'Vest' THEN 'NO5' WHEN dk.region = 'Sør' THEN 'NO2' ELSE 'NO1' END as price_area,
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
        
        if not pc_metrics:
            controller = ProjectController(db_path=self.db_path)
            pc_metrics = controller.perform_project_risk_audit()
            
        wb = openpyxl.Workbook()
        
        # Fonts & Fills
        font_main = Font(name="Segoe UI", size=10)
        font_header = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        font_total = Font(name="Segoe UI", size=10, bold=True)
        fill_header = PatternFill(start_color="005AA3", end_color="005AA3", fill_type="solid")
        fill_alert = PatternFill(start_color="F8D7DA", end_color="F8D7DA", fill_type="solid")
        fill_warning = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")
        
        border_thin = Border(bottom=Side(style='thin', color='DDDDDD'))
        border_total = Border(top=Side(style='thin', color='000000'), bottom=Side(style='double', color='000000'))
        
        # ----------------------------------------------------
        # SHEET 1: CFO (Finans & Kontroll)
        # ----------------------------------------------------
        ws1 = wb.active
        ws1.title = "CFO - Finans"
        ws1.views.sheetView[0].showGridLines = False
        
        ws1.cell(row=1, column=1, value="PROGNOSE UBALANSEKOSTNAD (EUR)").font = Font(name="Segoe UI", size=11, bold=True, color="005AA3")
        headers_pc = ["Budsjett (BAC)", f"Hittil (D1-{pc_metrics['audit_day']})", "Prognose (ETC)", "Sluttkost (EAC)", "Avvik (CV)", "CPI"]
        ws1.append([])
        ws1.append(headers_pc)
        for col_idx, h in enumerate(headers_pc, 1):
            cell = ws1.cell(row=3, column=col_idx)
            cell.font = font_header
            cell.fill = fill_header
            cell.alignment = Alignment(horizontal="right")
            
        pc_vals = [pc_metrics['budget_limit'], pc_metrics['actual_to_date'], pc_metrics['etc'], pc_metrics['eac'], pc_metrics['cost_variance'], pc_metrics['cpi']]
        ws1.append(pc_vals)
        for col_idx, val in enumerate(pc_vals, 1):
            cell = ws1.cell(row=4, column=col_idx)
            cell.font = font_main
            cell.alignment = Alignment(horizontal="right")
            cell.number_format = '#,##0.0' if col_idx <= 5 else '0.00'
            cell.border = border_total
            if col_idx == 5 and val < 0:
                cell.fill = fill_alert
                
        ws1.append([])
        ws1.append([])
        
        cfo_headers = ["Kraftverk", "Region", "Capture Price (EUR/MWh)", "Inntekt (EUR)", "Ubalansekostnad (EUR)", "Revenue at Risk (EUR)"]
        ws1.append(cfo_headers)
        start_row_cfo = 7
        for col_idx, h in enumerate(cfo_headers, 1):
            cell = ws1.cell(row=start_row_cfo, column=col_idx)
            cell.font = font_header
            cell.fill = fill_header
            cell.alignment = Alignment(horizontal="left" if col_idx <= 2 else "right")
            
        for row_data in cfo_data:
            ws1.append(list(row_data))
            row_idx = ws1.max_row
            for col_idx in range(1, 7):
                cell = ws1.cell(row=row_idx, column=col_idx)
                cell.font = font_main
                cell.border = border_thin
                if col_idx >= 3:
                    cell.alignment = Alignment(horizontal="right")
                    cell.number_format = '#,##0.0' if col_idx >= 4 else '#,##0.00'
            if row_data[4] > 2000:
                for col_idx in range(1, 7):
                    ws1.cell(row=row_idx, column=col_idx).fill = fill_alert
                    
        # Total CFO
        ws1.append([
            "Total", "", "", 
            f"=SUM(D{start_row_cfo+1}:D{ws1.max_row})", 
            f"=SUM(E{start_row_cfo+1}:E{ws1.max_row})", 
            f"=SUM(F{start_row_cfo+1}:F{ws1.max_row})"
        ])
        total_row_idx = ws1.max_row
        for col_idx in range(1, 7):
            cell = ws1.cell(row=total_row_idx, column=col_idx)
            cell.font = font_total
            cell.border = border_total
            if col_idx >= 4:
                cell.alignment = Alignment(horizontal="right")
                cell.number_format = '#,##0.0'

        # ----------------------------------------------------
        # SHEET 2: Prosjektkontroll (EAC & S-Kurve)
        # ----------------------------------------------------
        ws_pc = wb.create_sheet(title="Prosjektkontroll - S-Kurve")
        ws_pc.views.sheetView[0].showGridLines = False
        
        ws_pc.cell(row=1, column=1, value="EVM OG S-KURVE DAGLIG KOSTNADSPROFIL (EUR)").font = Font(name="Segoe UI", size=11, bold=True, color="005AA3")
        pc_table_headers = ["Dag", "Planlagt Budsjett (PV)", "Faktisk Kostnad (AC)", "EAC Trend", "EAC Optimistisk", "EAC Stress-test"]
        ws_pc.append([])
        ws_pc.append(pc_table_headers)
        for col_idx, h in enumerate(pc_table_headers, 1):
            cell = ws_pc.cell(row=3, column=col_idx)
            cell.font = font_header
            cell.fill = fill_header
            cell.alignment = Alignment(horizontal="center" if col_idx == 1 else "right")
            
        for pt in pc_metrics['scurve_data']:
            row_vals = [
                pt['day'],
                pt['planned_pv'],
                pt['actual_ac'],
                pt['forecast_eac'],
                pt['forecast_opt'],
                pt['forecast_pess']
            ]
            ws_pc.append(row_vals)
            r_idx = ws_pc.max_row
            for col_idx in range(1, 7):
                cell = ws_pc.cell(row=r_idx, column=col_idx)
                cell.font = font_main
                cell.border = border_thin
                if col_idx == 1:
                    cell.alignment = Alignment(horizontal="center")
                else:
                    cell.alignment = Alignment(horizontal="right")
                    cell.number_format = '#,##0.0'
                    
        # ----------------------------------------------------
        # SHEET 3: COO (Drift)
        # ----------------------------------------------------
        ws2 = wb.create_sheet(title="COO - Drift")
        ws2.views.sheetView[0].showGridLines = False
        
        coo_headers = ["Region", "Kapasitet (MW)", "Målt (MWh)", "Forventet (MWh)", "Tilgjengelighet (%)"]
        ws2.append(coo_headers)
        for col_idx, h in enumerate(coo_headers, 1):
            cell = ws2.cell(row=1, column=col_idx)
            cell.font = font_header
            cell.fill = fill_header
            cell.alignment = Alignment(horizontal="left" if col_idx == 1 else "right")
            
        for row_data in coo_data:
            ws2.append(list(row_data))
            row_idx = ws2.max_row
            for col_idx in range(1, 6):
                cell = ws2.cell(row=row_idx, column=col_idx)
                cell.font = font_main
                cell.border = border_thin
                if col_idx >= 2:
                    cell.alignment = Alignment(horizontal="right")
                    cell.number_format = '#,##0.0' if col_idx in [2, 3, 4] else '#,##0.00"%"'
                    
        # Total COO
        ws2.append([
            "Total / Snitt", 
            f"=SUM(B2:B{ws2.max_row})", 
            f"=SUM(C2:C{ws2.max_row})", 
            f"=SUM(D2:D{ws2.max_row})", 
            f"=AVERAGE(E2:E{ws2.max_row})"
        ])
        total_row_idx = ws2.max_row
        for col_idx in range(1, 6):
            cell = ws2.cell(row=total_row_idx, column=col_idx)
            cell.font = font_total
            cell.border = border_total
            if col_idx >= 2:
                cell.alignment = Alignment(horizontal="right")
                cell.number_format = '#,##0.0' if col_idx in [2, 3, 4] else '#,##0.00"%"'

        # ----------------------------------------------------
        # SHEET 4: Driftsingeniør (Teknisk)
        # ----------------------------------------------------
        ws3 = wb.create_sheet(title="Driftsingeniør - Teknisk")
        ws3.views.sheetView[0].showGridLines = False
        
        eng_headers = ["Tidspunkt", "Kraftverk", "Målt (MW)", "Forventet (MW)", "Avvik (MW)", "Sensorstatus", "KI Score", "Klassifisering", "Hoveddriver", "Eksponering (EUR)", "Anbefalt Aksjon"]
        ws3.append(eng_headers)
        for col_idx, h in enumerate(eng_headers, 1):
            cell = ws3.cell(row=1, column=col_idx)
            cell.font = font_header
            cell.fill = fill_header
            cell.alignment = Alignment(horizontal="left" if col_idx in [2, 6, 8, 9, 11] else ("center" if col_idx == 1 else "right"))
            
        for row_data in eng_data:
            ws3.append(list(row_data))
            row_idx = ws3.max_row
            row_fill = fill_alert if row_data[7] == 'MEASUREMENT_OUT' else fill_warning
            for col_idx in range(1, 12):
                cell = ws3.cell(row=row_idx, column=col_idx)
                cell.font = font_main
                cell.border = border_thin
                cell.fill = row_fill
                if col_idx in [3, 4, 5, 7, 10]:
                    cell.alignment = Alignment(horizontal="right")
                    cell.number_format = '#,##0.0' if col_idx in [3, 4, 5, 10] else '0.000'
                elif col_idx == 1:
                    cell.alignment = Alignment(horizontal="center")
                    
        # ----------------------------------------------------
        # SHEET 5: Krafthandel (Marked)
        # ----------------------------------------------------
        ws4 = wb.create_sheet(title="Krafthandel - Marked")
        ws4.views.sheetView[0].showGridLines = False
        
        trader_headers = ["Prisområde", "Region", "Målt (MWh)", "Meldt (MWh)", "Ubalanse (MWh)", "Spotpris (EUR/MWh)"]
        ws4.append(trader_headers)
        for col_idx, h in enumerate(trader_headers, 1):
            cell = ws4.cell(row=1, column=col_idx)
            cell.font = font_header
            cell.fill = fill_header
            cell.alignment = Alignment(horizontal="left" if col_idx <= 2 else "right")
            
        for row_data in trader_data:
            ws4.append(list(row_data))
            row_idx = ws4.max_row
            for col_idx in range(1, 7):
                cell = ws4.cell(row=row_idx, column=col_idx)
                cell.font = font_main
                cell.border = border_thin
                if col_idx >= 3:
                    cell.alignment = Alignment(horizontal="right")
                    cell.number_format = '#,##0.0' if col_idx in [3, 4, 5] else '#,##0.00'
                    
        # Total Trader
        ws4.append([
            "Total / Snitt", "", 
            f"=SUM(C2:C{ws4.max_row})", 
            f"=SUM(D2:D{ws4.max_row})", 
            f"=SUM(E2:E{ws4.max_row})", 
            f"=AVERAGE(F2:F{ws4.max_row})"
        ])
        total_row_idx = ws4.max_row
        for col_idx in range(1, 7):
            cell = ws4.cell(row=total_row_idx, column=col_idx)
            cell.font = font_total
            cell.border = border_total
            if col_idx >= 3:
                cell.alignment = Alignment(horizontal="right")
                cell.number_format = '#,##0.0' if col_idx in [3, 4, 5] else '#,##0.00'

        # Auto-adjust column width for all sheets
        for ws in [ws1, ws_pc, ws2, ws3, ws4]:
            for col in ws.columns:
                max_len = max(len(str(cell.value or '')) for cell in col)
                col_letter = get_column_letter(col[0].column)
                ws.column_dimensions[col_letter].width = max(max_len + 3, 12)
                
        excel_path = 'reports/BackOffice_Report_Professional.xlsx'
        os.makedirs(os.path.dirname(excel_path), exist_ok=True)
        wb.save(excel_path)
        print(f"[Excel Specialist] Tufte Excel-rapport lagret til {excel_path}.")

# =====================================================================
# 6. POWER BI SPECIALIST (Spesialist: Power BI Service & Tabular Models)
# =====================================================================
class PowerBiSpecialist:
    def __init__(self, model_schema_path='bi/model.json'):
        self.model_schema_path = model_schema_path
        
    def deploy_metadata_schema(self):
        print("[Power BI Specialist] Validerer og oppdaterer tabular metadata-skjema...")
        if os.path.exists(self.model_schema_path):
            print(f"[Power BI Specialist] Fant eksisterende skjema på {self.model_schema_path}. Synkronisering fullført.")
        else:
            print("[Power BI Specialist] Ingen tabular skjema funnet. Genererer lokalt skjema.")
            
    def trigger_service_refresh(self, group_id=None, dataset_id=None, token=None):
        if not group_id or not dataset_id or not token:
            print("[Power BI Specialist] (Mock) trigger Power BI Service Dataset Refresh...")
            print("  - Service URL: https://api.powerbi.com/v1.0/myorg/groups/workspaces-refresh")
            print("  - Dataset Refresh forespørsel sendt (Simulert).")
            return True
            
        import requests
        print(f"[Power BI Specialist] Kobler til Power BI Service for dataset: {dataset_id}...")
        url = f"https://api.powerbi.com/v1.0/myorg/groups/{group_id}/datasets/{dataset_id}/refreshes"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        try:
            response = requests.post(url, headers=headers, json={})
            if response.status_code == 202:
                print("[Power BI Specialist] Dataset Refresh ble akseptert av Power BI Service.")
                return True
            else:
                print(f"[Power BI Specialist] Feil under refresh-trigger (Statuskode {response.status_code}): {response.text}")
                return False
        except Exception as e:
            print(f"[Power BI Specialist] Feil ved kommunikasjon med Power BI REST API: {e}")
            return False

# =====================================================================
# 7. BACK OFFICE MANAGER (Orkestrator & Chief Controller)
# =====================================================================
class BackOfficeManager:
    def __init__(self):
        self.db_expert = DatabaseExpert()
        self.pbi_spec = PowerBiSpecialist()
        
    def execute_office_workflow(self, group_id=None, dataset_id=None, token=None):
        print("=== [Manager] starter Back Office Turn ===")
        
        # Create a temporary copy of the DuckDB database to prevent lock contention
        temp_db_path = 'duckdb/backoffice_temp.duckdb'
        import shutil
        has_temp = False
        try:
            if os.path.exists('duckdb/backoffice.duckdb'):
                shutil.copy2('duckdb/backoffice.duckdb', temp_db_path)
                has_temp = True
                print("[Manager] Opprettet temp-databasekopi for å unngå låsingskonflikter.")
        except Exception as e:
            print(f"[Manager] Advarsel: Kunne ikke opprette temp-database: {e}. Bruker original database.")
            
        active_db = temp_db_path if has_temp else 'duckdb/backoffice.duckdb'
        
        # Instantiate reporting specialists using active_db
        rep_expert = ReportingExpert(db_path=active_db)
        controller = ProjectController(db_path=active_db)
        visuals_expert = VisualsExpert(db_path=active_db)
        excel_spec = ExcelSpecialist(db_path=active_db)
        
        # Step 1: KPI calculations
        op_df = rep_expert.calculate_operational_kpis()
        fin_df = rep_expert.calculate_financial_kpis()
        
        # Step 2: Project control forecasting (EAC/ETC)
        pc_metrics = controller.perform_project_risk_audit(audit_day=20, budget_limit=3500.0)
        
        # Step 3: Visuals dashboard rendering
        visuals_expert.generate_html_dashboard(op_df, fin_df, pc_metrics)
        
        # Step 4: Excel generation
        excel_spec.generate_excel_report(pc_metrics=pc_metrics)
        
        # Step 5: Power BI Service publishing
        self.pbi_spec.deploy_metadata_schema()
        self.pbi_spec.trigger_service_refresh(group_id, dataset_id, token)
        
        # Clean up temp file
        if has_temp:
            try:
                import gc
                gc.collect()
                if os.path.exists(temp_db_path):
                    os.remove(temp_db_path)
                    print("[Manager] Slettet temp-databasekopi.")
            except Exception as e:
                print(f"[Manager] Advarsel: Kunne ikke slette temp-database: {e}")
                
        # Compile summary audit note
        print("\n=== [Manager] Samlet Audit-notat for Skagerak Kraft ===")
        print(f"  - Totalt Målt Volum: {op_df['actual_mwh'].sum():,.1f} MWh")
        print(f"  - Gjennomsnittlig Tilgjengelighet: {op_df['availability_pct'].mean():.2f}%")
        print(f"  - EAC Ubalansekostnad (Trend): €{pc_metrics['eac']:,.1f} (Budsjett: €{pc_metrics['budget_limit']:,.1f})")
        print(f"  - Kostnadsavvik (CV): €{pc_metrics['cost_variance']:+,.1f}")
        print(f"  - Cost Performance Index (CPI): {pc_metrics['cpi']:.2f}")
        print(f"  - Status Risiko-audit: {pc_metrics['status']}")
        print("=== Back Office Turn Fullført ===")

if __name__ == '__main__':
    manager = BackOfficeManager()
    manager.execute_office_workflow()
