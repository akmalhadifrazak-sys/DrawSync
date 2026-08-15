# DrawSync — System Description & Handover Guide

> **Repository:** https://github.com/akmalhadifrazak-sys/DrawSync
> **Author:** Akmal Hadif Razak
> **Date:** August 2026

---

## 1. What is DrawSync?

DrawSync is an **Industry 4.0 Engineering Portal** — a web-based platform that combines a Document Management System (DMS) for engineering drawings with an AI-powered CAD code generation tool. It allows engineers to:

- Browse, search, and manage 3D CAD files across all projects from a single dashboard
- Generate 3D CAD parts from natural language descriptions using AI (text + image input)
- View 3D CAD files in an in-browser viewer (STL, STEP, GLB, CATPart, SolidWorks, Inventor, NX, etc.)
- Manage engineering projects with a Kanban-style pipeline tracker
- Store and version engineering documents with revision control, metadata, and BOM management
- Convert proprietary CAD formats (CATPart, CATProduct, SolidWorks, Inventor, NX) to STL/STEP
- Extract structured data from engineering drawing PDFs using AI-OCR

---

## 2. System Architecture

```
Browser (Client)
    │
    ├── Laravel 12 (PHP 8.2) ──── Blade templates + Alpine.js + Tailwind CSS
    │   Port: 8000               Single-page app, all modules loaded in one view
    │
    ├── FastAPI Backend (Python) ─ REST API, 60+ endpoints
    │   Port: 8100               AI orchestration, CAD conversion, DMS logic
    │
    └── PostgreSQL 17 + pgvector ─ Database: drawsync_dms
        Port: 5432               15+ tables for documents, projects, parts, users
```

### Three-Tier Architecture

| Component | Port | Technology | Role |
|---|---|---|---|
| **Frontend** | 8000 | Laravel 12, Blade, Alpine.js 3.x, Tailwind CSS 4, Three.js | UI rendering, SPA-like client-side interactivity |
| **Backend API** | 8100 | FastAPI, Uvicorn, Python 3.10+ | REST API, business logic, AI orchestration, CAD conversion |
| **Database** | 5432 | PostgreSQL 17 + pgvector | Persistent storage for DMS, auth, file metadata |

### External Dependencies

| Service | Purpose | Required? |
|---|---|---|
| **OpenCode Go API** | Cloud LLM for AI CAD code generation (Qwen 3.7 Plus, Kimi, etc.) | Yes — for CAD Forge feature |
| **eDrawings** (Dassault Systèmes) | Convert proprietary CAD formats to STL via COM/ActiveX | Optional — for CATPart/SolidWorks/Inventor/NX conversion |
| **FreeCAD 1.1+** | Convert STEP/IGES/FCStd to STL; FCStd export | Optional — for STEP/IGES rendering and conversion |
| **OpenRouter API** | Vision LLM for AI-OCR of engineering drawings | Optional — for OCR feature only |

---

## 3. Technology Stack

### Backend (Python)

| Package | Purpose |
|---|---|
| fastapi + uvicorn | Web framework / ASGI server |
| httpx | HTTP client for LLM API calls |
| sqlalchemy + psycopg2 | ORM and PostgreSQL driver |
| pgvector | Vector similarity search (AI embeddings) |
| build123d 0.8.0 | Programmatic CAD generation |
| pymupdf | PDF text extraction (OCR) |
| trimesh | 3D mesh loading / geometry inspection |
| numpy + scipy | Numerical operations, STL simplification |
| Pillow | Thumbnail rendering (software rasterization) |
| python-jose + bcrypt | JWT authentication |

### Frontend (PHP / JS)

| Package | Purpose |
|---|---|
| Laravel 12 | PHP framework serving Blade views |
| Alpine.js 3.x | Reactive client-side state management |
| Tailwind CSS 4 | Utility-first CSS framework |
| Three.js 0.160 | 3D rendering in browser (CAD viewer) |
| Vite 7 | Build tool / dev server |
| Font Awesome | Icons |
| three-cad-viewer | ESM CAD viewer library (STL/STEP/GLB) |

