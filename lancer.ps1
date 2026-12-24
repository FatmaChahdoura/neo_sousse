# Installe, cree la base "neosousse" si besoin, charge les mesures et ouvre l'application.
Set-Location -LiteralPath $PSScriptRoot
$py = "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
if (-not (Test-Path $py)) { Write-Host "Python 3.11 introuvable : $py"; exit 1 }
$pg = Get-ChildItem "C:\Program Files\PostgreSQL" | Sort-Object { [int]$_.Name } | Select-Object -Last 1
$bin = Join-Path $pg.FullName "bin"
$sec = Read-Host "Mot de passe PostgreSQL (utilisateur postgres)" -AsSecureString
$env:PGPASSWORD = (New-Object System.Net.NetworkCredential("", $sec)).Password
$env:PGCLIENTENCODING = "UTF8"
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue

$existe = & "$bin\psql.exe" -U postgres -h localhost -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='neosousse'"
if ($LASTEXITCODE -ne 0) { Write-Host "Connexion refusee : verifiez le mot de passe."; exit 1 }
if ($existe -ne "1") { & "$bin\createdb.exe" -U postgres -h localhost -E UTF8 -T template0 neosousse }

$tables = & "$bin\psql.exe" -U postgres -h localhost -d neosousse -tAc "SELECT to_regclass('public.v_a_inspecter') IS NOT NULL"
if ($tables -ne "t") {
  foreach ($f in "sql\01_schema.sql", "sql\02_donnees.sql", "sql\03_vues.sql") {
    & "$bin\psql.exe" -U postgres -h localhost -d neosousse -v ON_ERROR_STOP=1 -q -f $f
    if ($LASTEXITCODE -ne 0) { Write-Host "Erreur dans $f"; exit 1 }
  }
}
& "$bin\psql.exe" -U postgres -h localhost -d neosousse -v ON_ERROR_STOP=1 -q -f "sql\04_inscription.sql"
& $py -m pip install -q "streamlit>=1.50" pandas numpy pydeck plotly sqlalchemy "psycopg[binary]" folium streamlit-folium streamlit-js-eval
& $py etl.py
& $py rapport_air.py
& $py -m streamlit run app.py
