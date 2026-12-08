@echo off
REM ================================================================
REM  TaskFlow AI — Start script
REM  Run this from the project root: TaskFlow-AI\
REM ================================================================

REM ----------- Backend -----------
echo [1/2] Starting backend on http://localhost:8000 ...
start "TaskFlow-AI Backend" cmd /k "cd /d %~dp0backend && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"

REM ----------- Frontend -----------
echo [2/2] Starting frontend on http://localhost:5173 ...
REM Requires Node.js and "npm install" to have been run once in frontend/
start "TaskFlow-AI Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"

echo.
echo Both servers starting in separate windows.
echo Backend:  http://localhost:8000  (API docs: http://localhost:8000/docs)
echo Frontend: http://localhost:5173
echo.
echo Demo credentials: demo@taskflow.ai / Demo1234!
pause
