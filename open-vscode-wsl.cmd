@echo off
rem Opens this repo in VS Code connected to WSL (Ubuntu), so terminals, git, docker and extensions run in Linux.
rem Needs the "WSL" extension (ms-vscode-remote.remote-wsl). Optional first argument: another distro name.
setlocal
set "DISTRO=%~1"
if "%DISTRO%"=="" set "DISTRO=Ubuntu"
for /f "delims=" %%p in ('wsl.exe -d %DISTRO% -e wslpath -a "%~dp0."') do set "WSLDIR=%%p"
if "%WSLDIR%"=="" (echo Could not reach WSL distro %DISTRO%. & exit /b 1)
code --remote wsl+%DISTRO% "%WSLDIR%"
endlocal
