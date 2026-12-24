# Facultatif : genere le rapport chaque jour a 08:00 (le mot de passe est enregistre en clair dans pgpass.conf).
Set-Location -LiteralPath $PSScriptRoot
$sec = Read-Host "Mot de passe PostgreSQL" -AsSecureString
$mdp = (New-Object System.Net.NetworkCredential("", $sec)).Password -replace '\\','\\' -replace ':','\:'
New-Item -ItemType Directory -Force "$env:APPDATA\postgresql" | Out-Null
Add-Content -Path "$env:APPDATA\postgresql\pgpass.conf" -Value "localhost:5432:neosousse:postgres:$mdp" -Encoding ASCII
$py = "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
$action = New-ScheduledTaskAction -Execute $py -Argument "rapport_air.py" -WorkingDirectory $PSScriptRoot
$heure = New-ScheduledTaskTrigger -Daily -At 8am
Register-ScheduledTask -TaskName "Rapport air Sousse" -Action $action -Trigger $heure -Force
