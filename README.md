# Skagerak Kraft — Dataplattform, Back Office & Project Controller Hub

> **Independent portfolio build.** Not commissioned by, affiliated with or endorsed by Skagerak Kraft AS. Figures are for demonstration only. Part of the [data_frank portfolio](https://frank-ellingsen.github.io/datafrank.github.io/).

[![DuckDB](https://img.shields.io/badge/DuckDB-OLAP%20Analytics-FFF000?logo=duckdb&logoColor=black)](https://duckdb.org/)
[![SQLite](https://img.shields.io/badge/SQLite-OLTP%20Datalake-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Scikit-Learn](https://img.shields.io/badge/scikit--learn-Isolation%20Forest-F7931E?logo=scikit-learn&logoColor=white)](https://scikit-learn.org/)
[![Power BI](https://img.shields.io/badge/Power%20BI-PBIP%20%2F%20TMDL-F2C811?logo=powerbi&logoColor=black)](https://powerbi.microsoft.com/)
[![Edward Tufte UI](https://img.shields.io/badge/Design-Tufte%20Data--Ink-005AA3)](#5-presentasjonslag--edward-tufte-prinsipper)
[![GitHub Pages](https://img.shields.io/badge/GitHub-Interactive%20HTML-24292e?logo=github&logoColor=white)](index.html)

En komplett, lokal-først (local-first) hybrid dataplattform og forretningskritisk Back Office-system utviklet for **Skagerak Kraft AS**. Løsningen forener kraftverks-telemetri, NVE API-synkronisering for 52 vannkraftanlegg, maskinlæringsbasert avviksdeteksjon (Isolation Forest), automatisert Earned Value Management (EVM / EAC / ETC) prognostisering for ubalansekostnader, samt rapportering tilpasset CFO, COO, Driftsingeniør og Krafthandlere.

---

## 🌐 Interaktiv GitHub-visning (Live HTML Interaction)

Hele Back Office-grensesnittet er tilgjengelig som en **100% frittstående, interaktiv HTML-applikasjon** uten eksterne serveravhengigheter:

* 🚀 **[Åpne Interaktivt Kontrollpanel (index.html)](index.html)** *(kan åpnes direkte i nettleseren eller publiseres med ett klikk på GitHub Pages)*.
* 📊 **[CFO & Interessent Dashboard (reports/cfo_report.html)](file:///reports/cfo_report.html)**.
* 📥 **[Profesjonell Tufte Excel-rapport (reports/BackOffice_Report_Professional.xlsx)](file:///reports/BackOffice_Report_Professional.xlsx)**.

---

## 1. Systemarkitektur & Dataflyt

```mermaid
flowchart TD
    subgraph KILDER [Eksterne & Fysiske Kilder]
        NVE["NVE REST API\n(Installert Effekt MW)"]
        CSV_M["Master CSV\n(52 Kraftverk)"]
        CSV_P["Produksjonsmålinger\n(Timeoppløsning / SCADA)"]
        SPOT["Nord Pool Spot\n(NO1, NO2, NO5)"]
    end

    subgraph ETL [Orkestrering & Analytisk Motor]
        PY_SYNC["update_skagerak_master.py\n(Navnematching & MW-sync)"]
        DDB["DuckDB Analytisk Motor\n(skagerak.duckdb & backoffice.duckdb)"]
        SQL_TRANS["pipeline.sql & 04_views_ki_features.sql\n(Stjerneskjema, Rullende vinduer)"]
        PARQUET["data/snapshots/*.parquet\n(Daglige tidsserie-snapshots)"]
        ML["run_anomaly_detection.py\n(Isolation Forest & Z-Score drivere)"]
    end

    subgraph STORAGE [Transaksjonell Speiling]
        SQLITE["SQLite Datalake\n(sqlite/skagerak.db & sqlite/backoffice.db)"]
    end

    subgraph OUTPUTS [Rapportering & Brukergrensesnitt]
        WEB_UI["run_web_ui.py / index.html\n(Interaktivt Kontrollpanel & S-Kurve)"]
        EXCEL["BackOffice_Report_Professional.xlsx\n(5-Arks Tufte Kontrollerbok)"]
        PBI["BackOfficeAnalytics.pbip\n(Power BI TMDL Datamodell)"]
        HTML_RPT["cfo_report.html\n(CFO/COO/Ingeniør/Trader Dashboard)"]
    end

    NVE --> PY_SYNC
    CSV_M --> PY_SYNC
    PY_SYNC --> DDB
    CSV_P --> DDB
    SPOT --> DDB
    DDB --> SQL_TRANS
    SQL_TRANS --> PARQUET
    SQL_TRANS --> ML
    ML --> DDB
    DDB --> SQLITE
    DDB --> WEB_UI
    SQLITE --> PBI
    DDB --> EXCEL
    DDB --> HTML_RPT
```

---

## 2. Nøkkelfunksjoner & Spesialistroller

### 📈 1. Project Controlling & EAC/ETC Prognoser (Frank Ellingsen Standard)
* **Earned Value Management (EVM)**: Beregner Planned Value ($PV$), Actual Cost ($AC$), Earned Value ($EV$), Cost Performance Index ($CPI$) og Schedule Performance Index ($SPI$).
* **Fler-scenario EAC-modellering**:
  * **Trend Extrapolation**: $EAC_{trend} = AC + \frac{AC}{t} \times (T - t)$
  * **Optimistisk scenario**: Justert for redusert spotprisvolatilitet ($EAC_{opt} = AC + ETC \times 0.75$).
  * **Stress-test / Pessimistisk scenario**: Ekstrapolerer uventede spikepriser i NO2 ($EAC_{pess} = AC + ETC \times 1.45$).
* **Dynamisk S-Kurve**: Vektfri SVG-generering med **Direct Labeling** etter Edward Tufte-prinsipper (fjerner separate tegnforklaringer og rutenett).

### 🔍 2. Maskinlæring & Avviksdeteksjon (Isolation Forest)
* **Feature Engineering i DuckDB**: Beregner 3-timers og 6-timers rullende gjennomsnitt (`roll_mean_3h`, `roll_mean_6h`), 6-timers volatilitet (`roll_std_6h`), samt delta for tilsig og spotpris.
* **Rotårsaksanalyse**: Z-score avviksanalyse identifiserer toppdriveren bak hvert avvik.
* **Klassifisering & Finansiell Kvantifisering**:
  * `MEASUREMENT_OUT`: Fysisk sensor/målepunkt nede (kritisk).
  * `COMM_DROP`: Kommunikasjonsbortfall mot Statnett/Elhub.
  * `SENSOR_DRIFT`: Kalibreringsavvik i turbin/flowmåler.
  * `UNEXPECTED_DEVIATION`: Uventet volumavvik med direkte finansiell tapsberegning i EUR.

### ⚡ 3. Anleggsregister for 52 Kraftverk (NVE REST API)
* Automatisk innhenting og mapping av installert effekt (MW) for alle 52 vannkraftanlegg fra NVEs åpne API.
* Håndterer komplekse navnevarianter (f.eks. *pumpekraftverk*, *pumping station*, *Uvdal 1 / Uvdal I*).
* Beregner Skagerak Krafts justerte produksjon basert på eierbrøk (`Share_percent`).

### 📊 4. Tufte Data-Ink Designstandard
* **Ingen vertikale rutenett** i tabeller og oversikter.
* **Høyrejusterte tall** med fast bredde (`font-variant-numeric: tabular-nums`) og vertikalt innrettede desimaler.
* **Dempet fargebruk**: Dus rød (`#f8d7da`) og dus ravgul (`#fff3cd`) forbeholdt aksjonskrevende avvik.

---

## 3. Slik kjører du systemet

### A. Kjør Full Master Pipeline (Anbefalt)
Kjører samtlige 4 steg: NVE-oppdatering, DuckDB transformasjon, Parquet snapshots, Isolation Forest ML, SQLite speiling, Tufte Excel og generering av `index.html`:
```bash
python run_pipeline.py --all
```

*Valgfrie delkjøringer:*
```bash
python run_pipeline.py --datalake     # Kun NVE-synkronisering og 52 kraftverk datalake
python run_pipeline.py --backoffice   # Kun Back Office hourly simulation og rapportering
python run_pipeline.py --ml           # Kun Isolation Forest maskinlæringsavvik
```

### B. Start Lokalt Interaktivt Web-Kontrollpanel
Starter Flask-applikasjonen med sanntids EAC-simulator, streaming konsoll og innebygd DuckDB SQL-spørremotor:
```bash
python run_web_ui.py
```
*Åpne deretter [http://127.0.0.1:5000](http://127.0.0.1:5000) i nettleseren.*

### C. Åpne Standalone GitHub Interactive App
Dobbeltklikk på `index.html` eller åpne filen i en valgfri nettleser for å utføre spørringer, filtrere de 52 kraftverkene, simulere S-kurver og inspisere feilloggene.

### D. Kjøring via PowerShell
```powershell
.\pipelines\run_pipeline.ps1
```

---

## 4. Prosjektstruktur

```
Power Market BO/
│
├── index.html                               # 🌐 Frittstående interaktiv GitHub Pages web-app
├── run_pipeline.py                          # 🚀 Hovedorkestrator (Master Pipeline: Datalake + ML + Reports)
├── run_back_office_team.py                  # 👔 Multi-spesialist Back Office orkestrator & S-Kurve
├── run_web_ui.py                            # 💻 Lokalt web-kontrollpanel med sanntids SQL-studio
│
├── pipelines/                               # Pipeline- og ETL-skript
│   ├── update_skagerak_master.py            # Henter live MW-kapasiteter fra NVE API
│   ├── pipeline.sql                         # DuckDB DDL, stjerneskjema og materialiserte views
│   ├── update_sqlite_datalake.py            # Synkroniserer skagerak.db SQLite
│   ├── run_anomaly_detection.py             # Isolation Forest ML-modell med økonomisk tapsestimat
│   ├── generate_github_ui.py                # Generator for frittstående index.html
│   ├── generate_html_report.py              # Standalone Tufte HTML-rapportør
│   ├── generate_mock_data.py                # Bootstrapping for SCADA-tidsserier
│   └── run_pipeline.ps1                     # PowerShell-orkestrering
│
├── reports/                                 # Genererte rapporter for interessenter
│   ├── index.html                           # Kopi av interaktiv web-app
│   ├── cfo_report.html                      # CSS-tabbet dashboard (CFO, COO, Ingeniør, Trader, Controller)
│   ├── BackOffice_Report.html               # Tverrfaglig HTML avviksrapport
│   └── BackOffice_Report_Professional.xlsx  # 5-arks Tufte Excel-arbeidsbok med S-Kurve og formler
│
├── data/                                    # Kildedata og snapshots
│   ├── skagerak_master_updated.csv          # NVE-oppdatert kraftverksregister (52 anlegg)
│   ├── skagerak_production.csv              # Årlig/månedlig produksjonshistorikk (Scenarioer)
│   ├── production_day*.csv                  # Daglige SCADA-tidsserier (30 dager x 3 kraftverk)
│   ├── imbalance.csv                        # Ubalanse- og avregningsdata mot Nord Pool
│   └── snapshots/                           # Daterte Parquet-snapshots (dim_plant, fact_production)
│
├── duckdb/                                  # Analytiske DuckDB-databaser (OLAP)
│   ├── skagerak.duckdb                      # 52 kraftverk, stjerneskjema og materialiserte views
│   ├── backoffice.duckdb                    # Timeoppløste tidsserier, ML-features og FactAnomaly
│   └── sql/                                 # SQL DDL og analyse-views
│
├── sqlite/                                  # Relasjonelle SQLite-databaser (OLTP / Power BI)
│   ├── skagerak.db                          # Lookup-database for 52 kraftverk
│   └── backoffice.db                        # Avregningsdatabase koblet mot Power BI
│
├── BackOfficeAnalytics.pbip                 # 📊 Power BI Project
├── BackOfficeAnalytics.SemanticModel/       # TMDL-definisjoner for Power BI tabeller & DAX
│   └── definition/tables/
│       ├── DimDate.tmdl                     # Tidsserie-dimensjon
│       ├── DimKraftverk.tmdl                # Anleggsdimensjon
│       ├── DimFeiltype.tmdl                 # Feiltypekatalog
│       ├── FactProduction.tmdl              # SCADA-faktatabell
│       ├── FactImbalance.tmdl               # Ubalansefakta med DAX-mål
│       └── FactAnomaly.tmdl                 # Maskinlæringsavvik med aksjonsplan
│
├── docs/                                    # Brukerdokumentasjon og notater
│   ├── User Guide Manual.md                 # Praktisk brukermanual for SQL og drift
│   ├── prosessflyt.md                       # Datalake prosessbeskrivelse
│   └── summary_advance.md                   # Avansert controller-gjennomgang
│
└── README.md                                # Prosjektdokumentasjon (denne filen)
```

---

## 5. SQL Spørringer for Project Controlling

### A. Ubalansekostnad og Capture Price per Kraftverk
```sql
SELECT 
    p.kraftverk,
    dk.region,
    ROUND(SUM(p.measured_mw), 1) AS actual_mwh,
    ROUND(SUM(p.measured_mw * (p.spotprice_nok_mwh / 11.20)), 1) AS revenue_eur,
    ROUND(SUM(p.measured_mw * (p.spotprice_nok_mwh / 11.20)) / NULLIF(SUM(p.measured_mw), 0), 2) AS capture_price_eur,
    ROUND(SUM(i.imbalance_cost_eur), 1) AS imbalance_cost_eur,
    ROUND(SUM(ABS(p.measured_mw - p.expected_mw) * (p.spotprice_nok_mwh / 11.20)), 1) AS revenue_at_risk_eur
FROM FactProduction p
JOIN DimKraftverk dk ON p.kraftverk = dk.kraftverk
JOIN FactImbalance i ON p.timestamp = i.timestamp AND p.kraftverk = i.kraftverk
GROUP BY p.kraftverk, dk.region
ORDER BY imbalance_cost_eur DESC;
```

### B. Finn Kritiske Maskinlæringsavvik med Anbefalt Tiltak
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

---

## 6. Teknisk Vedlikehold & Power BI Sky-Refresh

Dersom du ønsker automatisert publisering til Power BI Service via REST API, kan du kalle orkestratoren med Azure AD Service Principal eller Personal Access Token (PAT):

```powershell
.\pipelines\run_pipeline.ps1 -GroupId "<powerbi-workspace-id>" -DatasetId "<dataset-id>" -Token "<bearer-token>"
```

Systemet verifiserer automatisk dataintegritet mellom DuckDB og SQLite, eksporterer snapshots til `data/snapshots/*.parquet`, og genererer oppdaterte rapporter for alle interessenter.
