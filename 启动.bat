@echo off
chcp 936 >nul
cd /d "%~dp0"
if exist "KLEE.exe" (
  start "" "KLEE.exe"
) else (
  where pythonw >nul 2>nul
  if errorlevel 1 (
    start "" python app.py
  ) else (
    start "" pythonw app.py
  )
)