---

## 4. Frontend Modules

The frontend is a single-page application. All modules are loaded in one page and toggled via Alpine.js `currentModule` state.

| Module | ID | Description |
|---|---|---|
| **Dashboard** | `dashboard` | Browse all 3D CAD files across projects with search, file type filter, thumbnails, and click-to-open in CAD Viewer. Sandbox project files are hidden. |
| **Workspace** | `customers` | Customer management, project workspace, document management with upload, revision control, metadata, attachments, and document linking. |
| **Project Tracker** | `projects` | Kanban-style project pipeline with stages (Lead → Quotation → Design → Production → Delivery). Project CRUD with customer linking and status tracking. |
| **CAD Forge (AI)** | `cadforge` | AI-powered chatbot interface for generating 3D CAD parts from natural language. Supports text + image input, multi-turn conversation, model selection, and auto-execution of generated build123d code. Outputs STEP/STL files viewable in 3D. |
| **CAD Viewer** | `cadviewer` | 3D CAD file viewer with measurement tools, clipping planes, explode view for assemblies, wireframe toggle, bounding box, and model tree. Supports STL, STEP, GLB, OBJ, PLY, and converted proprietary formats. |

### Frontend File Structure

```
DrawSyncUI-Laravel/resources/
├── js/
│   ├── drawsync.js              ← Main Alpine.js entry (combines all module mixins)
│   ├── shared/constants.js      ← API_BASE, unit conversion helpers
│   └── modules/
│       ├── dashboard.js         ← CAD file browser mixin
│       ├── workspace.js         ← Customer/document management mixin
│       ├── projects.js          ← Project Kanban mixin
│       ├── cad-forge.js         ← AI CAD generation chat mixin
│       ├── cad-viewer.js        ← 3D viewer document loader mixin
│       └── three-cad-viewer.js  ← Three.js rendering engine
├── views/
│   ├── app.blade.php            ← Root HTML (loads all modules + scripts)
│   ├── components/
│   │   ├── sidebar.blade.php    ← Navigation sidebar
│   │   └── header.blade.php     ← Top bar with global search
│   └── modules/
│       ├── dashboard.blade.php
│       ├── workspace.blade.php
│       ├── projects.blade.php
│       ├── cad-forge.blade.php
│       ├── cad-viewer.blade.php
│       ├── cad-viewer-pane.blade.php
│       └── cad-viewer-overlays.blade.php
```

---

## 5. Backend Services

### `app/main.py` (3373 lines, 60+ endpoints)
Main FastAPI application. Handles CORS, static file serving, and optional service initialization (DMS, Auth, OCR). All endpoints are defined here.

### `app/services/cloud_generator.py` (815 lines)
AI CAD code generation using OpenCode Go API. Sends natural language + optional images to LLM (Qwen 3.7 Plus, Kimi, etc.) to generate build123d Python code. Includes:
- System prompt with build123d 0.8.0 API reference and compatibility notes
- 3-stage retry logic with fallback to default model on timeout
- Conversation mode (AI can ask clarifying questions before generating code)

### `app/services/cad_agent.py` (407 lines)
AI agent orchestrator. Manages the generate → execute → validate → retry loop (up to 5 attempts). Inspects exported geometry via trimesh for volume and bounding box info.

### `app/services/freecad_runner.py` (130 lines)
Script executor. Writes build123d scripts to temp files, appends STEP/STL export code, and executes them via subprocess with 5-minute timeout.

### `app/services/dms_store.py` (1700+ lines)
Document Management System core. SQLAlchemy ORM models, file blob storage with SHA-256 deduplication, eDrawings COM conversion, FreeCAD STEP/IGES/FCStd to STL conversion, assembly splitting by connected components, and thumbnail generation helpers.

