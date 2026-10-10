@echo off
rem Rebuilds dist\CraftKit\CraftKit.exe. Close CraftKit first: a running .exe can't be replaced.
cd /d "%~dp0"
python tools\build_exe.py
echo.
if errorlevel 1 (echo The build failed. The lines above say why.) else (echo Done: dist\CraftKit\CraftKit.exe)
pause
