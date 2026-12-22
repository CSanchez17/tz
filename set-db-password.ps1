# Gives the Traderz database a new random password, saves it in .env and credentials.txt (both ignored by git)
# and redeploys. Data is kept. The database must be running.
# Run: powershell -ExecutionPolicy Bypass -File set-db-password.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$bytes = New-Object byte[] 24
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$password = -join ($bytes | ForEach-Object { $_.ToString("x2") })

# Same choice as redeploy.bat: docker on PATH, otherwise Docker Engine in WSL
$psql = "compose", "exec", "-T", "db", "psql", "-U", "traderz", "-d", "traderz", "-q", "-v", "ON_ERROR_STOP=1"
$sql = "ALTER USER traderz PASSWORD '$password';"
if (Get-Command docker -ErrorAction SilentlyContinue) { $sql | docker @psql } else { $sql | wsl.exe -e docker @psql }
if ($LASTEXITCODE -ne 0) { throw "The password was not changed. Is the database running?" }

# Compose reads DB_PASSWORD from .env next to docker-compose.yml. Other lines in it are kept.
$envFile = Join-Path $PSScriptRoot ".env"
$lines = @()
if (Test-Path $envFile) { $lines = @(Get-Content $envFile | Where-Object { $_ -notmatch "^DB_PASSWORD=" }) }
[IO.File]::WriteAllText($envFile, (($lines + "DB_PASSWORD=$password") -join "`n") + "`n")

[IO.File]::WriteAllText((Join-Path $PSScriptRoot "credentials.txt"), @"
Traderz logins. Private: do not share or commit this file.

App:       http://localhost:8500 (no login while AUTH_MODE=off)

Database:  PostgreSQL
Host:      localhost, or this PC's IP address from another device
Port:      8502
Database:  traderz
User:      traderz
Password:  $password

API keys, Telegram and mail logins: backend\.env
"@)
Write-Host "New database password saved in credentials.txt."

if ($env:OS -eq "Windows_NT") { & .\redeploy.bat } else { ./redeploy.sh }
