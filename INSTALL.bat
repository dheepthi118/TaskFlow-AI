@echo off
REM ================================================================
REM  TaskFlow AI — One-time setup script
REM  Prerequisites:
REM    - Python 3.11+ already installed
REM    - Node.js 18 LTS already installed  (nodejs.org or winget)
REM  Run as normal user (no admin needed after Node is installed).
REM ================================================================

echo ============================================
echo  TaskFlow AI — Installation
echo ============================================

REM --- Backend ---
echo.
echo [Backend] Creating Python virtual environment ...
cd /d "%~dp0backend"
python -m venv .venv
echo [Backend] Installing Python dependencies ...
.venv\Scripts\python.exe -m pip install --upgrade pip --quiet
.venv\Scripts\python.exe -m pip install -r requirements.txt --quiet
echo [Backend] Done.

REM --- Frontend ---
echo.
echo [Frontend] Installing Node dependencies ...
cd /d "%~dp0frontend"
npm install
echo [Frontend] Done.

echo.
echo ============================================
echo  Installation complete!
echo  Run START.bat to launch both servers.
echo ============================================
pause
