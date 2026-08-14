# DrawSync

A web-based system that keep and organize engineering design and converts text descriptions (structured DSL or natural language) into FreeCAD Python macros, runs them, and can reverse-engineer existing macros back into editable parameter text.

## Architecture

- **Frontend:** Single-page HTML/JS interface for DSL editing, natural language input, macro preview, and reverse engineering.
- **Backend:** FastAPI with four core engines:
  - `dsl_compiler` — transforms DSL JSON into Jay4C-style FreeCAD `Part` macros.
  - `nl_converter` — converts plain English to DSL (OpenAI API or fallback regex parser).
  - `reverse_engineer` — parses existing `.py` macros via AST back into DSL.
  - `freecad_runner` — writes macros to disk and optionally executes them via FreeCADCmd.

## Quick Start

1. Create a virtual environment and install dependencies:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Run the API server:
   ```bash
   uvicorn app.main:app --reload
   ```

3. Open the browser at `http://localhost:8000`.

## API Endpoints

### `POST /cad/compile`
- Accepts `{ "dsl": { ... } }`
- Returns `{ "macro": "...", "filename": "part.py" }`

### `POST /cad/nl-to-dsl`
- Accepts `{ "text": "A disc with radius 160..." }`
- Returns `{ "dsl": { ... } }`

### `POST /cad/reverse`
- Upload a `.py` macro file (`multipart/form-data`).
- Returns `{ "dsl": { ... }, "macro": "..." }`

### `POST /cad/execute`
- Accepts `{ "macro": "...", "name": "part" }`
- Runs the macro via FreeCADCmd (if installed) and returns file paths.

### `GET /cad/example`
- Returns the example DSL for `part_disc_anode` (Jay4C style).

## DSL Schema

```json
{
  "document_name": "part_name",
  "eps": 0.10,
  "steps": [
    { "type": "primitive", "name": "cyl", "shape": "cylinder", "params": { "radius": 160, "height": 15 } },
    { "type": "boolean", "operation": "cut", "target": "cyl", "tool": "hole", "result": "part" },
    { "type": "transform", "operation": "translate", "shape": "hole", "vector": [0, 0, 10] },
    { "type": "pattern", "array_type": "circular", "count": 12, "radius": 150, "target": "part", "operation": "cut", "steps": [...] },
    { "type": "show", "shape": "part" },
    { "type": "export", "format": "step", "path": "C:\\part.stp", "shapes": ["part"] }
  ]
}
```

## FreeCAD Integration

The system writes generated macros to `%TEMP%\drawsync_macros` and attempts to run them with `FreeCADCmd.exe`. If FreeCAD is not installed, macros are still generated and can be loaded manually into FreeCAD via the Python console:

```python
exec(open("C:\\path\\to\\macro.py").read())
```

## FreeCAD Integration (build123d ↔ FreeCAD)

DrawSync can optionally render and export generated build123d models through
FreeCAD using the [build123d-freecad](https://github.com/jopdorp/build123d-freecad)
workbench. This is **optional**: the default headless STEP/STL pipeline works
without FreeCAD installed.

### What it adds

- **Open in FreeCAD** (GUI): launches FreeCAD and renders the generated shapes.
- **Export FCStd** (headless): builds the document with `FreeCADCmd` and saves
  a native `.FCStd` file, downloadable from the UI.

The "FreeCAD" and "FCStd" buttons only appear when the corresponding
executables are detected and `FREECAD_ENABLE` is set.

### Setup

1. **Install FreeCAD 0.21+ or 1.0+** (Windows).

2. **Install the build123d-freecad workbench** into the FreeCAD Mod directory:
   - Windows: `%APPDATA%\FreeCAD\Mod\`
   - Clone/copy the repo so it sits at `%APPDATA%\FreeCAD\Mod\freecad-build123d\`.

3. **Install build123d into FreeCAD's Python** (so the workbench can import it):
   ```
   "C:\Program Files\FreeCAD 1.0\bin\python.exe" -m pip install build123d
   ```

4. **Enable integration** via environment variables before starting the backend:
   ```powershell
   $env:FREECAD_ENABLE = "true"
   # Optional explicit paths (auto-detected if omitted):
   $env:FREECAD_EXE     = "C:\Program Files\FreeCAD 1.0\bin\FreeCAD.exe"
   $env:FREECAD_CMD_EXE = "C:\Program Files\FreeCAD 1.0\bin\FreeCADCmd.exe"
   ```

### Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `FREECAD_ENABLE` | Master switch (`true`/`false`) | `false` |
| `FREECAD_EXE` | Path to `FreeCAD.exe` (GUI) | auto-detect |
| `FREECAD_CMD_EXE` | Path to `FreeCADCmd.exe` (headless) | auto-detect |
| `CAD_OUTPUT_DIR` | Output dir for STEP/STL/FCStd | OneDrive/Documents fallback |

Auto-detection probes common install dirs:
`C:\Program Files\FreeCAD 1.0\bin`, `...\FreeCAD 0.21\bin`, `...\FreeCAD 0.22\bin`, `...\FreeCAD\bin`.

### API endpoints (FastAPI, port 8100)

| Method | Path | Description |
|---|---|---|
| GET | `/cad/freecad-status` | Reports enabled + gui/cmd availability |
| POST | `/cad/open-in-freecad` | `{macro, name, show_shapes}` → launches GUI |
| POST | `/cad/export-fcstd` | `{macro, name, show_shapes}` → saves `.FCStd` |

### How it works

Both flows write the generated build123d script plus a small **bootstrap macro**
to `%TEMP%\drawsync_freecad\`. The bootstrap:

1. Creates a FreeCAD document.
2. `exec()`s the build123d script in an isolated namespace.
3. Adds each shown shape via `b123d_cq_workbench.converter.add_to_document`,
   falling back to `result`/`results` variables if no show list is given.
4. (headless) saves the document to `<name>.FCStd` and exits.

### Troubleshooting

- **Buttons not visible** → `FREECAD_ENABLE` unset or executables not found.
  Check `GET /cad/freecad-status`.
- **"workbench not found"** → the `freecad-build123d` folder is not in the Mod
  directory, or build123d isn't installed in FreeCAD's Python.
- **FCStd export fails** → check the FastAPI logs; the bootstrap prints
  `DRAWSYNC_ERROR:` lines with the FreeCAD-side traceback.

## Project Structure

```
DrawSync/
├── app/
│   ├── main.py
│   ├── services/
│   │   ├── dsl_compiler.py
│   │   ├── nl_converter.py
│   │   ├── reverse_engineer.py
│   │   ├── freecad_runner.py
│   │   ├── dms_store.py
│   │   └── stl_simplify.py
│   └── static/
│       └── index.html
├── data/
├── storage/
├── scripts/
├── DrawSyncUI-Laravel/
├── requirements.txt
├── .env
└── README.md
```
