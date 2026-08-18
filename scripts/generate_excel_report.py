import os
import duckdb
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

def generate_report():
    print("Generating Tufte-compliant Excel report...")
    db_path = 'duckdb/backoffice.duckdb'
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Database not found. Run ML pipeline first.")
        
    con = duckdb.connect(db_path)
    
    # 1. Fetch Data from Views and Tables
    print("Fetching data from DuckDB...")
    
    # Overview metrics
    plant_summary_query = """
        SELECT 
            p.kraftverk AS "Plant",
            dk.region AS "Region",
            dk.effekt_mw AS "Capacity (MW)",
            dk.kraftverkstype AS "Type",
            ROUND(SUM(p.measured_mw), 1) AS "Actual (MWh)",
            ROUND(SUM(p.expected_mw), 1) AS "Expected (MWh)",
            ROUND(SUM(p.avvik_mw), 1) AS "Deviation (MWh)",
            ROUND(SUM(i.imbalance_cost_eur), 1) AS "Imbalance Cost (EUR)"
        FROM FactProduction p
        JOIN DimKraftverk dk ON p.kraftverk = dk.kraftverk
        JOIN FactImbalance i ON p.timestamp = i.timestamp AND p.kraftverk = i.kraftverk
        GROUP BY p.kraftverk, dk.region, dk.effekt_mw, dk.kraftverkstype
        ORDER BY p.kraftverk
    """
    df_summary = con.execute(plant_summary_query).fetchdf()
    
    # Detailed anomalies (combining physics & ML)
    anomalies_query = """
        SELECT 
            p.timestamp AS "Timestamp",
            p.kraftverk AS "Plant",
            p.measured_mw AS "Measured (MW)",
            p.expected_mw AS "Expected (MW)",
            p.avvik_mw AS "Deviation (MW)",
            p.sensor_status AS "Sensor Status",
            ROUND(a.anomaly_score, 3) AS "ML Anomaly Score",
            a.classification AS "ML Classification",
            REPLACE(a.top_driver, '_', ' ') AS "Main Driver"
        FROM FactProduction p
        LEFT JOIN FactAnomaly a ON p.timestamp = a.timestamp AND p.kraftverk = a.kraftverk
        WHERE ABS(p.avvik_mw) > 2.0 OR a.anomaly_score > 0.80
        ORDER BY p.timestamp DESC, p.kraftverk
    """
    df_anomalies = con.execute(anomalies_query).fetchdf()
    
    # Convert timestamps to string
    df_anomalies['Timestamp'] = df_anomalies['Timestamp'].astype(str)
    
    # 2. Build Excel Workbook
    wb = openpyxl.Workbook()
    # Remove default sheet
    default_sheet = wb.active
    wb.remove(default_sheet)
    
    # Formatting styles (Segoe UI is standard, professional, and clean)
    font_title = Font(name='Segoe UI', size=16, bold=True, color='005AA3') # Skagerak blue
    font_subtitle = Font(name='Segoe UI', size=11, italic=True, color='555555')
    font_section = Font(name='Segoe UI', size=13, bold=True, color='333333')
    font_header = Font(name='Segoe UI', size=11, bold=True, color='333333')
    font_body = Font(name='Segoe UI', size=11, color='333333')
    font_total = Font(name='Segoe UI', size=11, bold=True, color='333333')
    
    fill_header = PatternFill(start_color='F2F2F2', end_color='F2F2F2', fill_type='solid')
    fill_zebra = PatternFill(start_color='FAFAFA', end_color='FAFAFA', fill_type='solid')
    fill_soft_red = PatternFill(start_color='F8D7DA', end_color='F8D7DA', fill_type='solid') # Soft red for critical anomalies
    fill_soft_amber = PatternFill(start_color='FFF3CD', end_color='FFF3CD', fill_type='solid') # Soft amber for moderate/warnings
    
    border_bottom_only = Border(bottom=Side(style='thin', color='DDDDDD'))
    border_total = Border(
        top=Side(style='thin', color='BBBBBB'),
        bottom=Side(style='double', color='333333')
    )
    
    align_left = Alignment(horizontal='left', vertical='center')
    align_right = Alignment(horizontal='right', vertical='center')
    align_center = Alignment(horizontal='center', vertical='center')
    
    # SHEET 1: Overview
    ws_overview = wb.create_sheet(title="Overview")
    ws_overview.views.sheetView[0].showGridLines = True # Keeping gridlines but we remove cell borders in visual tables
    
    # Title Block
    ws_overview.cell(row=2, column=2, value="SKAGERAK KRAFT - BACK OFFICE").font = font_title
    ws_overview.cell(row=3, column=2, value="Production & Imbalance Report (Last 30 Days)").font = font_subtitle
    
    # Section Header
    ws_overview.cell(row=5, column=2, value="Asset Performance Summary").font = font_section
    
    # Summary Table Headers
    cols_summary = list(df_summary.columns)
    for col_idx, col_name in enumerate(cols_summary, start=2):
        cell = ws_overview.cell(row=7, column=col_idx, value=col_name)
        cell.font = font_header
        cell.fill = fill_header
        # Determine alignment based on column type
        if col_idx in [4, 6, 7, 8, 9]: # Numeric columns
            cell.alignment = align_right
        else:
            cell.alignment = align_left
            
    # Summary Table Data
    start_row = 8
    for row_idx, row in df_summary.iterrows():
        current_row = start_row + row_idx
        for col_idx, val in enumerate(row, start=2):
            cell = ws_overview.cell(row=current_row, column=col_idx, value=val)
            cell.font = font_body
            cell.border = border_bottom_only
            
            # Format and align
            if col_idx in [4, 6, 7, 8, 9]: # Numeric columns
                cell.alignment = align_right
                if col_idx == 4: # Capacity
                    cell.number_format = '0.0'
                elif col_idx == 9: # Cost
                    cell.number_format = '#,##0.0'
                else: # MWh
                    cell.number_format = '#,##0.0'
            else:
                cell.alignment = align_left
                
    # Add Total Row
    total_row = start_row + len(df_summary)
    ws_overview.cell(row=total_row, column=2, value="Total").font = font_total
    ws_overview.cell(row=total_row, column=2).border = border_total
    
    # Blank cells for non-summable text columns
    for col_idx in range(3, 6):
        ws_overview.cell(row=total_row, column=col_idx, value="").border = border_total
        
    # Sum formulas for numeric columns
    for col_idx, col_name in enumerate(cols_summary, start=2):
        if col_idx in [6, 7, 8, 9]: # Actual, Expected, Dev, Cost
            col_letter = get_column_letter(col_idx)
            formula = f"=SUM({col_letter}8:{col_letter}{total_row-1})"
            cell = ws_overview.cell(row=total_row, column=col_idx, value=formula)
            cell.font = font_total
            cell.border = border_total
            cell.alignment = align_right
            if col_idx == 9:
                cell.number_format = '#,##0.0'
            else:
                cell.number_format = '#,##0.0'

    # SHEET 2: Anomalies & Data Quality
    ws_anomalies = wb.create_sheet(title="Critical Deviations")
    ws_anomalies.views.sheetView[0].showGridLines = True
    
    # Title
    ws_anomalies.cell(row=2, column=2, value="Back Office Data Quality & Anomaly Log").font = font_title
    ws_anomalies.cell(row=3, column=2, value="Flags exceeding ±2.0 MW physical deviation or 0.80 ML anomaly score").font = font_subtitle
    
    # Table Headers
    cols_anomalies = list(df_anomalies.columns)
    for col_idx, col_name in enumerate(cols_anomalies, start=2):
        cell = ws_anomalies.cell(row=5, column=col_idx, value=col_name)
        cell.font = font_header
        cell.fill = fill_header
        # Alignment
        if col_idx in [4, 5, 6, 8]: # Numeric: Measured, Expected, Dev, Score
            cell.alignment = align_right
        elif col_idx in [2, 7]: # Timestamp, status
            cell.alignment = align_center
        else:
            cell.alignment = align_left
            
    # Table Data
    start_row = 6
    for row_idx, row in df_anomalies.iterrows():
        current_row = start_row + row_idx
        
        # Determine styling based on anomaly severity
        is_critical = False
        is_warning = False
        
        # Check classification or deviation
        status_val = row['Sensor Status']
        classification_val = row['ML Classification']
        dev_val = row['Deviation (MW)']
        score_val = row['ML Anomaly Score']
        
        if status_val in ['MEASUREMENT_OUT'] or classification_val == 'MEASUREMENT_OUT' or abs(dev_val) > 10.0:
            is_critical = True
        elif status_val != 'OK' or classification_val in ['COMM_DROP', 'SENSOR_DRIFT', 'Anomaly'] or score_val > 0.85:
            is_warning = True
            
        row_fill = None
        if is_critical:
            row_fill = fill_soft_red
        elif is_warning:
            row_fill = fill_soft_amber
        elif row_idx % 2 == 1:
            row_fill = fill_zebra
            
        for col_idx, val in enumerate(row, start=2):
            cell = ws_anomalies.cell(row=current_row, column=col_idx, value=val)
            cell.font = font_body
            cell.border = border_bottom_only
            if row_fill:
                cell.fill = row_fill
                
            # Alignments and Formats
            if col_idx in [4, 5, 6]: # MW columns
                cell.alignment = align_right
                cell.number_format = '0.0'
            elif col_idx == 8: # Anomaly Score
                cell.alignment = align_right
                cell.number_format = '0.000'
            elif col_idx in [2, 7]: # Timestamp, status
                cell.alignment = align_center
            else:
                cell.alignment = align_left

    # Auto-fit columns for both sheets
    for ws in [ws_overview, ws_anomalies]:
        for col in ws.columns:
            # Skip column A (empty spacer)
            if col[0].column == 1:
                ws.column_dimensions[get_column_letter(1)].width = 3
                continue
                
            max_len = 0
            for cell in col:
                # Ignore title cells at row 2 and 3 for length calc to avoid over-stretching
                if cell.row in [2, 3] and cell.value:
                    continue
                if cell.value:
                    max_len = max(max_len, len(str(cell.value)))
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 4, 12)
            
    # Save Workbook
    report_name = 'BackOffice_Report.xlsx'
    wb.save(report_name)
    con.close()
    print(f"Excel report saved successfully to {report_name}.")

if __name__ == '__main__':
    generate_report()