### `app/services/cad_thumbnail.py` (445 lines)
Generates 2D PNG thumbnails from 3D CAD files using trimesh + PIL with Lambert shading. No GPU/OpenGL required.

### `app/services/ocr_service.py` (282 lines)
AI-OCR for engineering drawing PDFs. Extracts structured fields (part_number, item_name, material, sheet_thickness, customer_name, drawing_date) using PyMuPDF + OpenRouter vision LLM.

### `app/services/auth_service.py` (56 lines)
JWT authentication with bcrypt password hashing and FastAPI dependency injection.

### `app/services/stl_simplify.py` (137 lines)
Reduces high-poly STL files to convex hull using numpy + scipy for faster web rendering.

---

## 6. API Endpoint Reference

### CAD Generation

| Method | Path | Description |
|---|---|---|
| `GET` | `/cad/models` | Fetch available AI models from OpenCode Go |
| `POST` | `/cad/generate-ai` | AI agent: text + images → build123d code → execute → STEP/STL |
| `POST` | `/cad/save-macro` | Save a generated macro to disk |
| `POST` | `/cad/convert` | Convert DMS file to another CAD format |
| `GET` | `/cad/convert-download/{filename}` | Download a converted file |
| `GET` | `/cad/freecad-status` | Check FreeCAD integration availability |
| `POST` | `/cad/open-in-freecad` | Open generated shapes in FreeCAD GUI |
| `POST` | `/cad/export-fcstd` | Export shapes as .FCStd file (headless) |

### DMS — File & Preview

| Method | Path | Description |
|---|---|---|
| `GET` | `/dms/file/{file_id}` | Download/serve a stored file |
| `GET` | `/dms/thumbnail/{file_id}` | Get PNG thumbnail for a CAD file |
| `GET` | `/dms/preview-2d/{file_id}` | Get 2D rendered preview (DWG/DXF) |
| `GET` | `/dms/preview/{file_id}` | Get 3D STL preview (auto-converts from source format) |
| `GET` | `/dms/preview/{file_id}/assembly` | Get assembly-split STL (individual parts) |
| `GET` | `/dms/preview/{file_id}/glb` | Get GLB file for web viewer |
| `GET` | `/dms/preview-image/{file_id}` | Get rendered preview image |
| `POST` | `/dms/pdf-split-preview` | Preview PDF page split |
| `POST` | `/dms/pdf-split-commit` | Commit PDF page split into separate documents |
| `GET` | `/dms/status` | DMS health status |
| `GET` | `/dms/stats` | DMS statistics (document/project/part counts) |

### DMS — Documents

| Method | Path | Description |
|---|---|---|
| `GET` | `/dms/documents` | List documents with filters (project, status, owner, date, search) |
| `GET` | `/dms/documents/3d` | List all 3D CAD documents across all projects |
| `GET` | `/dms/documents/{doc_id}/revisions` | List revisions for a document |
| `POST` | `/dms/documents/{doc_id}/revisions` | Create a new revision |
| `PUT` | `/dms/documents/{doc_id}` | Update document metadata |
| `DELETE` | `/dms/documents/{doc_id}` | Delete a document |
| `GET` | `/dms/documents/{doc_id}/attachments` | List attachments |
| `POST` | `/dms/documents/{doc_id}/attachments` | Upload attachment |
| `DELETE` | `/dms/attachments/{attachment_id}` | Delete attachment |
| `GET` | `/dms/documents/{doc_id}/links` | List document links |
| `POST` | `/dms/document-links` | Create document link |
| `DELETE` | `/dms/document-links/{link_id}` | Delete document link |

### DMS — BOM (Bill of Materials)

| Method | Path | Description |
|---|---|---|
| `GET` | `/dms/documents/{doc_id}/bom` | Get BOM for an assembly document |
| `POST` | `/dms/documents/{doc_id}/bom` | Add component to BOM |
| `PUT` | `/dms/bom/{component_id}` | Update BOM component quantity |
| `DELETE` | `/dms/bom/{component_id}` | Remove component from BOM |

