@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe -m pytest tests -v --tb=short --color=no > pytest_output.txt 2>&1
echo EXITCODE=%ERRORLEVEL% >> pytest_output.txt
