import os
import sys
import time
import shutil
import subprocess
from datetime import datetime
from flask import Flask, Response, jsonify, render_template_string, request
import duckdb
import sqlite3

app = Flask(__name__)

DB_PATH = 'duckdb/backoffice.duckdb'
TEMP_DB_PATH = 'duckdb/backoffice_web_temp.duckdb'

def get_eac_metrics(db_path=DB_PATH, audit_day=20, budget_limit=3500.0, stress_factor=1.45):
    if not os.path.exists(db_path):
        return {
            'budget_limit': budget_limit,
            'actual_to_date': 0.0,
            'etc': 0.0,
            'eac': 0.0,
            'eac_optimistic': 0.0,
            'eac_pessimistic': 0.0,
            'cost_variance': budget_limit,
            'cpi': 1.0,
            'status': 'NO_DATABASE',
            'audit_day': audit_day,
            'scurve_data': []
        }
    
    temp_path = TEMP_DB_PATH + f"_{int(time.time() * 1000)}"
    copied = False
    try:
        shutil.copy2(db_path, temp_path)
        copied = True
    except Exception:
        temp_path = db_path
        
    try:
        con = duckdb.connect(temp_path, read_only=True)
        tables = con.execute("SELECT table_name FROM information_schema.tables WHERE table_name='FactImbalance';").fetchall()
        if not tables:
            con.close()
            return {
                'budget_limit': budget_limit,
                'actual_to_date': 0.0,
                'etc': 0.0,
                'eac': 0.0,
                'eac_optimistic': 0.0,
                'eac_pessimistic': 0.0,
                'cost_variance': budget_limit,
                'cpi': 1.0,
                'status': 'NO_DATA_TABLE',
                'audit_day': audit_day,
                'scurve_data': []
            }
            
        query = """
            SELECT timestamp, SUM(imbalance_cost_eur) as hourly_cost
            FROM FactImbalance
            GROUP BY timestamp
            ORDER BY timestamp
        """
        df = con.execute(query).fetchdf()
        con.close()
        
        if df.empty:
            return {
                'budget_limit': budget_limit,
                'actual_to_date': 0.0,
                'etc': 0.0,
                'eac': 0.0,
                'eac_optimistic': 0.0,
                'eac_pessimistic': 0.0,
                'cost_variance': budget_limit,
                'cpi': 1.0,
                'status': 'NO_RECORDS',
                'audit_day': audit_day,
                'scurve_data': []
            }
            
        total_hours = 30 * 24
        hours_to_date = min(audit_day * 24, len(df))
        remaining_hours = total_hours - hours_to_date
        
        actual_costs = float(df.iloc[:hours_to_date]['hourly_cost'].sum())
        run_rate_per_hour = actual_costs / hours_to_date if hours_to_date > 0 else 0.0
        
        etc_trend = run_rate_per_hour * remaining_hours
        eac_trend = actual_costs + etc_trend
        
        etc_optimistic = etc_trend * 0.75
        eac_optimistic = actual_costs + etc_optimistic
        
        etc_pessimistic = etc_trend * stress_factor
        eac_pessimistic = actual_costs + etc_pessimistic
        
        planned_value = budget_limit * (hours_to_date / total_hours)
        earned_value = planned_value
        cost_variance = budget_limit - eac_trend
        cpi = earned_value / actual_costs if actual_costs > 0 else 1.0
        
        # S-curve points
        df['day'] = [(i // 24) + 1 for i in range(len(df))]
        daily_actuals = df.groupby('day')['hourly_cost'].sum().to_dict()
        
        daily_scurve = []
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
        
        return {
            'budget_limit': round(budget_limit, 2),
            'actual_to_date': round(actual_costs, 2),
            'etc': round(etc_trend, 2),
            'eac': round(eac_trend, 2),
            'eac_optimistic': round(eac_optimistic, 2),
            'eac_pessimistic': round(eac_pessimistic, 2),
            'cost_variance': round(cost_variance, 2),
            'cpi': round(cpi, 3),
            'status': status,
            'audit_day': audit_day,
            'scurve_data': daily_scurve
        }
    except Exception as e:
        print(f"Error calculating EAC: {e}")
        return {
            'budget_limit': budget_limit,
            'actual_to_date': 0.0,
            'etc': 0.0,
            'eac': 0.0,
            'eac_optimistic': 0.0,
            'eac_pessimistic': 0.0,
            'cost_variance': budget_limit,
            'cpi': 1.0,
            'status': f"ERROR: {str(e)}",
            'audit_day': audit_day,
            'scurve_data': []
        }
    finally:
        if copied and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass

def get_file_status():
    files = {
        'skagerak_duckdb': 'duckdb/skagerak.duckdb',
        'backoffice_duckdb': 'duckdb/backoffice.duckdb',
        'skagerak_sqlite': 'sqlite/skagerak.db',
        'backoffice_sqlite': 'sqlite/backoffice.db',
        'cfo_report': 'reports/cfo_report.html',
        'excel_report': 'reports/BackOffice_Report_Professional.xlsx'
    }
    
    status = {}
    for name, path in files.items():
        if os.path.exists(path):
            stat = os.stat(path)
            size_mb = stat.st_size / (1024 * 1024)
            mtime = datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S')
            status[name] = {
                'exists': True,
                'path': path.replace('\\', '/'),
                'size': f"{size_mb:.2f} MB" if size_mb >= 0.01 else f"{stat.st_size} bytes",
                'modified': mtime
            }
        else:
            status[name] = {
                'exists': False,
                'path': path.replace('\\', '/'),
                'size': 'N/A',
                'modified': 'N/A'
            }
    return status

@app.route('/')
def index():
    eac = get_eac_metrics()
    files = get_file_status()
    
    html_page = """<!DOCTYPE html>
<html lang="no">
<head>
    <meta charset="UTF-8">
    <title>Skagerak Kraft - Kontrollpanel & Datalake Hub</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            color: #222;
            background-color: #fdfdfd;
            max-width: 1200px;
            margin: 30px auto;
            padding: 0 20px;
            line-height: 1.5;
        }
        h1 {
            font-size: 24px;
            font-weight: 700;
            color: #005aa3;
            margin-bottom: 4px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }
        .subtitle {
            font-size: 13px;
            color: #666;
            margin-bottom: 25px;
            font-style: italic;
        }
        .card {
            background: #fff;
            border: 1px solid #e0e0e0;
            padding: 20px;
            margin-bottom: 20px;
        }
        .card-title {
            font-size: 14px;
            font-weight: 700;
            text-transform: uppercase;
            margin-top: 0;
            margin-bottom: 15px;
            color: #005aa3;
            border-bottom: 1px solid #eee;
            padding-bottom: 6px;
            letter-spacing: 0.3px;
        }
        
        .metrics-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
            gap: 15px;
        }
        .metric-box {
            border-left: 3px solid #ccc;
            padding-left: 10px;
        }
        .metric-box.alert {
            border-left-color: #d9534f;
        }
        .metric-box.positive {
            border-left-color: #2e7d32;
        }
        .metric-label {
            font-size: 10.5px;
            text-transform: uppercase;
            color: #666;
            margin-bottom: 4px;
        }
        .metric-value {
            font-size: 19px;
            font-weight: bold;
            font-variant-numeric: tabular-nums;
        }
        .metric-value.negative { color: #d9534f; }
        .metric-value.positive { color: #2e7d32; }
        
        .status-badge {
            font-size: 11px;
            padding: 2px 6px;
            font-weight: bold;
            text-transform: uppercase;
        }
        .status-badge.risk {
            background-color: #fdf2f2;
            color: #d9534f;
            border: 1px solid #d9534f;
        }
        .status-badge.ok {
            background-color: #f2f9f2;
            color: #2e7d32;
            border: 1px solid #2e7d32;
        }

        .grid-2col {
            display: grid;
            grid-template-columns: 2fr 1fr;
            gap: 20px;
        }

        /* Controls */
        .slider-grid {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 20px;
            margin-top: 15px;
            background: #fafafa;
            padding: 15px;
            border: 1px solid #eee;
        }
        .slider-item label {
            display: block;
            font-size: 11px;
            font-weight: bold;
            text-transform: uppercase;
            color: #555;
            margin-bottom: 5px;
        }
        .slider-item input[type="range"] {
            width: 100%;
        }
        .slider-val {
            font-size: 13px;
            font-weight: bold;
            color: #005aa3;
        }

        /* Clean Tufte table */
        table {
            width: 100%;
            border-collapse: collapse;
            font-size: 12.5px;
        }
        th, td {
            padding: 7px 10px;
            text-align: left;
        }
        th {
            font-weight: 600;
            border-bottom: 1.5px solid #111;
            text-transform: uppercase;
            font-size: 11px;
            color: #333;
        }
        td {
            border-bottom: 1px solid #eee;
            font-variant-numeric: tabular-nums;
        }
        .text-right { text-align: right; }
        
        .btn-group {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            margin-bottom: 15px;
        }
        .btn {
            padding: 8px 16px;
            font-size: 12px;
            font-weight: bold;
            text-transform: uppercase;
            border: 1px solid #ccc;
            background: #fff;
            cursor: pointer;
            transition: 0.2s;
        }
        .btn-primary { color: #005aa3; border-color: #005aa3; }
        .btn-primary:hover { background: #f0f7ff; }
        .btn-success { color: #2e7d32; border-color: #2e7d32; }
        .btn-success:hover { background: #f0fff0; }
        .btn-warning { color: #856404; border-color: #ffeeba; background-color: #fffdf5; }
        .btn-warning:hover { background: #fff8e1; }
        .btn-secondary { color: #666; border-color: #ccc; }
        .btn-secondary:hover { background: #f5f5f5; }
        .btn:disabled { opacity: 0.5; cursor: not-allowed; }

        .console-container {
            background-color: #1e1e1e;
            color: #d4d4d4;
            padding: 12px;
            font-family: "Consolas", "Courier New", monospace;
            font-size: 11.5px;
            height: 320px;
            overflow-y: scroll;
            border: 1px solid #111;
            white-space: pre-wrap;
            margin-bottom: 15px;
        }
        
        .sql-input {
            width: 100%;
            height: 65px;
            font-family: "Consolas", monospace;
            font-size: 12px;
            padding: 8px;
            border: 1px solid #ccc;
            box-sizing: border-box;
            margin-bottom: 10px;
        }
        
        .report-links a {
            display: inline-block;
            margin-right: 15px;
            color: #005aa3;
            font-weight: 600;
            font-size: 13px;
            text-decoration: none;
        }
        .report-links a:hover {
            text-decoration: underline;
        }
    </style>
</head>
<body>
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
        <div>
            <h1>Skagerak Kraft — Back Office Kontrollpanel</h1>
            <div class="subtitle">Interaktivt kontrollpanel for EAC-prognoser, datalake ETL og SQL-analyse</div>
        </div>
        <div class="report-links">
            <a href="/reports/cfo_report.html" target="_blank">📊 Åpne HTML Dashboard</a>
            <a href="/reports/BackOffice_Report_Professional.xlsx" target="_blank">📥 Excel-rapport</a>
        </div>
    </div>
    
    <!-- Top metrics - Project Controlling -->
    <div class="card">
        <div class="card-title" style="display: flex; justify-content: space-between; align-items: center;">
            <span>Project Controller Prognose (EAC / ETC Ubalansekostnad)</span>
            <span id="risk-status-badge" class="status-badge {{ 'risk' if eac['status'] == 'BUDGET_OVERRUN_RISK' else 'ok' }}">
                {{ eac['status'] }}
            </span>
        </div>
        
        <div class="metrics-grid" id="metrics-container">
            <div class="metric-box">
                <div class="metric-label">Budsjettgrense (BAC)</div>
                <div class="metric-value">€{{ "{:,.0f}".format(eac['budget_limit']) }}</div>
            </div>
            <div class="metric-box">
                <div class="metric-label">Faktisk til nå (Dag <span id="lbl-audit-day">{{ eac['audit_day'] }}</span>)</div>
                <div class="metric-value">€{{ "{:,.0f}".format(eac['actual_to_date']) }}</div>
            </div>
            <div class="metric-box">
                <div class="metric-label">ETC (Gjenstående)</div>
                <div class="metric-value">€{{ "{:,.0f}".format(eac['etc']) }}</div>
            </div>
            <div class="metric-box {{ 'alert' if eac['cost_variance'] < 0 else 'positive' }}">
                <div class="metric-label">EAC (Sluttprognose Trend)</div>
                <div class="metric-value">€{{ "{:,.0f}".format(eac['eac']) }}</div>
            </div>
            <div class="metric-box {{ 'alert' if eac['cost_variance'] < 0 else 'positive' }}">
                <div class="metric-label">Kostnadsavvik (CV)</div>
                <div class="metric-value {{ 'negative' if eac['cost_variance'] < 0 else 'positive' }}">
                    €{{ "{:+,.0f}".format(eac['cost_variance']) }}
                </div>
            </div>
            <div class="metric-box">
                <div class="metric-label">Cost Performance Index</div>
                <div class="metric-value {{ 'negative' if eac['cpi'] < 1.0 else 'positive' }}">{{ eac['cpi'] }}</div>
            </div>
        </div>

        <!-- Interactive Simulation Sliders -->
        <div class="slider-grid">
            <div class="slider-item">
                <label>Audit-dag (1-30): <span id="val-day" class="slider-val">20</span></label>
                <input type="range" id="slider-day" min="1" max="30" value="20" oninput="updateSimulation()">
            </div>
            <div class="slider-item">
                <label>Ubalansebudsjett (€): <span id="val-budget" class="slider-val">3,500</span></label>
                <input type="range" id="slider-budget" min="1000" max="15000" step="250" value="3500" oninput="updateSimulation()">
            </div>
            <div class="slider-item">
                <label>Stressfaktor / Prisvolatilitet: <span id="val-stress" class="slider-val">1.45x</span></label>
                <input type="range" id="slider-stress" min="1.0" max="2.5" step="0.05" value="1.45" oninput="updateSimulation()">
            </div>
        </div>
    </div>
    
    <div class="grid-2col">
        <!-- Left: Execution Console & SQL Runner -->
        <div>
            <div class="card">
                <div class="card-title">Pipeline Orkestrering</div>
                <div class="btn-group">
                    <button class="btn btn-primary" id="btn-master" onclick="runPipeline('master')">Kjør Master Pipeline (Full)</button>
                    <button class="btn btn-success" id="btn-datalake" onclick="runPipeline('datalake')">Kjør Datalake (NVE)</button>
                    <button class="btn btn-warning" id="btn-ml" onclick="runPipeline('ml')">Kjør ML Avviksdeteksjon</button>
                    <button class="btn btn-secondary" onclick="clearConsole()">Tøm Logg</button>
                </div>
                <div class="console-container" id="console-log">Klar til å kjøre...
Klikk på en av knappene over for å orkestrere datalinjen.</div>
            </div>

            <!-- SQL Query Tool -->
            <div class="card">
                <div class="card-title">Interaktiv SQL Spørremotor (DuckDB)</div>
                <textarea id="sql-query" class="sql-input" placeholder="Skriv SQL spørring mot DuckDB (f.eks. SELECT kraftverk, ROUND(SUM(imbalance_cost_eur),1) as cost FROM FactImbalance GROUP BY kraftverk;)">SELECT kraftverk, ROUND(SUM(imbalance_cost_eur),1) as cost_eur FROM FactImbalance GROUP BY kraftverk ORDER BY cost_eur DESC;</textarea>
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
                    <button class="btn btn-primary" onclick="executeSQL()">Kjør SQL Spørring</button>
                    <span id="sql-status" style="font-size:11.5px; color:#666;"></span>
                </div>
                <div id="sql-result" style="max-height:220px; overflow-y:auto;"></div>
            </div>
        </div>
        
        <!-- Right: Local Files & Database Status -->
        <div>
            <div class="card">
                <div class="card-title">Lokale Databaser & Rapporter</div>
                <table>
                    <thead>
                        <tr>
                            <th>Filnavn</th>
                            <th>Størrelse</th>
                            <th>Sist endret</th>
                        </tr>
                    </thead>
                    <tbody id="files-table-body">
                        {% for key, val in files.items() %}
                        <tr>
                            <td>
                                {% if val['exists'] %}
                                <a href="file:///{{ val['path'] }}" style="text-decoration:none; color:#005aa3; font-weight:600;" target="_blank">
                                    {{ key }}
                                </a>
                                {% else %}
                                <span style="color:#999;">{{ key }} (mangler)</span>
                                {% endif %}
                            </td>
                            <td class="text-right">{{ val['size'] }}</td>
                            <td><small>{{ val['modified'] }}</small></td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>

            <div class="card">
                <div class="card-title">Systemarkitektur & Prinsipper</div>
                <p style="font-size:12px; color:#555; line-height:1.5;">
                    • <strong>DuckDB</strong>: Analytiske beregninger, Isolation Forest feature views og Parquet-snapshots.<br>
                    • <strong>SQLite</strong>: Transaksjonell datalake for Power BI & Power Query.<br>
                    • <strong>Tufte UI</strong>: Høy data-ink ratio, ingen vertikale rutenett, direkte merking.
                </p>
            </div>
        </div>
    </div>

    <script>
        let eventSource = null;

        function runPipeline(type) {
            if (eventSource) eventSource.close();
            
            const consoleLog = document.getElementById('console-log');
            const btnMaster = document.getElementById('btn-master');
            const btnDatalake = document.getElementById('btn-datalake');
            const btnMl = document.getElementById('btn-ml');
            
            btnMaster.disabled = true;
            btnDatalake.disabled = true;
            btnMl.disabled = true;
            
            consoleLog.textContent = `=== STARTER KJØRING AV ${type.toUpperCase()} PIPELINE ===\\n`;
            
            eventSource = new EventSource('/stream/' + type);
            eventSource.onmessage = function(event) {
                const data = event.data;
                consoleLog.textContent += data + '\\n';
                consoleLog.scrollTop = consoleLog.scrollHeight;
                
                if (data.includes("=== FULL MASTER PIPELINE FULLFØRT") || 
                    data.includes("=== PIPELINE RUN COMPLETED") || 
                    data.includes("=== PIPELINE RUN FAILED")) {
                    finishRun();
                }
            };
            
            eventSource.onerror = function() {
                finishRun();
            };
        }
        
        function finishRun() {
            if (eventSource) {
                eventSource.close();
                eventSource = null;
            }
            document.getElementById('btn-master').disabled = false;
            document.getElementById('btn-datalake').disabled = false;
            document.getElementById('btn-ml').disabled = false;
            refreshData();
        }
        
        function clearConsole() {
            document.getElementById('console-log').textContent = '';
        }

        function updateSimulation() {
            const day = document.getElementById('slider-day').value;
            const budget = document.getElementById('slider-budget').value;
            const stress = document.getElementById('slider-stress').value;
            
            document.getElementById('val-day').textContent = day;
            document.getElementById('val-budget').textContent = Number(budget).toLocaleString();
            document.getElementById('val-stress').textContent = stress + 'x';
            
            fetch(`/api/simulate?day=${day}&budget=${budget}&stress=${stress}`)
                .then(r => r.json())
                .then(renderEAC);
        }

        function renderEAC(eac) {
            document.getElementById('lbl-audit-day').textContent = eac.audit_day;
            const badge = document.getElementById('risk-status-badge');
            badge.textContent = eac.status;
            badge.className = 'status-badge ' + (eac.status === 'BUDGET_OVERRUN_RISK' ? 'risk' : 'ok');
            
            const mc = document.getElementById('metrics-container');
            mc.innerHTML = `
                <div class="metric-box">
                    <div class="metric-label">Budsjettgrense (BAC)</div>
                    <div class="metric-value">€` + formatNum(eac.budget_limit) + `</div>
                </div>
                <div class="metric-box">
                    <div class="metric-label">Faktisk til nå (Dag ` + eac.audit_day + `)</div>
                    <div class="metric-value">€` + formatNum(eac.actual_to_date) + `</div>
                </div>
                <div class="metric-box">
                    <div class="metric-label">ETC (Gjenstående)</div>
                    <div class="metric-value">€` + formatNum(eac.etc) + `</div>
                </div>
                <div class="metric-box ` + (eac.cost_variance < 0 ? 'alert' : 'positive') + `">
                    <div class="metric-label">EAC (Sluttprognose Trend)</div>
                    <div class="metric-value">€` + formatNum(eac.eac) + `</div>
                </div>
                <div class="metric-box ` + (eac.cost_variance < 0 ? 'alert' : 'positive') + `">
                    <div class="metric-label">Kostnadsavvik (CV)</div>
                    <div class="metric-value ` + (eac.cost_variance < 0 ? 'negative' : 'positive') + `">
                        €` + (eac.cost_variance >= 0 ? '+' : '') + formatNum(eac.cost_variance) + `
                    </div>
                </div>
                <div class="metric-box">
                    <div class="metric-label">Cost Performance Index</div>
                    <div class="metric-value ` + (eac.cpi < 1.0 ? 'negative' : 'positive') + `">` + eac.cpi.toFixed(2) + `</div>
                </div>
            `;
        }

        function executeSQL() {
            const query = document.getElementById('sql-query').value;
            const status = document.getElementById('sql-status');
            const resultDiv = document.getElementById('sql-result');
            
            status.textContent = "Kjører spørring...";
            fetch('/api/sql', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ sql: query })
            })
            .then(r => r.json())
            .then(data => {
                if (data.error) {
                    status.textContent = "Feil ved utførelse";
                    resultDiv.innerHTML = `<div style="color:#d9534f; font-size:12px; font-family:monospace; padding:8px; background:#fdf2f2;">${data.error}</div>`;
                } else {
                    status.textContent = `${data.row_count} rader hentet (${data.exec_ms} ms)`;
                    let tbl = '<table><thead><tr>';
                    data.columns.forEach(c => tbl += `<th>${c}</th>`);
                    tbl += '</tr></thead><tbody>';
                    data.rows.forEach(r => {
                        tbl += '<tr>';
                        r.forEach((cell, idx) => {
                            const isNum = typeof cell === 'number';
                            tbl += `<td class="${isNum ? 'text-right' : ''}">${cell !== null ? cell : ''}</td>`;
                        });
                        tbl += '</tr>';
                    });
                    tbl += '</tbody></table>';
                    resultDiv.innerHTML = tbl;
                }
            });
        }
        
        function refreshData() {
            updateSimulation();
            fetch('/api/data')
                .then(res => res.json())
                .then(data => {
                    const tableBody = document.getElementById('files-table-body');
                    let tableHtml = '';
                    for (const [key, val] of Object.entries(data.files)) {
                        tableHtml += `
                            <tr>
                                <td>` + 
                                    (val.exists ? `<a href="file:///` + val.path + `" style="text-decoration:none; color:#005aa3; font-weight:600;" target="_blank">` + key + `</a>` : `<span style="color:#999;">` + key + ` (mangler)</span>`) + `
                                </td>
                                <td class="text-right">` + val.size + `</td>
                                <td><small>` + val.modified + `</small></td>
                            </tr>
                        `;
                    }
                    tableBody.innerHTML = tableHtml;
                });
        }
        
        function formatNum(val) {
            return new Intl.NumberFormat('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 0 }).format(val);
        }
    </script>
</body>
</html>
"""
    return render_template_string(html_page, eac=eac, files=files)

@app.route('/api/simulate')
def api_simulate():
    day = int(request.args.get('day', 20))
    budget = float(request.args.get('budget', 3500.0))
    stress = float(request.args.get('stress', 1.45))
    eac = get_eac_metrics(audit_day=day, budget_limit=budget, stress_factor=stress)
    return jsonify(eac)

@app.route('/api/data')
def api_data():
    eac = get_eac_metrics()
    files = get_file_status()
    return jsonify({
        'eac': eac,
        'files': files
    })

@app.route('/api/sql', methods=['POST'])
def api_sql():
    data = request.get_json() or {}
    sql = data.get('sql', '').strip()
    if not sql:
        return jsonify({'error': 'Ingen SQL-spørring oppgitt'})
        
    t0 = time.time()
    try:
        con = duckdb.connect('duckdb/backoffice.duckdb', read_only=True)
        cur = con.execute(sql)
        cols = [desc[0] for desc in cur.description] if cur.description else []
        rows = cur.fetchall()
        con.close()
        t1 = time.time()
        return jsonify({
            'columns': cols,
            'rows': rows,
            'row_count': len(rows),
            'exec_ms': round((t1 - t0) * 1000, 1)
        })
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/stream/<pipeline_name>')
def stream_pipeline(pipeline_name):
    def event_stream():
        if pipeline_name == 'master':
            cmd = [sys.executable, '-u', 'run_pipeline.py', '--all']
        elif pipeline_name == 'datalake':
            cmd = [sys.executable, '-u', 'run_pipeline.py', '--datalake']
        elif pipeline_name == 'ml':
            cmd = [sys.executable, '-u', 'run_pipeline.py', '--ml']
        else:
            yield "data: Error: Ugyldig pipelinetype\\n\\n"
            return
            
        yield f"data: Kjører {' '.join(cmd)}...\\n\\n"
        
        env = os.environ.copy()
        env['PYTHONUNBUFFERED'] = '1'
        
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            cwd=os.getcwd(),
            env=env
        )
        
        for line in iter(process.stdout.readline, ''):
            if not line:
                break
            clean_line = line.rstrip('\r\n')
            yield f"data: {clean_line}\\n\\n"
            
        process.wait()
        
        if process.returncode == 0:
            yield "data: \\n=== PIPELINE RUN COMPLETED SUCCESSFULLY ===\\n\\n"
        else:
            yield f"data: \\n=== PIPELINE RUN FAILED WITH RETURN CODE {process.returncode} ===\\n\\n"
            
    return Response(event_stream(), mimetype='text/event-stream')

if __name__ == '__main__':
    print("Skagerak Kraft - Back Office Web UI starting at http://127.0.0.1:5000")
    app.run(debug=False, port=5000)
