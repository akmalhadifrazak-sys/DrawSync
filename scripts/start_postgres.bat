@echo off
REM ============================================================
REM  DrawSync — PostgreSQL Startup Script
REM  Run this before starting the FastAPI backend.
REM  Requires: PostgreSQL 17 portable at pg17_extract\pgsql\bin
REM ============================================================

set PG_BIN=C:\xampp\htdocs\DrawSync\pg17_extract\pgsql\bin
set PG_DATA=C:\Program Files\PostgreSQL\17\data

echo Starting PostgreSQL 17...

REM Check if PostgreSQL is already running
tasklist /FI "IMAGENAME eq postgres.exe" 2>NUL | find /I "postgres.exe" >NUL
if %ERRORLEVEL%==0 (
    echo PostgreSQL is already running.
    exit /b 0
)

REM Start PostgreSQL
"%PG_BIN%\pg_ctl.exe" start -D "%PG_DATA%" -l "%PG_DATA%\log\startup.log" -w

if %ERRORLEVEL%==0 (
    echo PostgreSQL started successfully.
) else (
    echo ERROR: Failed to start PostgreSQL. Check log at %PG_DATA%\log\startup.log
    exit /b 1
)
