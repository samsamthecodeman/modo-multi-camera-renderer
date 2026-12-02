@echo off
cd /d "%~dp0"
if exist "dist\Multi-Camera Render.exe" (
    start "" "dist\Multi-Camera Render.exe"
) else (
    start "" pythonw "%~dp0standalone\app.pyw"
)