### DMS — Projects & Customers

| Method | Path | Description |
|---|---|---|
| `GET` | `/dms/projects` | List all projects |
| `GET` | `/dms/projects/{project_id}` | Get project details |
| `POST` | `/dms/projects` | Create project |
| `PUT` | `/dms/projects/{project_id}` | Update project |
| `DELETE` | `/dms/projects/{project_id}` | Delete project |
| `PUT` | `/dms/projects/{project_id}/status` | Update project status/stage |
| `GET` | `/dms/projects/{project_id}/overview` | Project dashboard overview |
| `GET` | `/dms/projects/{project_id}/parts` | List parts in project |
| `GET` | `/dms/projects/{project_id}/documents` | List documents in project |
| `GET` | `/dms/customers` | List customers |
| `GET` | `/dms/customers/{customer_id}` | Get customer details |
| `POST` | `/dms/customers` | Create customer |
| `PUT` | `/dms/customers/{customer_id}` | Update customer |
| `DELETE` | `/dms/customers/{customer_id}` | Delete customer |
| `GET` | `/dms/customers/{customer_id}/projects` | List projects for a customer |

### DMS — Parts

| Method | Path | Description |
|---|---|---|
| `GET` | `/dms/parts/{part_id}` | Get part details |
| `POST` | `/dms/projects/{project_id}/parts` | Create part in project |
| `PUT` | `/dms/parts/{part_id}` | Update part |
| `DELETE` | `/dms/parts/{part_id}` | Delete part |
| `GET` | `/dms/parts/{part_id}/documents` | List documents for a part |

### DMS — Search, Reports, Upload, OCR

| Method | Path | Description |
|---|---|---|
| `GET` | `/dms/search` | Full-text search across documents, metadata, customers |
| `GET` | `/dms/reports/document-list` | Generate document list report (CSV/JSON) |
| `GET` | `/dms/meta-values` | Get distinct metadata values for filtering |
| `GET` | `/dms/pipeline-stages` | Get project pipeline stages |
| `GET` | `/dms/link-types` | Get document link types |
| `POST` | `/dms/upload` | Upload file to DMS (creates document + revision) |
| `POST` | `/dms/ocr-preview` | Preview AI-OCR extraction from PDF |
| `POST` | `/dms/ocr-commit` | Commit OCR results to document metadata |

### Auth

| Method | Path | Description |
|---|---|---|
| `POST` | `/auth/register` | Register new user |
| `POST` | `/auth/login` | Login (returns JWT token) |
| `GET` | `/auth/me` | Get current user from token |

---

## 7. Database Schema

Database: `drawsync_dms` (PostgreSQL 17)

| Table | Purpose |
|---|---|
| `organizations` | Top-level org grouping |
| `customers` | Customer records linked to projects |
| `projects` | Engineering projects with code, name, status, pipeline stage |
| `parts` | Parts within projects (part number, type, material) |
| `documents` | Engineering documents (number, title, drawing_type, status, owner) |
| `revisions` | Document revisions (rev_code, status, file_blob link, metadata JSON) |
| `file_blobs` | Stored files (SHA-256 dedup, size, mime_type, extension, storage_path) |
| `document_meta` | Key-value metadata for documents (part_type, material, file_type, etc.) |
| `document_links` | Relationships between documents (cad, drawing, quotation, etc.) |
| `assembly_components` | BOM entries linking assembly documents to component documents |
| `document_attachments` | Additional files attached to documents (quotations, photos, reports) |
| `users` | User accounts for authentication |
| `project_members` | User-project membership with roles (viewer, editor, admin) |
| `event_logs` | Audit trail of system events |
| `document_embeddings` | AI vector embeddings for semantic search (pgvector) |
| `ai_search_history` | Log of AI search queries |

---

## 8. Setup & Installation Guide

