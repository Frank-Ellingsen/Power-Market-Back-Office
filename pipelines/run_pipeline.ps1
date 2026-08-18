param(
    [string]$PythonExe = "python",
    [string]$DuckDbExe = "duckdb",
    [string]$DuckDbFile = "duckdb/skagerak.duckdb",
    [string]$SqlFile = "pipelines/pipeline.sql",
    [string]$GroupId = "",
    [string]$DatasetId = "",
    [string]$Token = ""
)

Write-Host "== 1. Oppretter mapper ==" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path "data/snapshots" | Out-Null

Write-Host "== 2. Kjører Python-jobb for MW-oppdatering ==" -ForegroundColor Cyan
& $PythonExe pipelines/update_skagerak_master.py
if ($LASTEXITCODE -ne 0) {
    Write-Error "Python-script feilet. Avbryter."
    exit 1
}

Write-Host "== 3. Kjører DuckDB-pipeline.sql ==" -ForegroundColor Cyan
# Try running via CLI redirection if available, otherwise recommend python runner
if (Get-Command $DuckDbExe -ErrorAction SilentlyContinue) {
    & $DuckDbExe $DuckDbFile ".read $SqlFile"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "DuckDB-pipeline feilet."
        exit 1
    }
} else {
    Write-Host "DuckDB CLI ikke funnet på PATH. Kjører via python-kobling..." -ForegroundColor Yellow
    & $PythonExe run_pipeline.py
}

# Optional: Refresh Power BI dataset if credentials provided
if ($GroupId -and $DatasetId -and $Token) {
    Write-Host "== 4. Kjører Power BI REST API refresh ==" -ForegroundColor Cyan
    $headers = @{
        Authorization = "Bearer $Token"
        "Content-Type" = "application/json"
    }
    $uri = "https://api.powerbi.com/v1.0/myorg/groups/$GroupId/datasets/$DatasetId/refreshes"
    
    try {
        Invoke-RestMethod -Uri $uri -Headers $headers -Method POST -Body "{}" | Out-Null
        Write-Host "Power BI refresh-forespørsel sendt." -ForegroundColor Green
    } catch {
        Write-Warning "Power BI API refresh feilet: $_"
    }
}

Write-Host "== Ferdig: Master-CSV, DuckDB og snapshots oppdatert! ==" -ForegroundColor Green
