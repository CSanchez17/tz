@echo off
rem Rebuilds and redeploys the Traderz stack (PostgreSQL + app). Data in the pgdata volume is kept.
rem Uses docker.exe on PATH if there is one, otherwise Docker Engine in the default WSL distro.
setlocal
cd /d "%~dp0"

rem No provenance manifest, so unchanged code gives the same image ID. WSLENV passes it on to WSL.
set "BUILDX_NO_DEFAULT_ATTESTATIONS=1"
set "WSLENV=BUILDX_NO_DEFAULT_ATTESTATIONS:APP_PORT:DB_PORT:%WSLENV%"
set "DOCKER=docker.exe"
where docker.exe >nul 2>&1 || set "DOCKER=wsl.exe -e docker"
%DOCKER% info >nul 2>&1 || (echo Docker is not installed or not running, on Windows or in WSL. & exit /b 1)
if not exist backend\.env echo Note: backend\.env not found, starting with defaults.

echo Building and starting the stack...
%DOCKER% compose up -d --build --remove-orphans --wait
if errorlevel 1 (
  echo Deploy failed. Recent app logs:
  %DOCKER% compose logs --tail 50 app
  exit /b 1
)

rem Compose can keep the old app container after a rebuild (seen with Docker Engine's containerd image store), so check.
for /f "delims=" %%i in ('%DOCKER% image inspect -f "{{.Id}}" traderz:latest') do set "NEWIMG=%%i"
for /f "delims=" %%c in ('%DOCKER% compose ps -q app') do for /f "delims=" %%i in ('%DOCKER% inspect -f "{{.Image}}" %%c') do set "RUNIMG=%%i"
if not "%RUNIMG%"=="%NEWIMG%" (
  echo App container runs an older image, recreating it...
  %DOCKER% compose up -d --no-deps --force-recreate --wait app
)

%DOCKER% image prune -f >nul
%DOCKER% compose ps
if "%APP_PORT%"=="" (set "PORT=8500") else (set "PORT=%APP_PORT%")
echo.
echo Traderz is up: http://localhost:%PORT%
endlocal
