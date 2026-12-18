@echo off
rem Rebuilds and redeploys the Traderz stack (PostgreSQL + app). Data in the pgdata volume is kept.
setlocal
cd /d "%~dp0"

where docker >nul 2>&1 || (echo Docker is not installed or not on PATH. & exit /b 1)
docker info >nul 2>&1 || (echo Docker is not running. Start Docker Desktop and retry. & exit /b 1)
if not exist backend\.env echo Note: backend\.env not found, starting with defaults.

echo Building and starting the stack...
docker compose up -d --build --remove-orphans --wait
if errorlevel 1 (
  echo Deploy failed. Recent app logs:
  docker compose logs --tail 50 app
  exit /b 1
)

docker image prune -f >nul
docker compose ps
if "%APP_PORT%"=="" (set "PORT=8500") else (set "PORT=%APP_PORT%")
echo.
echo Traderz is up: http://localhost:%PORT%
endlocal
