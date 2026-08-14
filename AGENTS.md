# DrawSync — Project Guide

## Startup

### Quick Start
Double-click `start_backend.bat` in the project root. This starts:
1. PostgreSQL 17 (portable, at `pg17_extract\pgsql\bin`)
2. FastAPI backend on port 8100

### Manual Start
```bat
REM 1. Start PostgreSQL
scripts\start_postgres.bat

REM 2. Start backend
venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8100
```

### Frontend (Laravel)
```bat
cd DrawSyncUI-Laravel
php artisan serve   REM port 8000
npm run dev         REM Vite hot reload (optional)
```

## Architecture

| Component | Port | Description |
|---|---|---|
| Laravel (PHP) | 8000 | Frontend UI, Blade templates, Alpine.js |
| FastAPI (Python) | 8100 | Backend API, DMS, CAD conversion |
| PostgreSQL | 5432 | DMS database (drawsync_dms) |

## Key Paths

- **PostgreSQL binaries**: `pg17_extract\pgsql\bin\` (portable, no Windows service)
- **PostgreSQL data**: `C:\Program Files\PostgreSQL\17\data\`
- **eDrawings converter**: `tools\edrawings\edraw_convert.exe`
- **CAD previews cache**: `storage\previews\`
- **Uploaded files**: `storage\files\`
- **Environment**: `.env` (DB URL, eDrawings path, LLM keys)

## CAD Conversion

- **eDrawings** (primary): Converts CATPart, CATProduct, SolidWorks, Inventor, NX → STL
  - Uses COM/ActiveX API (headless), serialized with a lock to prevent concurrent crashes
  - Assemblies: copies all referenced parts into a temp dir with proper names, then converts
  - Known limitation: headless export may miss some parts that the eDrawings GUI shows
- **FreeCAD** (secondary): Converts STEP, IGES, FCStd → STL
- **Assembly splitting**: Merged STL is split into individual parts by connected components
  with sharp-edge detection. Part names matched by triangle count to individual CATPart exports.

## Database

PostgreSQL 17 is run as a **portable** installation (no Windows service).
If the backend shows "DMS disabled: connection refused", PostgreSQL needs to be started:
```bat
pg17_extract\pgsql\bin\pg_ctl.exe start -D "C:\Program Files\PostgreSQL\17\data"
```

To register it as a Windows service (auto-start on boot, requires admin):
```bat
pg17_extract\pgsql\bin\pg_ctl.exe register -N "PostgreSQL17" -D "C:\Program Files\PostgreSQL\17\data"
sc start PostgreSQL17
```

## Build Commands

```bat
REM Frontend build (Vite)
cd DrawSyncUI-Laravel
npm run build

REM Clear Laravel caches
php artisan view:clear
php artisan config:clear
```
