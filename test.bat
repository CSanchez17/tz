@echo off
rem Runs every test (pytest + Playwright e2e) inside a container, so only Docker is needed. The running app is not touched.
rem Uses docker.exe on PATH if there is one, otherwise Docker Engine in the default WSL distro.
setlocal
cd /d "%~dp0"
set "DOCKER=docker.exe"
where docker.exe >nul 2>&1 || set "DOCKER=wsl.exe -e docker"
%DOCKER% info >nul 2>&1 || (echo Docker is not installed or not running, on Windows or in WSL. & exit /b 1)

echo Building the test image - slow the first time...
%DOCKER% build --network=host -q -f tests.Dockerfile -t traderz-tests . >nul || exit /b 1
%DOCKER% run --rm traderz-tests
if errorlevel 1 (echo. & echo SOME TESTS FAILED, see above & exit /b 1)
echo. & echo ALL TESTS PASSED
