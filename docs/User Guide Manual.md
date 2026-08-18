# Brukermanual - Skagerak Kraft Back Office & Datalake System

Denne manualen gir en praktisk innføring i hvordan du drifter, kjører og henter ut data fra Back Office- og Datalake-systemene.

---

## 1. Slik kjører du datalinjen (ETL-Pipeline)

Datalinjen gjør følgende:
1. Henter oppdaterte MW-kapasiteter fra NVE API-et for 52 kraftverk.
2. Kjører DuckDB-pipeline for å materialisere views, aggregere tall og lagre Parquet-snapshots.
3. Utfører feature engineering og trener **Isolation Forest ML-modellen** for avviksdeteksjon.
4. Synkroniserer transaksjons- og avregningstabellene over til SQLite (`sqlite/skagerak.db` og `sqlite/backoffice.db`).
5. Kjører multi-spesialist Back Office-arbeidsflyten (EAC/ETC prognostisering, S-Kurve, Tufte Excel og HTML-rapportering).
6. Bygger det frittstående interaktive GitHub-brukergrensesnittet (`index.html`).

### A. Kjøring via Python (Hovedorkestrator)
Kjør full master-pipeline fra terminalen i prosjektmappen:
```bash
python run_pipeline.py --all
```

*Spesifikke delkjøringer:*
```bash
python run_pipeline.py --datalake     # Kun NVE-synkronisering og datalake
python run_pipeline.py --backoffice   # Kun Back Office hourly simulation og rapportering
python run_pipeline.py --ml           # Kun ML Isolation Forest avviksdeteksjon
```

### B. Kjøring av Lokalt Web-Kontrollpanel
For sanntids simulering av EAC/ETC, direkte SQL-spørringer mot DuckDB og orkestrering:
```bash
python run_web_ui.py
```
Åpne `http://127.0.0.1:5000` i nettleseren.

### C. Frittstående GitHub Interactive UI
Dobbeltklikk på `index.html` eller åpne filen i en valgfri nettleser for full interaktivitet uten backend-avhengigheter.

### D. Kjøring via PowerShell
```powershell
.\pipelines\run_pipeline.ps1
```
*Med Power BI Service PAT-refresh:*
```powershell
.\pipelines\run_pipeline.ps1 -GroupId "<workspace-id>" -DatasetId "<dataset-id>" -Token "<PAT-token>"
```

### E. Kjøring via VS Code Tasks
Trykk `Ctrl+Shift+B` (eller `Cmd+Shift+B` på Mac) og velg **Run Pipeline** for å kjøre orkestratoren direkte i editoren.

---

## 2. Databasetilkobling & Plassering

Systemet kjører i en hybridmodell:
* **DuckDB** (`duckdb/skagerak.duckdb` & `duckdb/backoffice.duckdb`): Brukes for tyngre analytiske spørringer, rullende tidsvinduer, maskinlæring (Isolation Forest) og Parquet-eksport.
* **SQLite** (`sqlite/skagerak.db` & `sqlite/backoffice.db`): Brukes for transaksjoner, enkle oppslag og standard tilkoblinger mot Excel Power Query og Power BI.

### Tilkoblingsstrenger (Connection Strings)
* **DuckDB**:
  * Python: `duckdb.connect('duckdb/skagerak.duckdb')` eller `duckdb.connect('duckdb/backoffice.duckdb')`
  * CLI: `duckdb duckdb/skagerak.duckdb`
* **SQLite**:
  * Python: `sqlite3.connect('sqlite/skagerak.db')` eller `sqlite3.connect('sqlite/backoffice.db')`
  * Excel Power Query: Bruk standard **SQLite/ODBC-driver** og pek på den absolutte banen til `sqlite/backoffice.db`.

---

## 3. Nyttige SQL-spørringer for Rapportering

### A. Hent ut total produksjon og eierandel per prisområde (Scenarioanalyse)
*Kan kjøres i både DuckDB og SQLite:*
```sql
SELECT 
    p.PriceArea,
    pa.RegionName,
    pr.Scenario,
    ROUND(SUM(pr.GWh), 1) AS Brutto_GWh,
    ROUND(SUM(pr.GWh * (p.Share_percent / 100.0)), 1) AS Justert_GWh,
    ROUND(SUM(p.MW), 1) AS Total_Kapasitet_MW
FROM FactProduction pr
JOIN DimPlant p ON pr.PlantId = p.PlantId
JOIN DimPriceArea pa ON p.PriceArea = pa.PriceArea
GROUP BY p.PriceArea, pa.RegionName, pr.Scenario
ORDER BY p.PriceArea, pr.Scenario;
```

### B. Finn kritiske avvik flagget av maskinlæringsmodellen med tapsestimat
```sql
SELECT 
    a.timestamp,
    a.kraftverk,
    p.measured_mw,
    p.expected_mw,
    p.avvik_mw,
    a.anomaly_score,
    a.classification,
    a.top_driver,
    a.financial_impact_eur,
    a.recommended_action
FROM FactAnomaly a
JOIN FactProduction p ON a.timestamp = p.timestamp AND a.kraftverk = p.kraftverk
WHERE a.classification != 'NORMAL'
ORDER BY a.financial_impact_eur DESC
LIMIT 10;
```

### C. Beregn ubalansekostnader og capture price per kraftverk
```sql
SELECT 
    p.kraftverk,
    k.region,
    COUNT(i.timestamp) AS Avregningstimer,
    ROUND(SUM(p.measured_mw * (p.spotprice_nok_mwh / 11.20)) / NULLIF(SUM(p.measured_mw), 0), 2) AS Capture_Price_EUR,
    ROUND(SUM(i.imbalance_mwh), 1) AS Ubalanse_MWh,
    ROUND(SUM(i.imbalance_cost_eur), 1) AS Ubalansekostnad_EUR
FROM FactProduction p
JOIN DimKraftverk k ON p.kraftverk = k.kraftverk
JOIN FactImbalance i ON p.timestamp = i.timestamp AND p.kraftverk = i.kraftverk
GROUP BY p.kraftverk, k.region
ORDER BY Ubalansekostnad_EUR DESC;
```

---

## 4. Presentasjonslag & UI-Prinsipper (Edward Tufte)

Rapportene følger strenge prinsipper for **Data-Ink Ratio**:
1. **Bortfall av unødvendig blekk**: Vertikale rutenett (gridlines) og tunge rammer er fjernet fra tabellene i Excel ([`BackOffice_Report_Professional.xlsx`](file:///reports/BackOffice_Report_Professional.xlsx)) og HTML-rapportene.
2. **Justering**: Tekstkolonner er venstrejustert, tallkolonner er høyrejustert, og desimaler er vertikalt innrettet.
3. **Fargebruk**: Rapportene bruker en dempet palett (grå og mørk blå). Kraftige farger (dus rød og dus gul) er reservert for faktiske avvik som krever Back Office-aksjon.
4. **Direkte merking (Direct Labeling)**: S-Kurven benytter direkte linjeannotasjoner fremfor separate fargebokser.

---

## 5. Vedlikehold & Backup
Datalinjen lagrer automatisk en daglig snapshot-historikk i `data/snapshots/` som Parquet-filer. Pek Power BI eller dbt mot disse filene dersom du ønsker å gjøre historiske trendanalyser på kapasitetsendringer (MW) eller eierandeler over tid.
