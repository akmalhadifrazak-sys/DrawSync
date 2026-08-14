@echo off
setlocal enabledelayedexpansion
REM ============================================================
REM  DrawSync — Full Backend Startup Script
REM  Starts PostgreSQL + FastAPI backend in one command.
REM  (CAD Forge AI uses OpenCode Go cloud API — no local LLM needed)
REM  Usage: Double-click or run from terminal.
REM ============================================================

set ROOT=C:\xampp\htdocs\DrawSync
set PG_BIN=%ROOT%\pg17_extract\pgsql\bin
set PG_DATA=C:\Program Files\PostgreSQL\17\data

echo ============================================
echo  DrawSync Backend Startup
echo ============================================
echo.

REM --- 1. Start PostgreSQL ---
echo.
echo [1/2] Starting PostgreSQL 17...
tasklist /FI "IMAGENAME eq postgres.exe" 2>NUL | find /I "postgres.exe" >NUL
if !ERRORLEVEL!==0 (
    echo   PostgreSQL is already running.
) else (
    "%PG_BIN%\pg_ctl.exe" start -D "%PG_DATA%" -l "%PG_DATA%\log\startup.log" -w
    if !ERRORLEVEL!==0 (
        echo   PostgreSQL started.
    ) else (
        echo   WARNING: PostgreSQL may not have started cleanly. Continuing anyway...
    )
)

REM --- 2. Start FastAPI Backend ---
echo.
echo [2/2] Starting FastAPI backend on port 8100...

REM Check if port 8100 is already in use
netstat -ano | find ":8100" | find "LISTENING" >NUL
if !ERRORLEVEL!==0 (
    echo   Port 8100 is already in use — killing existing process...
    for /f "tokens=5" %%a in ('netstat -ano ^| find ":8100" ^| find "LISTENING"') do (
        taskkill /PID %%a /F >NUL 2>NUL
    )
    timeout /t 2 /nobreak >NUL
)

cd /d %ROOT%
call venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8100