### Prerequisites

1. **Python 3.10+** — for backend
2. **PHP 8.2+** with Composer — for Laravel frontend
3. **Node.js 18+** with npm — for Vite build
4. **PostgreSQL 17** — database (portable installation included in repo at `pg17_extract/`)
5. **eDrawings** (free, from Dassault Systèmes) — for proprietary CAD conversion (optional)
6. **FreeCAD 1.1+** — for STEP/IGES/FCStd conversion (optional)
7. **OpenCode Go API key** — for AI CAD generation (get from https://opencode.ai/auth)

### Step-by-Step Installation

#### 1. Clone the Repository

```bat
git clone https://github.com/akmalhadifrazak-sys/DrawSync.git
cd DrawSync
```

#### 2. Backend Setup (Python)

```bat
REM Create virtual environment
python -m venv venv
venv\Scripts\activate

REM Install dependencies
pip install -r requirements.txt
```

#### 3. Frontend Setup (Laravel)

```bat
cd DrawSyncUI-Laravel

REM Install PHP dependencies
composer install

REM Install JS dependencies
npm install

REM Copy environment file
copy .env.example .env

REM Generate app key
php artisan key:generate

REM Run database migrations (creates Laravel session/cache tables)
php artisan migrate

REM Build frontend assets
npm run build

cd ..
```

#### 4. Configure Environment Files

**Create `DrawSync\.env`** (backend):
```ini
# OpenCode Go AI API
OPENCODE_GO_API_KEY=your-api-key-here
OPENCODE_GO_MODEL=qwen3.7-plus
OPENCODE_GO_BASE_URL=https://opencode.ai/zen/go/v1

# Database
DRAWSYNC_DMS_DB=postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/drawsync_dms

# FreeCAD (optional)
FREECAD_ENABLE=true
FREECAD_CMD_EXE=C:\Program Files\FreeCAD 1.1\bin\FreeCADCmd.exe
FREECAD_EXE=C:\Program Files\FreeCAD 1.1\bin\FreeCAD.exe

# eDrawings (optional)
EDRAWINGS_CONVERTER=tools\edrawings\edraw_convert.exe

# Auth
DMS_SECRET_KEY=change-this-in-production
DMS_TOKEN_EXPIRE_MINUTES=1440
```

**Edit `DrawSyncUI-Laravel\.env`** (frontend) — set the backend API URL:
```ini
DRAWSYNC_API_URL=http://127.0.0.1:8100
VITE_DRAWSYNC_API_URL=http://127.0.0.1:8100

DB_CONNECTION=pgsql
DB_HOST=127.0.0.1
DB_PORT=5432
DB_DATABASE=drawsync_dms
DB_USERNAME=postgres
DB_PASSWORD=postgres
DB_PREFIX=lrv_
```

#### 5. Set Up PostgreSQL

```bat
REM Initialize data directory (first time only)
pg17_extract\pgsql\bin\initdb.exe -D "C:\Program Files\PostgreSQL\17\data" -U postgres --auth=trust

REM Create database
pg17_extract\pgsql\bin\createdb.exe -U postgres drawsync_dms
```

#### 6. Start the System

**Quick start** (starts PostgreSQL + FastAPI backend):
```bat
start_backend.bat
```

**Start frontend** (in a separate terminal):
```bat
cd DrawSyncUI-Laravel
php artisan serve
```

Open http://localhost:8000 in your browser.

---

## 9. Key Workflows

### AI CAD Generation (CAD Forge)

1. User types a natural language description (e.g., "A bracket with 4 mounting holes, 100×50×5mm")
2. Optionally attaches a sketch/drawing image
3. Frontend sends text + images + conversation history to `/cad/generate-ai`
4. Backend calls OpenCode Go API → generates build123d Python code
5. Backend executes the code via `freecad_runner.py` → exports STEP + STL
6. Backend inspects geometry (volume, bounding box) via trimesh
7. If execution fails, backend retries with error feedback (up to 5 attempts)
8. Result returned to frontend: generated code, STL URL, geometry info
9. Frontend loads STL in Three.js viewer for immediate 3D preview
10. User can download STEP/STL, save to DMS, or convert to other formats

### CAD File Upload & Conversion

1. User uploads a CAD file via Workspace module
2. File stored with SHA-256 deduplication in `storage/files/`
3. Thumbnail auto-generated (trimesh + PIL for STL; FreeCAD for STEP/IGES)
4. For proprietary formats (CATPart, SolidWorks, etc.): eDrawings converts to STL
5. For STEP/IGES: FreeCAD converts to STL using `MeshPart.meshFromShape`
6. Thumbnail cached in `storage/previews/`
7. File appears in Dashboard with thumbnail and metadata

### Document Management

1. Documents are organized under Projects → Parts → Documents → Revisions
2. Each revision links to a file blob (SHA-256 deduplicated)
3. Metadata stored as key-value pairs (part_type, material, file_type, etc.)
4. Document links connect related documents (CAD ↔ drawing ↔ quotation)
5. BOM management for assembly documents
6. Attachments for supplementary files (photos, inspection reports, work instructions)

---

## 10. Known Issues & Unfinished Functions

### Known Issues

1. **FreeCAD `tessellation` parameter (FIXED)**: FreeCAD 1.1 removed the `tessellation` keyword from `Mesh.export()`. All 4 occurrences have been fixed to use `MeshPart.meshFromShape(Shape=..., Deflection=0.05)` instead. If using an older FreeCAD version (0.21), this API may not be available — revert to `Mesh.export(shapes, out, tessellation=0.05)`.

2. **eDrawings headless export limitation**: The eDrawings COM/ActiveX headless conversion may miss some parts that the eDrawings GUI shows. This is a limitation of the eDrawings API, not a bug in DrawSync.

3. **build123d 0.8.0 compatibility**: The `BuildSketch`, `RegularPolygon`, `Polygon`, `sweep`, `Helix` APIs are broken in build123d 0.8.0 due to an OCP HashCode bug. The AI system prompt instructs the LLM to avoid these and use only working primitives (Box, Cylinder, Sphere, Cone, Torus, boolean ops). Upgrading build123d may fix this but requires testing all generated code.

4. **Thumbnail 404s for some STEP files**: Some complex STEP files may fail FreeCAD conversion (timeout or tessellation error). The dashboard shows a fallback file-type icon when thumbnails are unavailable.

### Unfinished / Incomplete Functions

1. **Authentication UI**: The backend has full JWT auth endpoints (`/auth/register`, `/auth/login`, `/auth/me`), but the frontend does not have a login page or auth-gated routing. Currently, all API calls are unauthenticated (auth is optional via `get_current_user_optional`). **To complete**: Add a login screen, token storage, and route guards.

2. **AI semantic search (pgvector)**: The `document_embeddings` and `ai_search_history` tables exist in the schema, and pgvector is installed, but there is no endpoint or UI to generate embeddings or perform vector similarity search. **To complete**: Add embedding generation on document upload and a semantic search endpoint.

3. **OCR commit workflow**: The `/dms/ocr-preview` and `/dms/ocr-commit` endpoints exist and work, but the frontend UI for OCR is minimal. The OCR preview shows extracted fields but the commit flow (saving extracted data to document metadata) is not fully wired in the Workspace UI. **To complete**: Add OCR preview/commit UI in the document detail view.

4. **User management**: The `users` and `project_members` tables exist with role-based access (viewer, editor, admin), but there is no UI for managing users or project membership. **To complete**: Add user management UI in admin settings.

5. **Event log / audit trail**: The `event_logs` table exists but is not actively written to by most endpoints. **To complete**: Add event logging to key operations (document create/update/delete, project status changes, file uploads).

6. **Email notifications**: Laravel mail config exists but no notification logic is implemented. **To complete**: Add email notifications for document status changes, project stage transitions, etc.

7. **CAD Forge "Save to DMS" project assignment**: When saving AI-generated parts to DMS, they are uploaded to a hardcoded `CAD_FORGE` project. There is no UI to select which project to save to. **To complete**: Add project selector in the save-to-DMS dialog.

8. **Dashboard sandbox filter**: The dashboard currently hides files from the `SANDBOX` project via frontend filtering. A more robust approach would be to filter at the API level or make this configurable.

9. **Mobile responsiveness**: The sidebar has basic mobile support (hamburger menu), but the Workspace and CAD Viewer modules are not fully optimized for mobile screens. **To complete**: Responsive layout improvements for Workspace and CAD Viewer.

10. **Deployment configuration**: No Dockerfile, docker-compose, or production deployment config exists. The system is currently designed for local development on Windows. **To complete**: Add Docker setup for production deployment.

---

## 11. Operational Procedures

### Starting the System

```bat
REM 1. Start backend (PostgreSQL + FastAPI)
start_backend.bat

REM 2. Start frontend (in separate terminal)
cd DrawSyncUI-Laravel
php artisan serve
```

### Registering PostgreSQL as a Windows Service (Auto-start)

```bat
pg17_extract\pgsql\bin\pg_ctl.exe register -N "PostgreSQL17" -D "C:\Program Files\PostgreSQL\17\data"
sc start PostgreSQL17
```

### Building Frontend for Production

```bat
cd DrawSyncUI-Laravel
npm run build
```

### Clearing Laravel Cache

```bat
cd DrawSyncUI-Laravel
php artisan view:clear
php artisan config:clear
```

### Backup Database

```bat
pg17_extract\pgsql\bin\pg_dump.exe -U postgres drawsync_dms > backup.sql
```

### Restore Database

```bat
pg17_extract\pgsql\bin\psql.exe -U postgres drawsync_dms < backup.sql
```

---

## 12. Configuration Reference

### Backend `.env` (at project root)

| Variable | Required | Description |
|---|---|---|
| `OPENCODE_GO_API_KEY` | Yes | API key from https://opencode.ai/auth |
| `OPENCODE_GO_MODEL` | No | Default AI model (default: `qwen3.7-plus`) |
| `OPENCODE_GO_BASE_URL` | No | API base URL (default: `https://opencode.ai/zen/go/v1`) |
| `DRAWSYNC_DMS_DB` | Yes | PostgreSQL connection string |
| `DMS_SECRET_KEY` | Yes | JWT secret key (change in production) |
| `DMS_TOKEN_EXPIRE_MINUTES` | No | JWT token expiry (default: 1440 = 24h) |
| `FREECAD_ENABLE` | No | Enable FreeCAD integration (true/false) |
| `FREECAD_CMD_EXE` | No | Path to FreeCADCmd.exe (headless) |
| `FREECAD_EXE` | No | Path to FreeCAD.exe (GUI) |
| `EDRAWINGS_CONVERTER` | No | Path to eDrawings converter |
| `CAD_OUTPUT_DIR` | No | Output directory for generated files |

### Frontend `.env` (at `DrawSyncUI-Laravel/.env`)

| Variable | Required | Description |
|---|---|---|
| `DRAWSYNC_API_URL` | Yes | Backend API URL |
| `VITE_DRAWSYNC_API_URL` | Yes | Backend API URL (for Vite/JS) |
| `DB_CONNECTION` | Yes | Must be `pgsql` |
| `DB_HOST` / `DB_PORT` | Yes | PostgreSQL connection |
| `DB_DATABASE` | Yes | Must be `drawsync_dms` |
| `DB_USERNAME` / `DB_PASSWORD` | Yes | PostgreSQL credentials |
| `DB_PREFIX` | No | Laravel table prefix (default: `lrv_`) |

---

## 13. Project Directory Structure

```
DrawSync/
├── .env                          ← Backend environment (NOT in git — create from .env.example)
├── .env.example                  ← Backend env template
├── .gitignore
├── AGENTS.md                     ← Quick reference for AI assistants
├── HANDOVER.md                   ← This document
├── README.md                     ← Project overview
├── requirements.txt              ← Python dependencies
├── start_backend.bat             ← One-click backend startup
│
├── app/                          ← FastAPI backend
│   ├── __init__.py
│   ├── main.py                   ← All 60+ API endpoints
│   ├── static/                   ← Static files served by FastAPI
│   └── services/
│       ├── auth_service.py       ← JWT authentication
│       ├── cad_agent.py          ← AI agent orchestrator
│       ├── cad_thumbnail.py      ← Thumbnail renderer
│       ├── cloud_generator.py    ← LLM code generation
│       ├── dms_store.py          ← DMS ORM + CAD conversion
│       ├── freecad_runner.py     ← build123d script executor
│       ├── ocr_service.py        ← AI-OCR for drawings
│       └── stl_simplify.py       ← STL mesh simplifier
│
├── scripts/
│   ├── start_postgres.bat        ← PostgreSQL startup
│   └── download_parts.py         ← Utility script
│
├── pg17_extract/                 ← PostgreSQL 17 portable (NOT in git)
├── storage/                      ← File storage (NOT in git)
│   ├── files/                    ← Uploaded files
│   └── previews/                 ← Thumbnails and converted previews
├── tools/                        ← CAD converter binaries (NOT in git)
│   ├── edrawings/
│   └── cadmpeg/
├── venv/                         ← Python virtual env (NOT in git)
│
└── DrawSyncUI-Laravel/           ← Laravel frontend
    ├── .env                      ← Frontend environment (NOT in git)
    ├── .env.example              ← Frontend env template
    ├── composer.json             ← PHP dependencies
    ├── package.json              ← JS dependencies
    ├── vite.config.js            ← Vite build config
    ├── artisan                   ← Laravel CLI
    ├── app/                      ← Laravel app code
    ├── bootstrap/
    ├── config/
    │   └── drawsync.php          ← DrawSync API URL config
    ├── database/
    │   └── migrations/           ← Laravel table migrations
    ├── public/
    │   ├── vendor/               ← Font Awesome, three-cad-viewer, OCCT
    │   └── build/                ← Vite build output (NOT in git)
    ├── resources/
    │   ├── css/app.css           ← Tailwind CSS entry
    │   ├── js/                   ← All frontend JS (see Section 4)
    │   └── views/                ← Blade templates (see Section 4)
    ├── routes/
    │   └── web.php               ← Single route → app.blade.php
    └── storage/                  ← Laravel storage (logs, cache)
```

---

## 14. Troubleshooting

| Problem | Cause | Solution |
|---|---|---|
| "DMS disabled: connection refused" | PostgreSQL not running | Run `start_backend.bat` or `scripts\start_postgres.bat` |
| Dashboard shows no CAD files | Backend not running or no files uploaded | Verify backend at http://127.0.0.1:8100/dms/status |
| Thumbnail 404 errors | FreeCAD conversion failed or timed out | Check FreeCAD path in `.env`; some complex STEP files may fail |
| CAD Forge "timeout" error | OpenCode Go API overloaded | Try again or select a different AI model |
| `git pull` fails on `.env` | `.env` is gitignored | Create `.env` manually from `.env.example` |
| `npm run build` fails | Missing `node_modules` | Run `npm install` first |
| Blank page on localhost:8000 | Frontend assets not built | Run `npm run build` in `DrawSyncUI-Laravel/` |
| Blade parse error | `@` symbol conflict with Alpine.js | Use `@@` to escape Blade directives (e.g., `@@error=`) |

---

## 15. Contact

For questions about this system, contact the original developer during the handover period.

**Repository:** https://github.com/akmalhadifrazak-sys/DrawSync
