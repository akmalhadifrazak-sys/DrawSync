import base64
import io
import json
import logging
import os
import re
from pathlib import Path

from datetime import datetime as _dt
from typing import List, Optional
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, HTTPException, Form, Depends, status as http_status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordRequestForm

load_dotenv()

app = FastAPI(title="DrawSync - CAD Forge AI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

logger = logging.getLogger(__name__)
logger.info("CAD Forge AI backend starting (OpenCode Go + build123d pipeline)")

API_BASE_URL = os.environ.get("DRAWSYNC_API_URL", "http://127.0.0.1:8100").rstrip("/")

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
FRONTEND_DIR = BASE_DIR / "static"
TEMP_DIR = PROJECT_ROOT / "tmp"

# Output directory: use env var CAD_OUTPUT_DIR (or legacy FREECAD_OUTPUT_DIR), or default
_output_env = os.environ.get("CAD_OUTPUT_DIR") or os.environ.get("FREECAD_OUTPUT_DIR", "")
if _output_env:
    OUTPUT_DIR = Path(_output_env)
else:
    onedrive = Path.home() / "OneDrive" / "DrawSync_Output"
    OUTPUT_DIR = onedrive if onedrive.parent.exists() else (Path.home() / "Documents" / "DrawSync_Output")

OUTPUT_DIR.mkdir(exist_ok=True)
FRONTEND_DIR.mkdir(exist_ok=True)
TEMP_DIR.mkdir(exist_ok=True)

app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

# Auth service (always available)
try:
    from .services import auth_service
    _HAS_AUTH = True
except Exception as _auth_exc:
    logger.warning("Auth service disabled: %s", _auth_exc)
    auth_service = None  # type: ignore
    _HAS_AUTH = False

# Optional Document Management System (DMS) integration
try:
    from .services import dms_store
    dms_store.init_db()
    _HAS_DMS = True
    _DMS_ERROR = None
except Exception as _dms_exc:  # pragma: no cover - optional dependency
    logger.warning("DMS disabled: %s", _dms_exc)
    dms_store = None  # type: ignore
    _HAS_DMS = False
    _DMS_ERROR = str(_dms_exc)

# Optional AI-OCR service for engineering drawings
try:
    from .services import ocr_service
    _HAS_OCR = True
except Exception as _ocr_exc:  # pragma: no cover - optional dependency
    logger.warning("OCR service disabled: %s", _ocr_exc)
    ocr_service = None  # type: ignore
    _HAS_OCR = False


@app.get("/")
async def root():
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        return JSONResponse({"detail": "Frontend not found"}, status_code=404)
    return FileResponse(index_file)


@app.get("/cad/models")
async def cad_models():
    """Fetch available AI models from OpenCode Go API."""
    import httpx
    api_key = os.environ.get("OPENCODE_GO_API_KEY", "")
    base_url = os.environ.get("OPENCODE_GO_BASE_URL", "https://opencode.ai/zen/go/v1").rstrip("/")
    if not api_key:
        raise HTTPException(status_code=400, detail="OPENCODE_GO_API_KEY not set")
    try:
        headers = {"Authorization": f"Bearer {api_key}"}
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"{base_url}/models", headers=headers)
        if resp.status_code != 200:
            raise HTTPException(status_code=502, detail=f"API returned {resp.status_code}")
        data = resp.json()
        models = [{"id": m["id"], "label": m["id"]} for m in data.get("data", [])]
        return {"models": models}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to fetch models: {exc}") from exc


@app.post("/cad/generate-ai")
async def cad_generate_ai(
    text: str = Form(...),
    images: List[UploadFile] = File(None),
    history: str = Form(None),
    model: str = Form(None),
):
    """AI agent pipeline: text (+ optional images + optional conversation history) -> OpenCode Go -> build123d -> execute -> validate -> retry."""
    if not text:
        raise HTTPException(status_code=400, detail="text field is required")

    # Encode all uploaded images as base64
    image_blocks = []
    for img in (images or []):
        if hasattr(img, "read"):
            raw = await img.read()
            if raw:
                b64 = base64.b64encode(raw).decode("ascii")
                media_type = img.content_type or "image/png"
                image_blocks.append({"type": "image", "data": b64, "media_type": media_type})

    # Parse conversation history if provided (JSON array of {role, content})
    conversation_messages = []
    if history:
        try:
            conversation_messages = json.loads(history)
        except json.JSONDecodeError:
            conversation_messages = []

    try:
        # Always use conversational mode — AI may ask questions or generate code
        from .services.cad_agent import run_conversational

        # Build the full message list: previous turns + current user text
        messages = list(conversation_messages)
        if image_blocks:
            current_content = image_blocks + [{"type": "text", "text": text}]
        else:
            current_content = text
        messages.append({"role": "user", "content": current_content})

        result = run_conversational(
            messages=messages,
            output_dir=OUTPUT_DIR,
            model=model,
        )

        # Handle question responses (don't raise HTTP error)
        if result.get("type") == "question":
            return result
        if result.get("type") == "error" and not result.get("executed"):
            raise HTTPException(status_code=422, detail={
                "message": result.get("message", "Agent failed"),
                "agent_log": result.get("agent_log", []),
            })
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("AI generate pipeline failed")
        raise HTTPException(status_code=500, detail=f"AI generate failed: {exc}") from exc
    if not result.get("executed"):
        raise HTTPException(status_code=422, detail={
            "message": result.get("message", "Agent failed"),
            "agent_log": result.get("agent_log", []),
        })
    return result


@app.post("/cad/save-macro")
async def cad_save_macro(
    macro: str = Form(...),
    filename: str = Form("ai_part.py"),
):
    """Save the generated Python macro to the output directory so it can be downloaded."""
    safe_name = re.sub(r"[^\w.\-]+", "_", filename).strip("_") or "ai_part.py"
    if not safe_name.endswith(".py"):
        safe_name += ".py"
    file_path = OUTPUT_DIR / safe_name
    file_path.write_text(macro, encoding="utf-8")
    return {"saved": True, "filename": safe_name, "download_url": f"{API_BASE_URL}/download/{safe_name}"}


@app.get("/dms/file/{file_id}")
async def dms_file(file_id: int, download: bool = False):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        fb = db.query(dms_store.FileBlob).filter_by(id=file_id).first()
        if not fb:
            raise HTTPException(status_code=404, detail="File not found")
        abs_path = PROJECT_ROOT / fb.storage_path
        if not abs_path.exists():
            raise HTTPException(status_code=404, detail="Blob missing on disk")
        media_type = fb.mime_type or "application/octet-stream"
        return FileResponse(
            path=str(abs_path),
            filename=abs_path.name,
            media_type=media_type,
            content_disposition_type="attachment" if download else "inline",
        )
    finally:
        db.close()


@app.get("/dms/thumbnail/{file_id}")
async def dms_thumbnail(file_id: int):
    """Return a thumbnail image for uploaded files.

    Supports:
      - PDF: first page rendered as JPEG (via PyMuPDF)
      - Images (jpg/png/etc): served directly
      - CAD files (stl/step/iges/etc): rendered as PNG via trimesh + PIL
        (uses cached STL preview if available)
    """
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        fb = db.query(dms_store.FileBlob).filter_by(id=file_id).first()
        if not fb:
            raise HTTPException(status_code=404, detail="File not found")
        abs_path = PROJECT_ROOT / fb.storage_path
        if not abs_path.exists():
            raise HTTPException(status_code=404, detail="Blob missing on disk")
        ext = (fb.ext or "").lower().lstrip(".")

        # ── PDF: render first page ──
        if ext == "pdf":
            import pymupdf
            document = pymupdf.open(str(abs_path))
            try:
                if len(document) == 0:
                    raise HTTPException(status_code=422, detail="PDF has no pages")
                page = document[0]
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(1.25, 1.25), alpha=False)
                return Response(content=pixmap.tobytes("jpeg"), media_type="image/jpeg")
            finally:
                document.close()

        # ── Images: serve directly ──
        if ext in ("jpg", "jpeg", "jpe", "png", "gif", "webp", "bmp", "tif", "tiff", "svg", "heic", "heif"):
            return FileResponse(path=str(abs_path), media_type=fb.mime_type or "image/jpeg")

        # ── 2D CAD files: render actual drawing as thumbnail ──
        from .services.cad_thumbnail import render_2d_cad_placeholder, _2D_CAD_EXTS, render_office_placeholder, render_text_placeholder
        if ext in _2D_CAD_EXTS:
            thumb_cache = dms_store.PREVIEW_DIR / f"{file_id}_thumb.png"
            if thumb_cache.exists() and thumb_cache.stat().st_size > 100:
                return Response(
                    content=thumb_cache.read_bytes(),
                    media_type="image/png",
                )
            try:
                # Try to render actual 2D drawing as thumbnail
                render_path = abs_path

                # Check for existing converted DXF from preview-2d endpoint
                existing_dxf = dms_store.PREVIEW_DIR / f"{file_id}_converted.dxf"
                if existing_dxf.exists() and existing_dxf.stat().st_size > 100:
                    render_path = existing_dxf
                elif ext != 'dxf':
                    # Convert DWG/GXW to DXF using ODA File Converter
                    oda_tool = PROJECT_ROOT / "tools" / "oda_file_converter" / "ODAFileConverter.exe"
                    if oda_tool.exists():
                        out_dir = dms_store.PREVIEW_DIR
                        out_dir.mkdir(parents=True, exist_ok=True)
                        import subprocess, shutil
                        tmp_in = dms_store.PREVIEW_DIR / f"thumb_{file_id}_in"
                        tmp_in.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(str(abs_path), str(tmp_in / abs_path.name))
                        proc = subprocess.run(
                            [str(oda_tool), str(tmp_in), str(out_dir), "ACAD2018", "DXF", "0", "1"],
                            capture_output=True, text=True, timeout=60,
                        )
                        dxf_name = abs_path.stem + ".dxf"
                        dxf_path = out_dir / dxf_name
                        if dxf_path.exists():
                            # Rename to {file_id}_converted.dxf for caching
                            cached_dxf = dms_store.PREVIEW_DIR / f"{file_id}_converted.dxf"
                            shutil.move(str(dxf_path), str(cached_dxf))
                            render_path = cached_dxf
                        shutil.rmtree(str(tmp_in), ignore_errors=True)

                if render_path.suffix.lower() == '.dxf':
                    import ezdxf
                    from ezdxf.bbox import extents as bbox_extents
                    from ezdxf.addons.drawing import RenderContext, Frontend
                    from ezdxf.addons.drawing.config import Configuration, LinePolicy, ColorPolicy, BackgroundPolicy, LineweightPolicy
                    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
                    import matplotlib
                    matplotlib.use('Agg')
                    import matplotlib.pyplot as plt

                    doc = ezdxf.readfile(str(render_path))
                    msp = doc.modelspace()
                    ext_bbox = bbox_extents(msp)

                    if ext_bbox.has_data:
                        draw_w = ext_bbox.extmax.x - ext_bbox.extmin.x
                        draw_h = ext_bbox.extmax.y - ext_bbox.extmin.y
                        min_x, min_y = ext_bbox.extmin.x, ext_bbox.extmin.y
                        max_x, max_y = ext_bbox.extmax.x, ext_bbox.extmax.y
                    else:
                        draw_w, draw_h = 594.0, 420.0
                        min_x, min_y, max_x, max_y = 0, 0, draw_w, draw_h

                    aspect = draw_w / draw_h if draw_h > 0 else 1.4
                    if aspect >= 1:
                        fig_w, fig_h = 12, 12 / aspect
                    else:
                        fig_w, fig_h = 12 * aspect, 12

                    fig, ax = plt.subplots(1, 1, figsize=(fig_w, fig_h), dpi=100)
                    ax.set_facecolor('white')
                    fig.set_facecolor('white')
                    ctx = RenderContext(doc)
                    config = Configuration(
                        lineweight_scaling=2.0,
                        min_lineweight=0.5,
                        line_policy=LinePolicy.ACCURATE,
                        color_policy=ColorPolicy.COLOR,
                        background_policy=BackgroundPolicy.CUSTOM,
                        custom_bg_color='#ffffff',
                        custom_fg_color='#000000',
                        lineweight_policy=LineweightPolicy.ABSOLUTE,
                        show_defpoints=False,
                    )
                    out = MatplotlibBackend(ax)
                    Frontend(ctx, out, config=config).draw_layout(msp)
                    ax.set_aspect('equal')
                    ax.axis('off')
                    pad_x = draw_w * 0.02
                    pad_y = draw_h * 0.02
                    ax.set_xlim(min_x - pad_x, max_x + pad_x)
                    ax.set_ylim(min_y - pad_y, max_y + pad_y)

                    for line in ax.get_lines():
                        if line.get_linewidth() < 1.0:
                            line.set_linewidth(1.0)
                        if line.get_color() in ('none', 'w', 'white', '#ffffff', '#FFFFFF'):
                            line.set_color('black')
                    for collection in ax.collections:
                        if collection.get_linewidth() is not None:
                            lw = collection.get_linewidth()
                            if isinstance(lw, (list, tuple)):
                                collection.set_linewidth([max(1.0, w) for w in lw])
                            elif lw < 1.0:
                                collection.set_linewidth(1.0)

                    import io as _io
                    png_buf = _io.BytesIO()
                    fig.savefig(png_buf, format='png', bbox_inches='tight', pad_inches=0.05,
                                facecolor='white', edgecolor='none')
                    plt.close(fig)
                    png_bytes = png_buf.getvalue()
                    thumb_cache.write_bytes(png_bytes)
                    logger.info("2D CAD thumbnail rendered for file %s (%s bytes)", file_id, len(png_bytes))
                    return Response(content=png_bytes, media_type="image/png")

                # Fallback to placeholder
                png_bytes = render_2d_cad_placeholder(ext)
                thumb_cache.write_bytes(png_bytes)
                return Response(content=png_bytes, media_type="image/png")
            except Exception as exc:
                logger.warning("2D CAD thumbnail rendering failed for file %s: %s, using placeholder", file_id, exc)
                try:
                    png_bytes = render_2d_cad_placeholder(ext)
                    thumb_cache.write_bytes(png_bytes)
                    return Response(content=png_bytes, media_type="image/png")
                except Exception as exc2:
                    raise HTTPException(status_code=500, detail="Could not generate 2D thumbnail") from exc2

        # ── Office files: generate placeholder thumbnail ──
        office_exts = {'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'csv'}
        if ext in office_exts:
            thumb_cache = dms_store.PREVIEW_DIR / f"{file_id}_thumb.png"
            if thumb_cache.exists() and thumb_cache.stat().st_size > 100:
                return Response(content=thumb_cache.read_bytes(), media_type="image/png")
            try:
                png_bytes = render_office_placeholder(ext)
                thumb_cache.write_bytes(png_bytes)
                return Response(content=png_bytes, media_type="image/png")
            except Exception as exc:
                logger.warning("Office placeholder failed for file %s: %s", file_id, exc)
                raise HTTPException(status_code=500, detail="Could not generate office placeholder") from exc

        # ── Text/code files: generate placeholder thumbnail ──
        text_exts = {'txt', 'nc', 'ncd', 'min', 'mpf', 'eia', 'h', 'md'}
        if ext in text_exts:
            thumb_cache = dms_store.PREVIEW_DIR / f"{file_id}_thumb.png"
            if thumb_cache.exists() and thumb_cache.stat().st_size > 100:
                return Response(content=thumb_cache.read_bytes(), media_type="image/png")
            try:
                png_bytes = render_text_placeholder(ext, abs_path)
                thumb_cache.write_bytes(png_bytes)
                return Response(content=png_bytes, media_type="image/png")
            except Exception as exc:
                logger.warning("Text placeholder failed for file %s: %s", file_id, exc)
                raise HTTPException(status_code=500, detail="Could not generate text placeholder") from exc

        # ── Illustrator files: generate placeholder thumbnail ──
        if ext == 'ai':
            thumb_cache = dms_store.PREVIEW_DIR / f"{file_id}_thumb.png"
            if thumb_cache.exists() and thumb_cache.stat().st_size > 100:
                return Response(content=thumb_cache.read_bytes(), media_type="image/png")
            try:
                png_bytes = render_office_placeholder('ai')
                thumb_cache.write_bytes(png_bytes)
                return Response(content=png_bytes, media_type="image/png")
            except Exception as exc:
                logger.warning("AI placeholder failed for file %s: %s", file_id, exc)
                raise HTTPException(status_code=500, detail="Could not generate placeholder") from exc

        # ── 3D CAD files: serve cached thumbnail, or trigger background generation ──
        cad_exts = {
            'stl', 'obj', 'ply', '3mf', 'amf', 'dae',
            'step', 'stp', 'stpz', 'iges', 'igs', 'brep',
            'fcstd',
            'sldprt', 'sldasm', 'slddrw',
            'catpart', 'catproduct', 'catdrawing', 'cgr',
            'ipt', 'iam', 'idw',
            'prt',
            'x_t', 'x_b', 'xmt_txt', 'xmt_bin', 'p_b', 'xmp_bin', 'p_t', 'xmp_txt',
            'sat', 'sab', 'asat', 'asab',
            'jt', 'xcgm',
            'model', 'exp', 'par', 'psm', '3dxml', 'vda', '3dm',
            'asm', 'session',
        }
        if ext in cad_exts:
            from .services.cad_thumbnail import generate_thumbnail_background

            # Check for cached thumbnail first — instant if available
            thumb_cache = dms_store.PREVIEW_DIR / f"{file_id}_thumb.png"
            if thumb_cache.exists() and thumb_cache.stat().st_size > 100:
                return Response(
                    content=thumb_cache.read_bytes(),
                    media_type="image/png",
                )

            # Not cached yet — trigger background generation and return 404
            # so the frontend can show a placeholder and retry shortly.
            generate_thumbnail_background(file_id, fb.ext, abs_path)
            raise HTTPException(status_code=404, detail="Thumbnail not ready yet")

        raise HTTPException(status_code=400, detail=f"Thumbnail not supported for .{ext} files")
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Thumbnail generation failed for file %s", file_id)
        raise HTTPException(status_code=500, detail="Could not generate thumbnail") from exc
    finally:
        db.close()


@app.post("/dms/pdf-split-preview")
async def dms_pdf_split_preview(file: UploadFile = File(...)):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    content = await file.read()
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported for splitting")
    try:
        info = dms_store.pdf_page_info(content)
        return info
    except Exception as exc:
        logger.exception("PDF split preview failed")
        raise HTTPException(status_code=500, detail=f"PDF preview failed: {exc}") from exc


@app.post("/dms/pdf-split-commit")
async def dms_pdf_split_commit(
    file: UploadFile = File(...),
    project_code: str = Form("SANDBOX"),
    number: str = Form(...),
    title: str = Form(...),
    rev_code: str = Form("A"),
    created_by: str = Form("api"),
    mode: str = Form("separate"),
    page_indices: str = Form(""),  # comma-separated, e.g. "0,1,3"
    rotations: str = Form(""),  # JSON dict {page_index: degrees}
    current_user: dict = Depends(auth_service.require_auth if _HAS_AUTH else lambda: {"sub": "api"}),
):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    content = await file.read()
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported for splitting")
    import json
    indices = [int(x.strip()) for x in page_indices.split(",") if x.strip().isdigit()]
    if not indices:
        raise HTTPException(status_code=400, detail="No valid page indices provided")
    rot_dict = {}
    if rotations:
        try:
            rot_dict = {int(k): int(v) for k, v in json.loads(rotations).items()}
        except (json.JSONDecodeError, ValueError):
            pass
    db = dms_store.get_session()
    try:
        items = dms_store.commit_pdf_split(
            db=db,
            pdf_bytes=content,
            page_indices=indices,
            rotations=rot_dict,
            org_name=os.environ.get("DRAWSYNC_DMS_ORG", "Default"),
            project_code=project_code,
            project_name=project_code,
            base_number=number,
            base_title=title,
            rev_code=rev_code,
            created_by=current_user.get("sub", created_by) if current_user else created_by,
            mode=mode,
        )
        return {
            "created_count": len(items),
            "documents": [{"id": d.id, "number": d.number, "title": d.title} for d, r, f in items],
        }
    except Exception as exc:
        db.rollback()
        logger.exception("PDF split commit failed")
        raise HTTPException(status_code=500, detail=f"Split failed: {exc}") from exc
    finally:
        db.close()


@app.get("/dms/preview-2d/{file_id}")
async def dms_preview_2d(file_id: int):
    """Render a 2D CAD file (DXF) to SVG for viewing in the browser.
    For DWG/GXW and other unsupported 2D formats, returns a placeholder image.
    """
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        fb = db.query(dms_store.FileBlob).filter_by(id=file_id).first()
        if not fb:
            raise HTTPException(status_code=404, detail="File not found")
        abs_path = PROJECT_ROOT / fb.storage_path
        if not abs_path.exists():
            raise HTTPException(status_code=404, detail="Blob missing on disk")
        ext = (fb.ext or "").lower().lstrip('.')
        original_ext = ext

        # ── DWG: convert to DXF via ODA File Converter, then render as DXF ──
        render_path = abs_path
        if ext == 'dwg':
            dxf_converted = dms_store.convert_dwg_to_dxf(file_id, abs_path)
            if dxf_converted:
                render_path = dxf_converted
                ext = 'dxf'
            else:
                logger.warning("DWG→DXF conversion unavailable for file %s; falling back to placeholder", file_id)

        if ext == 'dxf':
            # Check for cached PDF
            pdf_cache = dms_store.PREVIEW_DIR / f"{file_id}_2d.pdf"
            if pdf_cache.exists() and pdf_cache.stat().st_size > 100:
                return Response(content=pdf_cache.read_bytes(), media_type="application/pdf")

            # Use ezdxf + matplotlib to render DXF → PDF
            try:
                import ezdxf
                from ezdxf.bbox import extents as bbox_extents
                from ezdxf.addons.drawing import RenderContext, Frontend
                from ezdxf.addons.drawing.config import Configuration, LinePolicy, ColorPolicy, BackgroundPolicy, LineweightPolicy
                from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
                import matplotlib
                matplotlib.use('Agg')
                import matplotlib.pyplot as plt

                doc = ezdxf.readfile(str(render_path))
                msp = doc.modelspace()

                # Calculate actual drawing extents from modelspace
                ext = bbox_extents(msp)
                if ext.has_data:
                    draw_w = ext.extmax.x - ext.extmin.x
                    draw_h = ext.extmax.y - ext.extmin.y
                    min_x, min_y = ext.extmin.x, ext.extmin.y
                    max_x, max_y = ext.extmax.x, ext.extmax.y
                else:
                    draw_w, draw_h = 594.0, 420.0  # A2 fallback
                    min_x, min_y, max_x, max_y = 0, 0, draw_w, draw_h

                # Match figure aspect ratio to drawing aspect ratio
                aspect = draw_w / draw_h if draw_h > 0 else 1.4
                if aspect >= 1:
                    fig_w, fig_h = 24, 24 / aspect
                else:
                    fig_w, fig_h = 24 * aspect, 24

                fig, ax = plt.subplots(1, 1, figsize=(fig_w, fig_h), dpi=200)
                ax.set_facecolor('white')
                fig.set_facecolor('white')

                # Configure rendering for best quality
                ctx = RenderContext(doc)
                config = Configuration(
                    lineweight_scaling=2.0,
                    min_lineweight=0.5,
                    line_policy=LinePolicy.ACCURATE,
                    color_policy=ColorPolicy.COLOR,
                    background_policy=BackgroundPolicy.CUSTOM,
                    custom_bg_color='#ffffff',
                    custom_fg_color='#000000',
                    lineweight_policy=LineweightPolicy.ABSOLUTE,
                    show_defpoints=False,
                    min_dash_length=0.2,
                    circle_approximation_count=128,
                )
                out = MatplotlibBackend(ax)
                Frontend(ctx, out, config=config).draw_layout(msp)
                ax.set_aspect('equal')
                ax.axis('off')

                # Crop to drawing extents with small padding
                pad_x = draw_w * 0.02
                pad_y = draw_h * 0.02
                ax.set_xlim(min_x - pad_x, max_x + pad_x)
                ax.set_ylim(min_y - pad_y, max_y + pad_y)

                # Post-process: ensure all lines are visible with minimum width
                for line in ax.get_lines():
                    if line.get_linewidth() < 1.2:
                        line.set_linewidth(1.2)
                    if line.get_color() in ('none', 'w', 'white', '#ffffff', '#FFFFFF'):
                        line.set_color('black')
                for collection in ax.collections:
                    if collection.get_linewidth() is not None:
                        lw = collection.get_linewidth()
                        if isinstance(lw, (list, tuple)):
                            collection.set_linewidth([max(1.2, w) for w in lw])
                        elif lw < 1.2:
                            collection.set_linewidth(1.2)
                    # Force dark edge colors
                    ec = collection.get_edgecolor()
                    if ec is not None and len(ec) > 0:
                        import numpy as np
                        ec_arr = np.atleast_2d(ec)
                        for i in range(len(ec_arr)):
                            r, g, b = ec_arr[i][0], ec_arr[i][1], ec_arr[i][2]
                            if r > 0.9 and g > 0.9 and b > 0.9:
                                ec_arr[i] = [0, 0, 0, ec_arr[i][3] if len(ec_arr[i]) > 3 else 1]
                        collection.set_edgecolor(ec_arr)

                # Set font sizes for all text elements
                for text in ax.texts:
                    if text.get_fontsize() < 8:
                        text.set_fontsize(8)

                fig.tight_layout(pad=0.1)
                buf = io.BytesIO()
                fig.savefig(buf, format='pdf', bbox_inches='tight', pad_inches=0.05,
                            facecolor='white', edgecolor='none')
                plt.close(fig)
                pdf_bytes = buf.getvalue()
                pdf_cache.write_bytes(pdf_bytes)
                logger.info("2D DXF PDF rendered for file %s (%s bytes, extents %.0fx%.0f)",
                            file_id, len(pdf_bytes), draw_w, draw_h)
                return Response(content=pdf_bytes, media_type="application/pdf")
            except Exception as exc:
                logger.exception("DXF PDF rendering failed for file %s", file_id)
                # Fall through to placeholder

        # For DWG, GXW, or failed DXF: generate 2D placeholder
        from .services.cad_thumbnail import render_2d_cad_placeholder
        placeholder_cache = dms_store.PREVIEW_DIR / f"{file_id}_2d_placeholder.png"
        if placeholder_cache.exists() and placeholder_cache.stat().st_size > 100:
            return Response(content=placeholder_cache.read_bytes(), media_type="image/png")
        try:
            png_bytes = render_2d_cad_placeholder(original_ext)
            placeholder_cache.write_bytes(png_bytes)
            return Response(content=png_bytes, media_type="image/png")
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"2D preview failed: {exc}") from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("2D preview failed for file %s", file_id)
        raise HTTPException(status_code=500, detail=f"2D preview failed: {exc}") from exc
    finally:
        db.close()


@app.get("/dms/preview/{file_id}")
async def dms_preview(file_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        fb = db.query(dms_store.FileBlob).filter_by(id=file_id).first()
        if not fb:
            raise HTTPException(status_code=404, detail="File not found")
        abs_path = PROJECT_ROOT / fb.storage_path
        if not abs_path.exists():
            raise HTTPException(status_code=404, detail="Blob missing on disk")
        ext = fb.ext or ""
        ext_lower = ext.lower().lstrip('.')

        supported_formats = (
            'stl', 'obj', 'ply', '3mf', 'amf', 'dae',       # mesh
            'step', 'stp', 'stpz', 'iges', 'igs', 'brep',   # BREP / exchange
            'fcstd',                                          # FreeCAD
            'sldprt', 'sldasm', 'slddrw',                    # SolidWorks
            'catpart', 'catproduct', 'catdrawing', 'cgr',    # CATIA
            'ipt', 'iam', 'idw',                             # Inventor
            'prt',                                            # NX
            'x_t', 'x_b', 'xmt_txt', 'xmt_bin',              # Parasolid
            'p_b', 'xmp_bin', 'p_t', 'xmp_txt',              # Parasolid variants
            'sat', 'sab', 'asat', 'asab',                    # ACIS
            'jt', 'xcgm',                                     # JT / XCGM
            'model', 'exp',                                   # CATIA V4
            'par', 'psm',                                     # Solid Edge
            '3dxml',                                          # 3DXML
            'vda',                                            # VDA-FS
            '3dm',                                            # Rhino
            'asm', 'session',                                 # Pro/E, NX assembly
        )
        if ext_lower not in supported_formats:
            raise HTTPException(status_code=400, detail=f"Preview not supported for file type: {ext}")

        try:
            preview_path = dms_store.get_or_create_preview(fb.id, ext, abs_path)
        except Exception as exc:
            logger.exception("CAD preview conversion failed for file %s", file_id)
            raise HTTPException(status_code=500, detail=f"Preview conversion failed: {exc}") from exc

        if not preview_path or not preview_path.exists():
            raise HTTPException(status_code=500, detail="Preview conversion failed")

        return FileResponse(path=str(preview_path), media_type="model/stl", headers={"Content-Disposition": "inline"})
    finally:
        db.close()


@app.get("/dms/preview/{file_id}/assembly")
async def dms_preview_assembly(file_id: int):
    """Return assembly parts as a JSON list with individual STL URLs.
    Each part is exported as a separate STL for multi-part viewer rendering.
    """
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        fb = db.query(dms_store.FileBlob).filter_by(id=file_id).first()
        if not fb:
            raise HTTPException(status_code=404, detail="File not found")
        abs_path = PROJECT_ROOT / fb.storage_path
        if not abs_path.exists():
            raise HTTPException(status_code=404, detail="Blob missing on disk")
        ext = fb.ext or ""
        ext_lower = ext.lower().lstrip('.')
        supported_formats = ('stl', 'step', 'stp', 'fcstd', 'iges', 'igs',
                             'catpart', 'catproduct', 'sldprt', 'sldasm', 'ipt', 'iam', 'prt')
        if ext_lower not in supported_formats:
            raise HTTPException(status_code=400, detail=f"Preview not supported for file type: {ext}")
        try:
            parts = dms_store.get_or_create_assembly_parts(fb.id, ext, abs_path)
        except Exception as exc:
            logger.exception("Assembly part conversion failed for file %s", file_id)
            raise HTTPException(status_code=500, detail=f"Assembly conversion failed: {exc}") from exc
        return {
            "file_id": file_id,
            "ext": ext_lower,
            "parts": [
                {
                    "name": p["name"],
                    "index": p["index"],
                    "stl_url": f"{API_BASE_URL}/dms/preview-part/{file_id}/{p['index']}",
                }
                for p in parts
            ],
        }
    finally:
        db.close()


@app.get("/dms/preview/{file_id}/glb")
async def dms_preview_glb(file_id: int, refresh: bool = False):
    """Return the assembly as a single GLB file with per-part hierarchy,
    colors, and positions preserved. This is the preferred format for
    browser-based assembly viewing (smaller, faster, and more correct
    than fetching individual STLs and re-assembling them in JS).

    Query params:
      refresh=true — clear cached parts and re-generate from source.
                     Use after algorithm fixes or when parts are missing.
    """
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        fb = db.query(dms_store.FileBlob).filter_by(id=file_id).first()
        if not fb:
            raise HTTPException(status_code=404, detail="File not found")
        abs_path = PROJECT_ROOT / fb.storage_path
        if not abs_path.exists():
            raise HTTPException(status_code=404, detail="Blob missing on disk")
        ext = fb.ext or ""
        ext_lower = ext.lower().lstrip('.')
        supported_formats = ('stl', 'step', 'stp', 'fcstd', 'iges', 'igs',
                             'catpart', 'catproduct', 'sldprt', 'sldasm', 'ipt', 'iam', 'prt')
        if ext_lower not in supported_formats:
            raise HTTPException(status_code=400, detail=f"Preview not supported for file type: {ext}")
        try:
            if refresh:
                # Clear cached parts and merged STL to force re-generation
                parts_dir = dms_store.PREVIEW_DIR / f"{fb.id}_parts"
                if parts_dir.exists():
                    import shutil
                    shutil.rmtree(str(parts_dir), ignore_errors=True)
                    logger.info("Cleared cached parts for file %s (refresh=true)", file_id)
                merged_stl = dms_store.PREVIEW_DIR / f"{fb.id}.stl"
                merged_stl.unlink(missing_ok=True)
            parts = dms_store.get_or_create_assembly_parts(fb.id, ext, abs_path)
        except Exception as exc:
            logger.exception("Assembly part conversion failed for file %s", file_id)
            raise HTTPException(status_code=500, detail=f"Assembly conversion failed: {exc}") from exc

        # Build a GLB from the individual STL parts using trimesh
        import trimesh
        import numpy as np

        # Color palette: assemblies use semantic colors per part name,
        # single parts get a neutral CAD-gray that looks clean in model-viewer.
        is_assembly = ext_lower in ('catproduct', 'sldasm', 'iam') and len(parts) > 1

        def _part_color(name: str) -> list:
            if not is_assembly:
                return [168, 176, 188, 255]      # neutral CAD gray for single parts
            key = (name or '').lower()
            if 'middle' in key or 'sun' in key:
                return [160, 139, 45, 255]      # brass/gold
            if 'gear_1' in key or 'ring' in key or 'union' in key:
                return [63, 65, 71, 255]         # graphite-gray
            return [111, 48, 56, 255]            # dark red-brown

        scene = trimesh.Scene()
        used_node_names = set()
        skipped = 0
        for p in parts:
            stl_path = Path(p["stl_path"])
            if not stl_path.exists():
                logger.warning("GLB export: part STL missing: %s (name=%s)", stl_path, p.get("name"))
                skipped += 1
                continue
            try:
                # Try loading as a single mesh first; fall back to scene
                # (some STLs from eDrawings contain multiple disconnected bodies)
                loaded = trimesh.load(str(stl_path))
                meshes_to_add = []
                if hasattr(loaded, 'faces') and len(loaded.faces) > 0:
                    meshes_to_add = [loaded]
                elif hasattr(loaded, 'geometry') and len(loaded.geometry) > 0:
                    # Multi-body STL — split into individual meshes
                    meshes_to_add = list(loaded.geometry.values())
                    logger.info("GLB export: %s contains %d sub-meshes",
                                stl_path.name, len(meshes_to_add))
                else:
                    logger.warning("GLB export: part %s has no geometry", stl_path.name)
                    skipped += 1
                    continue

                for sub_idx, mesh in enumerate(meshes_to_add):
                    if mesh is None or len(mesh.faces) == 0:
                        skipped += 1
                        continue
                    # Ensure normals are computed — STL files don't always
                    # carry valid normals, and the three-cad-viewer needs them
                    # to render properly (without normals, the viewer shows blank)
                    try:
                        mesh.merge_vertices()
                        mesh.fix_normals()
                        # trimesh's Scene GLB exporter does NOT automatically
                        # include vertex normals.  We must store them explicitly
                        # in vertex_attributes for them to appear in the GLB.
                        mesh.vertex_attributes['vertex_normals'] = mesh.vertex_normals
                    except Exception:
                        pass
                    # Apply per-part face colors
                    mesh.visual.face_colors = np.tile(_part_color(p["name"]), (len(mesh.faces), 1))
                    # Ensure unique node name — trimesh Scene will silently
                    # overwrite geometry if two nodes share the same name
                    node_name = p["name"]
                    if len(meshes_to_add) > 1:
                        node_name = f"{p['name']}_sub{sub_idx}"
                    base_name = node_name
                    suffix = 1
                    while node_name in used_node_names:
                        node_name = f"{base_name}_{suffix}"
                        suffix += 1
                    used_node_names.add(node_name)
                    scene.add_geometry(mesh, node_name=node_name)
            except Exception as e:
                logger.warning("GLB export: failed to load part %s: %s", stl_path, e)
                skipped += 1
                continue

        total_parts = len(scene.geometry)
        if total_parts == 0:
            raise HTTPException(
                status_code=500,
                detail=f"No geometry could be loaded for GLB export ({skipped} parts skipped)",
            )

        # Export GLB
        glb_bytes = scene.export(file_type='glb')
        logger.info("GLB exported for file %s: %d parts, %d bytes (%d skipped)",
                    file_id, total_parts, len(glb_bytes), skipped)
        return Response(
            content=glb_bytes,
            media_type="model/gltf-binary",
            headers={"Content-Disposition": f"inline; filename=assembly_{file_id}.glb"},
        )
    finally:
        db.close()


@app.get("/dms/preview-image/{file_id}")
async def dms_preview_image(file_id: int):
    """Render a large PNG image of a 3D CAD file for fallback display.

    Uses the cached STL preview (if available) and renders it with trimesh + PIL
    at 800x600 resolution. This is used by the frontend when the interactive 3D
    viewer fails to load (e.g. corrupt/unsupported mesh data).
    """
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        fb = db.query(dms_store.FileBlob).filter_by(id=file_id).first()
        if not fb:
            raise HTTPException(status_code=404, detail="File not found")
        abs_path = PROJECT_ROOT / fb.storage_path
        if not abs_path.exists():
            raise HTTPException(status_code=404, detail="Blob missing on disk")
        ext = (fb.ext or "").lower().lstrip('.')

        # Check for cached large preview image
        img_cache = dms_store.PREVIEW_DIR / f"{file_id}_preview.png"
        if img_cache.exists() and img_cache.stat().st_size > 100:
            return Response(content=img_cache.read_bytes(), media_type="image/png")

        # For 2D CAD files, redirect to the 2D preview endpoint
        from .services.cad_thumbnail import _2D_CAD_EXTS
        if ext in _2D_CAD_EXTS:
            # Use the 2D placeholder as fallback
            from .services.cad_thumbnail import render_2d_cad_placeholder
            try:
                png_bytes = render_2d_cad_placeholder(ext, size=(800, 600))
                img_cache.write_bytes(png_bytes)
                return Response(content=png_bytes, media_type="image/png")
            except Exception as exc:
                raise HTTPException(status_code=500, detail=f"2D preview image failed: {exc}") from exc

        # For 3D CAD files: use the cached STL preview
        stl_path = dms_store.PREVIEW_DIR / f"{file_id}.stl"
        if not stl_path.exists() or stl_path.stat().st_size < 100:
            # Try to generate the STL preview
            try:
                stl_path = dms_store.get_or_create_preview(fb.id, ext, abs_path)
            except Exception as exc:
                logger.warning("STL preview generation failed for preview-image %s: %s", file_id, exc)
                raise HTTPException(status_code=500, detail="Could not generate preview image") from exc

        if not stl_path or not stl_path.exists():
            raise HTTPException(status_code=500, detail="No STL preview available for rendering")

        from .services.cad_thumbnail import render_cad_thumbnail
        png_bytes = render_cad_thumbnail(stl_path, size=(800, 600))
        if png_bytes is None:
            raise HTTPException(status_code=500, detail="Thumbnail rendering failed")

        img_cache.write_bytes(png_bytes)
        logger.info("Preview image rendered for file %s (%s bytes)", file_id, len(png_bytes))
        return Response(content=png_bytes, media_type="image/png")
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Preview image failed for file %s", file_id)
        raise HTTPException(status_code=500, detail=f"Preview image failed: {exc}") from exc
    finally:
        db.close()


async def dms_preview_part(file_id: int, part_index: int, simplified: bool = True):
    """Serve an individual STL part from an assembly.
    By default serves a simplified (convex-hull-decimated) version for large
    parts to keep browser memory usage manageable. Pass ?simplified=false
    for the full-fidelity STL.
    """
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    parts_dir = dms_store.PREVIEW_DIR / f"{file_id}_parts"
    stl_path = parts_dir / f"part_{part_index}.stl"
    if not stl_path.exists():
        raise HTTPException(status_code=404, detail="Part STL not found")

    if simplified:
        from .services.stl_simplify import simplify_stl
        simplified_dir = dms_store.PREVIEW_DIR / f"{file_id}_parts_simplified"
        simplified_dir.mkdir(parents=True, exist_ok=True)
        simplified_path = simplified_dir / f"part_{part_index}.stl"
        if not simplified_path.exists() or simplified_path.stat().st_size < 100:
            try:
                simplify_stl(stl_path, simplified_path)
            except Exception:
                logger.exception("STL simplification failed for part %s/%s", file_id, part_index)
        if simplified_path.exists() and simplified_path.stat().st_size > 100:
            stl_path = simplified_path

    return FileResponse(path=str(stl_path), media_type="model/stl", headers={"Content-Disposition": "inline"})


@app.get("/dms/status")
async def dms_status():
    return {
        "enabled": _HAS_DMS,
        "error": _DMS_ERROR,
    }


# 3D CAD file extensions (must match thumbnail endpoint logic)
_3D_CAD_EXTS = {
    'stl', 'obj', 'ply', '3mf', 'amf', 'dae',
    'step', 'stp', 'stpz', 'iges', 'igs', 'brep', 'fcstd',
    'sldprt', 'sldasm', 'slddrw',
    'catpart', 'catproduct', 'catdrawing', 'cgr',
    'ipt', 'iam', 'idw', 'prt',
    'x_t', 'x_b', 'xmt_txt', 'xmt_bin', 'p_b', 'xmp_bin', 'p_t', 'xmp_txt',
    'sat', 'sab', 'asat', 'asab', 'jt', 'xcgm',
    'model', 'exp', 'par', 'psm', '3dxml', 'vda', '3dm',
    'asm', 'session',
}


@app.get("/dms/documents/3d")
async def dms_documents_3d():
    """Return all documents with 3D CAD file types across all projects."""
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        docs = db.query(dms_store.Document).order_by(dms_store.Document.created_at.desc()).all()
        projects_cache = {}
        out = []
        for d in docs:
            latest = d.revisions[-1] if d.revisions else None
            if not latest or not latest.file_blob:
                continue
            ext = (latest.file_blob.ext or "").lower().lstrip(".")
            if ext not in _3D_CAD_EXTS:
                continue
            # Cache project lookup
            if d.project_id not in projects_cache:
                proj = db.query(dms_store.Project).filter_by(id=d.project_id).first()
                projects_cache[d.project_id] = proj
            proj = projects_cache.get(d.project_id)
            out.append({
                "id": d.id,
                "number": d.number,
                "title": d.title,
                "drawing_type": d.drawing_type or "",
                "status": d.status or "Draft",
                "project_id": d.project_id,
                "project_code": proj.code if proj else "",
                "project_name": proj.name if proj else "",
                "part_id": d.part_id,
                "file_id": latest.file_blob_id,
                "ext": ext,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            })
        return {"documents": out, "count": len(out)}
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Mayo-inspired CAD format conversion endpoints
# ---------------------------------------------------------------------------

@app.post("/cad/convert")
async def cad_convert(payload: dict):
    """Convert a DMS file to another CAD format (Mayo CLI-inspired).

    Body: { "file_id": int, "target_format": "stl|step|iges|obj|ply", "precision": float }
    Returns: { "file_id", "target_format", "download_url", "filename" }
    """
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    file_id = payload.get("file_id")
    target_format = payload.get("target_format", "").lower().lstrip('.')
    precision = float(payload.get("precision", 0.1))
    if not file_id:
        raise HTTPException(status_code=400, detail="file_id is required")
    if target_format not in dms_store.CONVERT_TARGETS:
        raise HTTPException(status_code=400, detail=f"Unsupported target format: {target_format}")

    db = dms_store.get_session()
    try:
        fb = db.query(dms_store.FileBlob).filter_by(id=file_id).first()
        if not fb:
            raise HTTPException(status_code=404, detail="File not found")
        abs_path = PROJECT_ROOT / fb.storage_path
        if not abs_path.exists():
            raise HTTPException(status_code=404, detail="Blob missing on disk")
        src_ext = (fb.ext or "").lower().lstrip('.')
        if src_ext not in dms_store.CONVERTIBLE_FORMATS:
            raise HTTPException(status_code=400, detail=f"Cannot convert .{src_ext} files")

        try:
            out_path = dms_store.convert_file(abs_path, src_ext, target_format, precision=precision)
        except Exception as exc:
            logger.exception("CAD conversion failed for file %s -> %s", file_id, target_format)
            raise HTTPException(status_code=500, detail=f"Conversion failed: {exc}") from exc

        filename = out_path.name
        return {
            "file_id": file_id,
            "target_format": target_format,
            "filename": filename,
            "download_url": f"http://127.0.0.1:8100/cad/convert-download/{filename}",
        }
    finally:
        db.close()


@app.get("/cad/convert-download/{filename}")
async def cad_convert_download(filename: str):
    """Download a converted CAD file."""
    conv_dir = dms_store.PREVIEW_DIR / 'conversions'
    file_path = conv_dir / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Converted file not found")
    media_types = {
        'stl': 'model/stl',
        'step': 'application/step',
        'stp': 'application/step',
        'iges': 'application/iges',
        'igs': 'application/iges',
        'obj': 'model/obj',
        'ply': 'application/ply',
    }
    ext = file_path.suffix.lower().lstrip('.')
    mt = media_types.get(ext, 'application/octet-stream')
    return FileResponse(path=str(file_path), media_type=mt,
                        headers={"Content-Disposition": f"attachment; filename={filename}"})


# ---------------------------------------------------------------------------
# Customer CRUD endpoints (Level 1)
# ---------------------------------------------------------------------------

@app.get("/dms/customers")
async def dms_customers(page: int = 1, per_page: int = 0):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        query = db.query(dms_store.Customer)
        total = query.count()
        if per_page > 0:
            customers = query.offset((page - 1) * per_page).limit(per_page).all()
        else:
            customers = query.all()
        out = []
        for c in customers:
            project_count = db.query(dms_store.Project).filter_by(customer_id=c.id).count()
            out.append({
                "id": c.id,
                "name": c.name,
                "address": c.address or "",
                "contact_person": c.contact_person or "",
                "contact_email": c.contact_email or "",
                "contact_phone": c.contact_phone or "",
                "project_count": project_count,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            })
        return {"customers": out, "pagination": {"page": page, "per_page": per_page, "total": total}}
    finally:
        db.close()


@app.get("/dms/customers/{customer_id}")
async def dms_customer_detail(customer_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        c = db.query(dms_store.Customer).filter_by(id=customer_id).first()
        if not c:
            raise HTTPException(status_code=404, detail="Customer not found")
        projects = db.query(dms_store.Project).filter_by(customer_id=c.id).all()
        return {
            "id": c.id,
            "name": c.name,
            "address": c.address or "",
            "contact_person": c.contact_person or "",
            "contact_email": c.contact_email or "",
            "contact_phone": c.contact_phone or "",
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            "projects": [
                {"id": p.id, "code": p.code, "name": p.name, "status": p.status or "Before quotation",
                 "delivery_date": p.delivery_date.isoformat() if p.delivery_date else None,
                 "document_count": len(p.documents) if p.documents else 0}
                for p in projects
            ],
        }
    finally:
        db.close()


@app.post("/dms/customers")
async def dms_create_customer(payload: dict):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Customer name is required")
    db = dms_store.get_session()
    try:
        cust = dms_store.Customer(
            name=name,
            address=payload.get("address", ""),
            contact_person=payload.get("contact_person", ""),
            contact_email=payload.get("contact_email", ""),
            contact_phone=payload.get("contact_phone", ""),
        )
        db.add(cust)
        db.commit()
        db.refresh(cust)
        return {"ok": True, "customer": {
            "id": cust.id, "name": cust.name, "address": cust.address or "",
            "contact_person": cust.contact_person or "", "contact_email": cust.contact_email or "",
            "contact_phone": cust.contact_phone or "", "project_count": 0,
            "created_at": cust.created_at.isoformat() if cust.created_at else None,
        }}
    except Exception as exc:
        db.rollback()
        logger.exception("Create customer failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.put("/dms/customers/{customer_id}")
async def dms_update_customer(customer_id: int, payload: dict):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        cust = db.query(dms_store.Customer).filter_by(id=customer_id).first()
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")
        if "name" in payload and payload["name"].strip():
            cust.name = payload["name"].strip()
        if "address" in payload:
            cust.address = payload.get("address", "")
        if "contact_person" in payload:
            cust.contact_person = payload.get("contact_person", "")
        if "contact_email" in payload:
            cust.contact_email = payload.get("contact_email", "")
        if "contact_phone" in payload:
            cust.contact_phone = payload.get("contact_phone", "")
        db.commit()
        db.refresh(cust)
        project_count = db.query(dms_store.Project).filter_by(customer_id=cust.id).count()
        return {"ok": True, "customer": {
            "id": cust.id, "name": cust.name, "address": cust.address or "",
            "contact_person": cust.contact_person or "", "contact_email": cust.contact_email or "",
            "contact_phone": cust.contact_phone or "", "project_count": project_count,
            "created_at": cust.created_at.isoformat() if cust.created_at else None,
            "updated_at": cust.updated_at.isoformat() if cust.updated_at else None,
        }}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Update customer failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.delete("/dms/customers/{customer_id}")
async def dms_delete_customer(customer_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        cust = db.query(dms_store.Customer).filter_by(id=customer_id).first()
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")
        project_count = db.query(dms_store.Project).filter_by(customer_id=cust.id).count()
        if project_count > 0:
            raise HTTPException(status_code=409, detail="Cannot delete customer with existing projects")
        db.delete(cust)
        db.commit()
        return {"ok": True}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Delete customer failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.get("/dms/customers/{customer_id}/projects")
async def dms_customer_projects(customer_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        cust = db.query(dms_store.Customer).filter_by(id=customer_id).first()
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")
        projects = db.query(dms_store.Project).filter_by(customer_id=cust.id).all()
        orgs = {o.id: o for o in db.query(dms_store.Organization).all()}
        return {
            "customer": {"id": cust.id, "name": cust.name},
            "projects": [
                _project_to_dict(p, orgs.get(p.org_id).name if orgs.get(p.org_id) else None, db=db)
                for p in projects
            ]
        }
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Part CRUD endpoints (Level 2)
# ---------------------------------------------------------------------------

@app.get("/dms/projects/{project_id}/parts")
async def dms_project_parts(project_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        proj = db.query(dms_store.Project).filter_by(id=project_id).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        parts = db.query(dms_store.Part).filter_by(project_id=project_id).all()
        out = []
        for pt in parts:
            doc_count = db.query(dms_store.Document).filter_by(part_id=pt.id).count()
            out.append({
                "id": pt.id,
                "project_id": pt.project_id,
                "part_number": pt.part_number,
                "part_name": pt.part_name,
                "material": pt.material or "",
                "quantity": pt.quantity,
                "status": pt.status or "Draft",
                "notes": pt.notes or "",
                "document_count": doc_count,
                "created_at": pt.created_at.isoformat() if pt.created_at else None,
                "updated_at": pt.updated_at.isoformat() if pt.updated_at else None,
            })
        return {"parts": out, "project": {"id": proj.id, "code": proj.code, "name": proj.name}}
    finally:
        db.close()


@app.get("/dms/projects/{project_id}/documents")
async def dms_project_documents(project_id: int):
    """List all project documents grouped by document category."""
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        proj = db.query(dms_store.Project).filter_by(id=project_id).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        docs = db.query(dms_store.Document).filter_by(project_id=project_id).order_by(dms_store.Document.created_at.desc()).all()
        parts_cache = {pt.id: pt for pt in db.query(dms_store.Part).filter_by(project_id=project_id).all()}
        grouped = {}
        for d in docs:
            dtype = d.drawing_type or "Other"
            latest = d.revisions[-1] if d.revisions else None
            pt = parts_cache.get(d.part_id) if d.part_id else None
            grouped.setdefault(dtype, []).append({
                "id": d.id,
                "number": d.number,
                "title": d.title,
                "drawing_type": d.drawing_type or "",
                "status": d.status,
                "owner": d.owner,
                "rev_count": len(d.revisions),
                "latest_rev": latest.rev_code if latest else None,
                "latest_file_id": latest.file_blob_id if latest else None,
                "latest_ext": latest.file_blob.ext if latest and latest.file_blob else "",
                "created_at": d.created_at.isoformat() if d.created_at else None,
                "part_id": d.part_id,
                "part_number": pt.part_number if pt else "",
                "part_name": pt.part_name if pt else "",
            })
        return {
            "project": {"id": proj.id, "code": proj.code, "name": proj.name},
            "groups": grouped,
        }
    finally:
        db.close()


@app.get("/dms/projects/{project_id}/overview")
async def dms_project_overview(project_id: int):
    """Return project overview: discipline breakdown, part completion, document status, recent uploads."""
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        proj = db.query(dms_store.Project).filter_by(id=project_id).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        cust_name = ""
        if proj.customer_id:
            cust_obj = db.query(dms_store.Customer).filter_by(id=proj.customer_id).first()
            cust_name = cust_obj.name if cust_obj else (proj.customer or "")
        docs = db.query(dms_store.Document).filter_by(project_id=project_id).order_by(dms_store.Document.created_at.desc()).all()
        parts = db.query(dms_store.Part).filter_by(project_id=project_id).all()
        parts_with_docs = set()
        disciplines = {
            "machine": {"total": 0, "draft": 0, "in_review": 0, "released": 0},
            "tooling": {"total": 0, "draft": 0, "in_review": 0, "released": 0},
            "electrical": {"total": 0, "draft": 0, "in_review": 0, "released": 0},
        }
        doc_status = {"total": 0, "draft": 0, "in_review": 0, "released": 0}
        for d in docs:
            if d.part_id:
                parts_with_docs.add(d.part_id)
            dt = (d.drawing_type or "").lower()
            disc_key = None
            if dt.startswith("machine"):
                disc_key = "machine"
            elif dt.startswith("tooling"):
                disc_key = "tooling"
            elif dt.startswith("electrical"):
                disc_key = "electrical"
            status_key = (d.status or "Draft").lower().replace(" ", "_")
            if status_key not in ("draft", "in_review", "released"):
                status_key = "draft"
            doc_status["total"] += 1
            doc_status[status_key] += 1
            if disc_key:
                disciplines[disc_key]["total"] += 1
                disciplines[disc_key][status_key] += 1
        parts_cache = {pt.id: pt for pt in parts}
        recent_uploads = []
        for d in docs[:8]:
            latest = d.revisions[-1] if d.revisions else None
            pt = parts_cache.get(d.part_id) if d.part_id else None
            recent_uploads.append({
                "id": d.id,
                "number": d.number,
                "title": d.title,
                "drawing_type": d.drawing_type or "",
                "status": d.status or "Draft",
                "part_name": pt.part_name if pt else "",
                "part_number": pt.part_number if pt else "",
                "created_at": d.created_at.isoformat() if d.created_at else None,
                "latest_ext": latest.file_blob.ext if latest and latest.file_blob else "",
                "latest_file_id": latest.file_blob_id if latest else None,
            })
        return {
            "project": {
                "id": proj.id, "code": proj.code, "name": proj.name,
                "customer": cust_name, "status": proj.status or "Before quotation",
                "image_file_id": proj.image_file_id,
                "image_file_ext": proj.image_file.ext if proj.image_file else "",
            },
            "disciplines": disciplines,
            "parts": {
                "total": len(parts),
                "with_docs": len(parts_with_docs),
                "without_docs": len(parts) - len(parts_with_docs),
            },
            "documents": doc_status,
            "recent_uploads": recent_uploads,
        }
    finally:
        db.close()


@app.get("/dms/parts/{part_id}")
async def dms_part_detail(part_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        pt = db.query(dms_store.Part).filter_by(id=part_id).first()
        if not pt:
            raise HTTPException(status_code=404, detail="Part not found")
        docs = db.query(dms_store.Document).filter_by(part_id=pt.id).all()
        doc_list = []
        for d in docs:
            latest = d.revisions[-1] if d.revisions else None
            doc_list.append({
                "id": d.id, "number": d.number, "title": d.title,
                "drawing_type": d.drawing_type or "",
                "status": d.status, "owner": d.owner,
                "rev_count": len(d.revisions),
                "latest_rev": latest.rev_code if latest else None,
                "latest_file_id": latest.file_blob_id if latest else None,
                "latest_ext": latest.file_blob.ext if latest and latest.file_blob else "",
                "created_at": d.created_at.isoformat() if d.created_at else None,
            })
        return {
            "part": {
                "id": pt.id, "project_id": pt.project_id,
                "part_number": pt.part_number, "part_name": pt.part_name,
                "material": pt.material or "", "quantity": pt.quantity,
                "status": pt.status or "Draft", "notes": pt.notes or "",
                "created_at": pt.created_at.isoformat() if pt.created_at else None,
            },
            "documents": doc_list,
        }
    finally:
        db.close()


@app.post("/dms/projects/{project_id}/parts")
async def dms_create_part(project_id: int, payload: dict):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    part_number = (payload.get("part_number") or "").strip()
    part_name = (payload.get("part_name") or "").strip()
    if not part_number or not part_name:
        raise HTTPException(status_code=400, detail="part_number and part_name are required")
    db = dms_store.get_session()
    try:
        proj = db.query(dms_store.Project).filter_by(id=project_id).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        existing = db.query(dms_store.Part).filter_by(project_id=project_id, part_number=part_number).first()
        if existing:
            raise HTTPException(status_code=409, detail=f"Part '{part_number}' already exists in this project")
        pt = dms_store.Part(
            project_id=project_id,
            part_number=part_number,
            part_name=part_name,
            material=payload.get("material", ""),
            quantity=payload.get("quantity", 1),
            status=payload.get("status", "Draft"),
            notes=payload.get("notes", ""),
        )
        db.add(pt)
        db.commit()
        db.refresh(pt)
        return {"ok": True, "part": {
            "id": pt.id, "project_id": pt.project_id,
            "part_number": pt.part_number, "part_name": pt.part_name,
            "material": pt.material or "", "quantity": pt.quantity,
            "status": pt.status, "notes": pt.notes or "", "document_count": 0,
            "created_at": pt.created_at.isoformat() if pt.created_at else None,
        }}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Create part failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.put("/dms/parts/{part_id}")
async def dms_update_part(part_id: int, payload: dict):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        pt = db.query(dms_store.Part).filter_by(id=part_id).first()
        if not pt:
            raise HTTPException(status_code=404, detail="Part not found")
        if "part_name" in payload and payload["part_name"].strip():
            pt.part_name = payload["part_name"].strip()
        if "material" in payload:
            pt.material = payload.get("material", "")
        if "quantity" in payload:
            pt.quantity = int(payload["quantity"]) if payload["quantity"] else 1
        if "status" in payload:
            pt.status = payload.get("status", "Draft")
        if "notes" in payload:
            pt.notes = payload.get("notes", "")
        db.commit()
        db.refresh(pt)
        doc_count = db.query(dms_store.Document).filter_by(part_id=pt.id).count()
        return {"ok": True, "part": {
            "id": pt.id, "project_id": pt.project_id,
            "part_number": pt.part_number, "part_name": pt.part_name,
            "material": pt.material or "", "quantity": pt.quantity,
            "status": pt.status, "notes": pt.notes or "", "document_count": doc_count,
            "created_at": pt.created_at.isoformat() if pt.created_at else None,
            "updated_at": pt.updated_at.isoformat() if pt.updated_at else None,
        }}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Update part failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.delete("/dms/parts/{part_id}")
async def dms_delete_part(part_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        pt = db.query(dms_store.Part).filter_by(id=part_id).first()
        if not pt:
            raise HTTPException(status_code=404, detail="Part not found")
        doc_count = db.query(dms_store.Document).filter_by(part_id=pt.id).count()
        if doc_count > 0:
            raise HTTPException(status_code=409, detail="Cannot delete part with existing documents")
        db.delete(pt)
        db.commit()
        return {"ok": True}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Delete part failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.get("/dms/parts/{part_id}/documents")
async def dms_part_documents(part_id: int):
    """List all documents for a part, grouped by drawing_type."""
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        pt = db.query(dms_store.Part).filter_by(id=part_id).first()
        if not pt:
            raise HTTPException(status_code=404, detail="Part not found")
        docs = db.query(dms_store.Document).filter_by(part_id=pt.id).all()
        grouped = {}
        for d in docs:
            dtype = d.drawing_type or "Other"
            if dtype not in grouped:
                grouped[dtype] = []
            latest = d.revisions[-1] if d.revisions else None
            grouped[dtype].append({
                "id": d.id, "number": d.number, "title": d.title,
                "status": d.status, "owner": d.owner,
                "rev_count": len(d.revisions),
                "latest_rev": latest.rev_code if latest else None,
                "latest_file_id": latest.file_blob_id if latest else None,
                "latest_ext": latest.file_blob.ext if latest and latest.file_blob else "",
                "created_at": d.created_at.isoformat() if d.created_at else None,
            })
        return {
            "part": {"id": pt.id, "part_number": pt.part_number, "part_name": pt.part_name},
            "groups": grouped,
        }
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Minimal DMS endpoints (Phase 1/2 scaffolding)
# ---------------------------------------------------------------------------

def _project_to_dict(p, org_name=None, customer_name=None, db=None):
    doc_count = len(p.documents) if p.documents else 0
    project_parts = list(p.parts) if hasattr(p, 'parts') and p.parts else []
    part_count = len(project_parts)
    project_documents = list(p.documents) if hasattr(p, 'documents') and p.documents else []
    
    if db:
        # Perform fresh queries to bypass ORM relationship caches
        doc_count = db.query(dms_store.Document).filter_by(project_id=p.id).count()
        project_parts = db.query(dms_store.Part).filter_by(project_id=p.id).all()
        part_count = len(project_parts)
        project_documents = db.query(dms_store.Document).filter_by(project_id=p.id).order_by(dms_store.Document.title).all()

    part_names = list(dict.fromkeys(doc.title for doc in project_documents if doc.title))
    document_categories = {"drawing": 0, "assembly": 0, "cad": 0}
    engineering_categories = {"machine": 0, "tooling": 0, "electrical": 0}
    for doc in project_documents:
        drawing_type = (doc.drawing_type or "").lower()
        if "assembly" in drawing_type:
            document_categories["assembly"] += 1
        elif "cad" in drawing_type:
            document_categories["cad"] += 1
        elif "drawing" in drawing_type:
            document_categories["drawing"] += 1
        if drawing_type.startswith("machine"):
            engineering_categories["machine"] += 1
        elif drawing_type.startswith("tooling"):
            engineering_categories["tooling"] += 1
        elif drawing_type.startswith("electrical"):
            engineering_categories["electrical"] += 1

    return {
        "id": p.id,
        "code": p.code,
        "name": p.name,
        "description": p.description or "",
        "status": p.status or "Before quotation",
        "customer": p.customer or "",
        "customer_id": p.customer_id,
        "customer_name": customer_name or p.customer or "",
        "quotation_number": p.quotation_number or "",
        "delivery_date": p.delivery_date.isoformat() if p.delivery_date else None,
        "pipeline_stages": p.pipeline_stages or dms_store.DEFAULT_PIPELINE_STAGES,
        "image_file_id": p.image_file_id,
        "image_file_ext": p.image_file.ext if p.image_file else "",
        "org_id": p.org_id,
        "org_name": org_name,
        "document_count": doc_count,
        "part_count": part_count,
        "part_names": part_names,
        "document_categories": document_categories,
        "engineering_categories": engineering_categories,
        "created_at": p.created_at.isoformat(),
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


@app.get("/dms/projects")
async def dms_projects(page: int = 1, per_page: int = 0):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        query = db.query(dms_store.Project)
        total = query.count()
        if per_page > 0:
            projs = query.offset((page - 1) * per_page).limit(per_page).all()
        else:
            projs = query.all()
        orgs = {o.id: o for o in db.query(dms_store.Organization).all()}
        custs = {c.id: c for c in db.query(dms_store.Customer).all()}
        return {
            "projects": [
                _project_to_dict(p, orgs.get(p.org_id).name if orgs.get(p.org_id) else None,
                                 custs.get(p.customer_id).name if p.customer_id and custs.get(p.customer_id) else None,
                                 db=db)
                for p in projs
            ],
            "pagination": {"page": page, "per_page": per_page, "total": total}
        }
    finally:
        db.close()


@app.get("/dms/projects/{project_id}")
async def dms_project_detail(project_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        p = db.query(dms_store.Project).filter_by(id=project_id).first()
        if not p:
            raise HTTPException(status_code=404, detail="Project not found")
        org = db.query(dms_store.Organization).filter_by(id=p.org_id).first()
        result = _project_to_dict(p, org.name if org else None, db=db)
        # Include documents
        docs = []
        for d in p.documents:
            latest = d.revisions[-1] if d.revisions else None
            docs.append({
                "id": d.id, "number": d.number, "title": d.title,
                "status": d.status, "owner": d.owner,
                "latest_file_id": latest.file_blob_id if latest else None,
                "latest_ext": latest.file_blob.ext if latest and latest.file_blob else "",
            })
        result["documents"] = docs
        return result
    finally:
        db.close()


@app.post("/dms/projects")
async def dms_create_project(
    code: str = Form(""),
    name: str = Form(...),
    description: str = Form(""),
    status: str = Form("Before quotation"),
    customer: str = Form(""),
    customer_id: str = Form(""),
    quotation_number: str = Form(""),
    delivery_date: str = Form(""),
    org_name: str = Form(""),
    image: UploadFile = File(None),
    file: UploadFile = File(None),
    document: UploadFile = File(None),
):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    name = (name or "").strip()
    code = (code or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Project name is required")
    if not code:
        code = f"PRJ-{int(_dt.utcnow().timestamp())}"
    org_name = (org_name or os.environ.get("DRAWSYNC_DMS_ORG", "Default")).strip()
    db = dms_store.get_session()
    try:
        org = db.query(dms_store.Organization).filter_by(name=org_name).first()
        if not org:
            org = dms_store.Organization(name=org_name)
            db.add(org)
            db.flush()
        existing = db.query(dms_store.Project).filter_by(org_id=org.id, code=code).first()
        if existing:
            raise HTTPException(status_code=409, detail=f"Project code '{code}' already exists")
        delivery_dt = None
        if delivery_date:
            try:
                delivery_dt = _dt.fromisoformat(delivery_date)
            except ValueError:
                pass
        cid = None
        if customer_id:
            try:
                cid = int(customer_id)
                cust_obj = db.query(dms_store.Customer).filter_by(id=cid).first()
                if not cust_obj:
                    raise HTTPException(status_code=404, detail="Customer not found")
            except ValueError:
                raise HTTPException(status_code=400, detail="customer_id must be an integer")

        # Handle image upload (accept either field name 'image' or 'file' for compatibility)
        image_file_id = None
        upload_file = image or file
        if upload_file and upload_file.filename:
            content = await upload_file.read()
            import io
            buf = io.BytesIO(content)
            fb, _ = dms_store._store_upload(buf, upload_file.filename)
            existing_fb = db.query(dms_store.FileBlob).filter_by(sha256=fb.sha256).first()
            if existing_fb:
                fb = existing_fb
            else:
                db.add(fb)
                db.flush()
            image_file_id = fb.id

        proj = dms_store.Project(
            org_id=org.id,
            customer_id=cid,
            code=code,
            name=name,
            description=description or "",
            status=status or "Before quotation",
            customer=customer or "",
            quotation_number=quotation_number or "",
            delivery_date=delivery_dt,
            pipeline_stages=dms_store.DEFAULT_PIPELINE_STAGES,
            image_file_id=image_file_id,
        )
        db.add(proj)
        db.flush()

        # Store the optional product-related document as a project-level DMS document.
        if document and document.filename:
            content = await document.read()
            import io
            doc, _, _, _ = dms_store.upsert_document_with_revision(
                db=db,
                org=org,
                project=proj,
                number=code,
                title=name,
                rev_code="A",
                fileobj=io.BytesIO(content),
                filename=document.filename,
                created_by="product-registration",
                status="Draft",
                metadata={"source": "product_registration"},
            )
            doc.drawing_type = "Product document"

        db.commit()
        db.refresh(proj)
        return {"ok": True, "project": _project_to_dict(proj, org.name)}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Create project failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.put("/dms/projects/{project_id}")
async def dms_update_project(
    project_id: int,
    code: str = Form(""),
    name: str = Form(""),
    description: str = Form(""),
    status: str = Form(""),
    customer: str = Form(""),
    customer_id: str = Form(""),
    quotation_number: str = Form(""),
    delivery_date: str = Form(""),
    pipeline_stages: str = Form(""),
    image: UploadFile = File(None),
    file: UploadFile = File(None),
    document: UploadFile = File(None),
):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        proj = db.query(dms_store.Project).filter_by(id=project_id).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        if name and name.strip():
            proj.name = name.strip()
        if code and code.strip():
            proj.code = code.strip()
        if description:
            proj.description = description
        if status and status.strip():
            proj.status = status.strip()
        if pipeline_stages:
            try:
                stages = json.loads(pipeline_stages)
                if isinstance(stages, list):
                    proj.pipeline_stages = stages
            except (ValueError, TypeError):
                pass
        if customer:
            proj.customer = customer.strip()
        if quotation_number:
            proj.quotation_number = quotation_number.strip()
        if delivery_date:
            try:
                proj.delivery_date = _dt.fromisoformat(delivery_date)
            except ValueError:
                pass
        else:
            proj.delivery_date = None
        if customer_id:
            try:
                cid = int(customer_id)
                cust_obj = db.query(dms_store.Customer).filter_by(id=cid).first()
                if not cust_obj:
                    raise HTTPException(status_code=404, detail="Customer not found")
                proj.customer_id = cid
            except ValueError:
                raise HTTPException(status_code=400, detail="customer_id must be an integer")

        # Handle image upload
        upload_file = image or file
        if upload_file and upload_file.filename:
            content = await upload_file.read()
            import io
            buf = io.BytesIO(content)
            fb, _ = dms_store._store_upload(buf, upload_file.filename)
            existing_fb = db.query(dms_store.FileBlob).filter_by(sha256=fb.sha256).first()
            if existing_fb:
                fb = existing_fb
            else:
                db.add(fb)
                db.flush()
            proj.image_file_id = fb.id

        # Store an optional new product-related document as a project-level DMS document.
        if document and document.filename:
            content = await document.read()
            import io
            doc, _, _, _ = dms_store.upsert_document_with_revision(
                db=db,
                org=db.query(dms_store.Organization).filter_by(id=proj.org_id).first(),
                project=proj,
                number=proj.code,
                title=proj.name,
                rev_code="A",
                fileobj=io.BytesIO(content),
                filename=document.filename,
                created_by="product-registration",
                status="Draft",
                metadata={"source": "product_registration"},
            )
            doc.drawing_type = "Product document"

        proj.updated_at = _dt.utcnow()
        db.commit()
        org = db.query(dms_store.Organization).filter_by(id=proj.org_id).first()
        cust_name = None
        if proj.customer_id:
            cust_obj = db.query(dms_store.Customer).filter_by(id=proj.customer_id).first()
            cust_name = cust_obj.name if cust_obj else None
        return {"ok": True, "project": _project_to_dict(proj, org.name if org else None, cust_name)}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Update project failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.delete("/dms/projects/{project_id}")
async def dms_delete_project(project_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        proj = db.query(dms_store.Project).filter_by(id=project_id).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        # Delete all documents in project
        for doc in proj.documents:
            for rev in doc.revisions:
                db.delete(rev)
            for m in doc.meta_entries:
                db.delete(m)
            # Delete document links
            db.query(dms_store.DocumentLink).filter(
                (dms_store.DocumentLink.source_document_id == doc.id) |
                (dms_store.DocumentLink.target_document_id == doc.id)
            ).delete(synchronize_session=False)
            db.delete(doc)
        db.delete(proj)
        db.commit()
        return {"ok": True, "deleted_project_id": project_id}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Delete project failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.put("/dms/projects/{project_id}/status")
async def dms_update_project_status(project_id: int, payload: dict):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    new_status = (payload.get("status") or "").strip()
    if not new_status:
        raise HTTPException(status_code=400, detail="status field is required")
    db = dms_store.get_session()
    try:
        proj = db.query(dms_store.Project).filter_by(id=project_id).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        proj.status = new_status
        proj.updated_at = _dt.utcnow()
        db.commit()
        return {"ok": True, "project_id": project_id, "status": new_status}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.get("/dms/pipeline-stages")
async def dms_pipeline_stages():
    return {"stages": dms_store.DEFAULT_PIPELINE_STAGES}


@app.get("/dms/link-types")
async def dms_link_types():
    """Return available document link types with icons and colors for the ZUMEN hub UI."""
    return {
        "types": dms_store.DOCUMENT_LINK_TYPES,
        "icons": dms_store.LINK_TYPE_ICONS,
        "colors": dms_store.LINK_TYPE_COLORS,
    }


@app.post("/dms/document-links")
async def dms_create_document_link(payload: dict):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    source_id = payload.get("source_document_id")
    target_id = payload.get("target_document_id")
    link_type = (payload.get("link_type") or "related").strip()
    if link_type not in dms_store.DOCUMENT_LINK_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid link_type '{link_type}'. Allowed: {', '.join(dms_store.DOCUMENT_LINK_TYPES)}"
        )
    if not source_id or not target_id:
        raise HTTPException(status_code=400, detail="source_document_id and target_document_id are required")
    if source_id == target_id:
        raise HTTPException(status_code=400, detail="Cannot link a document to itself")
    db = dms_store.get_session()
    try:
        src = db.query(dms_store.Document).filter_by(id=source_id).first()
        tgt = db.query(dms_store.Document).filter_by(id=target_id).first()
        if not src or not tgt:
            raise HTTPException(status_code=404, detail="Source or target document not found")
        existing = db.query(dms_store.DocumentLink).filter_by(
            source_document_id=source_id, target_document_id=target_id
        ).first()
        if existing:
            raise HTTPException(status_code=409, detail="Link already exists")
        link = dms_store.DocumentLink(
            source_document_id=source_id,
            target_document_id=target_id,
            link_type=link_type,
        )
        db.add(link)
        db.commit()
        db.refresh(link)
        return {
            "ok": True,
            "link": {
                "id": link.id,
                "source_document_id": link.source_document_id,
                "target_document_id": link.target_document_id,
                "link_type": link.link_type,
                "created_at": link.created_at.isoformat(),
            }
        }
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Create document link failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.delete("/dms/document-links/{link_id}")
async def dms_delete_document_link(link_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        link = db.query(dms_store.DocumentLink).filter_by(id=link_id).first()
        if not link:
            raise HTTPException(status_code=404, detail="Link not found")
        db.delete(link)
        db.commit()
        return {"ok": True, "deleted_link_id": link_id}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.get("/dms/documents/{doc_id}/links")
async def dms_document_links(doc_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        doc = db.query(dms_store.Document).filter_by(id=doc_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        links = db.query(dms_store.DocumentLink).filter(
            (dms_store.DocumentLink.source_document_id == doc_id) |
            (dms_store.DocumentLink.target_document_id == doc_id)
        ).all()
        results = []
        for lk in links:
            other_id = lk.target_document_id if lk.source_document_id == doc_id else lk.source_document_id
            other = db.query(dms_store.Document).filter_by(id=other_id).first()
            if other:
                latest = other.revisions[-1] if other.revisions else None
                results.append({
                    "link_id": lk.id,
                    "link_type": lk.link_type,
                    "document_id": other.id,
                    "number": other.number,
                    "title": other.title,
                    "status": other.status,
                    "latest_file_id": latest.file_blob_id if latest else None,
                    "latest_ext": latest.file_blob.ext if latest and latest.file_blob else "",
                })
        return {"links": results}
    finally:
        db.close()


@app.get("/dms/documents")
async def dms_documents(
    project_code: str = "",
    part_type: str = "",
    material: str = "",
    status: str = "",
    file_type: str = "",
    owner: str = "",
    date_from: str = "",
    date_to: str = "",
    search: str = "",
    page: int = 1,
    per_page: int = 0,
):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        q = db.query(dms_store.Document)
        if project_code:
            proj = db.query(dms_store.Project).filter_by(code=project_code).first()
            if not proj:
                return {"documents": []}
            q = q.filter_by(project_id=proj.id)
        if status:
            q = q.filter(dms_store.Document.status == status)
        if owner:
            q = q.filter(dms_store.Document.owner == owner)
        if search:
            pattern = f"%{search}%"
            q = q.filter(
                (dms_store.Document.number.ilike(pattern)) |
                (dms_store.Document.title.ilike(pattern))
            )
        if date_from:
            try:
                dt_from = _dt.fromisoformat(date_from)
                q = q.filter(dms_store.Document.created_at >= dt_from)
            except ValueError:
                pass
        if date_to:
            try:
                dt_to = _dt.fromisoformat(date_to)
                q = q.filter(dms_store.Document.created_at <= dt_to)
            except ValueError:
                pass
        # Filter by DocumentMeta key-value pairs
        if part_type:
            doc_ids = db.query(dms_store.DocumentMeta.document_id).filter_by(
                key='part_type', value=part_type
            ).subquery()
            q = q.filter(dms_store.Document.id.in_(doc_ids))
        if material:
            doc_ids = db.query(dms_store.DocumentMeta.document_id).filter_by(
                key='material', value=material
            ).subquery()
            q = q.filter(dms_store.Document.id.in_(doc_ids))
        if file_type:
            doc_ids = db.query(dms_store.DocumentMeta.document_id).filter_by(
                key='file_type', value=file_type
            ).subquery()
            q = q.filter(dms_store.Document.id.in_(doc_ids))
        total = q.count()
        if per_page > 0:
            docs = q.offset((page - 1) * per_page).limit(per_page).all()
        else:
            docs = q.all()
        out = []
        for d in docs:
            try:
                revs = []
                for r in d.revisions:
                    fb = r.file_blob
                    revs.append({
                        "id": r.id,
                        "rev_code": r.rev_code,
                        "status": r.status,
                        "created_at": r.created_at.isoformat(),
                        "file": ({
                            "id": fb.id,
                            "sha256": fb.sha256,
                            "size": fb.size,
                            "mime_type": fb.mime_type,
                            "ext": fb.ext,
                            "path": fb.storage_path,
                        } if fb else None),
                        "metadata": (getattr(r, "meta", None) or {}),
                    })
            except Exception as exc_inner:
                logger.exception("Failed building revisions for document %s", getattr(d, 'id', None))
                revs = []
            # Build meta dict from DocumentMeta rows
            meta_dict = {m.key: m.value for m in d.meta_entries}
            out.append({
                "id": d.id,
                "project_id": d.project_id,
                "number": d.number,
                "title": d.title,
                "status": d.status,
                "owner": d.owner,
                "created_at": d.created_at.isoformat(),
                "updated_at": d.updated_at.isoformat() if d.updated_at else None,
                "meta": meta_dict,
                "revisions": revs,
            })
        return {"documents": out, "pagination": {"page": page, "per_page": per_page, "total": total}}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("DMS documents endpoint failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.delete("/dms/documents/{doc_id}")
async def dms_delete_document(doc_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        doc = db.query(dms_store.Document).filter_by(id=doc_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        # Collect file blob paths for cleanup
        blob_paths = []
        blob_ids = set()
        for rev in doc.revisions:
            if rev.file_blob:
                blob_ids.add(rev.file_blob_id)
                abs_path = PROJECT_ROOT / rev.file_blob.storage_path
                if abs_path.exists():
                    blob_paths.append(abs_path)
        # Collect attachment blob paths
        for att in doc.attachments:
            if att.file_blob:
                blob_ids.add(att.file_blob_id)
                abs_path = PROJECT_ROOT / att.file_blob.storage_path
                if abs_path.exists():
                    blob_paths.append(abs_path)
        # Delete revisions
        for rev in doc.revisions:
            db.delete(rev)
        # Delete document meta
        for m in doc.meta_entries:
            db.delete(m)
        # Delete document (cascade deletes attachments)
        db.delete(doc)
        db.flush()
        # Delete orphan file blobs (not referenced by other revisions or attachments)
        for blob_id in blob_ids:
            refs = db.query(dms_store.Revision).filter_by(file_blob_id=blob_id).count()
            att_refs = db.query(dms_store.DocumentAttachment).filter_by(file_blob_id=blob_id).count()
            if refs == 0 and att_refs == 0:
                blob = db.query(dms_store.FileBlob).filter_by(id=blob_id).first()
                if blob:
                    db.delete(blob)
        db.commit()
        # Remove files from disk
        for p in blob_paths:
            try:
                p.unlink(missing_ok=True)
            except Exception:
                logger.warning("Could not delete file on disk: %s", p)
        return {"ok": True, "deleted_document_id": doc_id}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("DMS delete document failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.put("/dms/documents/{doc_id}")
async def dms_update_document(doc_id: int, payload: dict):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        doc = db.query(dms_store.Document).filter_by(id=doc_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        if "title" in payload and payload["title"].strip():
            doc.title = payload["title"].strip()
        if "number" in payload and payload["number"].strip():
            doc.number = payload["number"].strip()
        if "status" in payload and payload["status"].strip():
            doc.status = payload["status"].strip()
        if "owner" in payload and payload["owner"].strip():
            doc.owner = payload["owner"].strip()
        doc.updated_at = _dt.utcnow()
        db.commit()
        return {
            "ok": True,
            "document": {
                "id": doc.id,
                "number": doc.number,
                "title": doc.title,
                "status": doc.status,
                "owner": doc.owner,
                "updated_at": doc.updated_at.isoformat(),
            }
        }
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("DMS update document failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Document Attachment endpoints (Related Files per Drawing)
# ---------------------------------------------------------------------------

@app.get("/dms/documents/{doc_id}/attachments")
async def dms_get_attachments(doc_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        doc = db.query(dms_store.Document).filter_by(id=doc_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        attachments = []
        for att in doc.attachments:
            fb = att.file_blob
            attachments.append({
                "id": att.id,
                "document_id": att.document_id,
                "file_blob_id": att.file_blob_id,
                "category": att.category or "other",
                "description": att.description or "",
                "filename": fb.storage_path.split("/")[-1] if fb else "",
                "ext": fb.ext if fb else "",
                "size": fb.size if fb else 0,
                "mime_type": fb.mime_type if fb else "",
                "created_at": att.created_at.isoformat() if att.created_at else None,
            })
        return {"attachments": attachments}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("DMS get attachments failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.post("/dms/documents/{doc_id}/attachments")
async def dms_upload_attachment(
    doc_id: int,
    file: UploadFile = File(...),
    category: str = Form("other"),
    description: str = Form(""),
):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        doc = db.query(dms_store.Document).filter_by(id=doc_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        content = await file.read()
        import io
        buf = io.BytesIO(content)
        fb, _ = dms_store._store_upload(buf, file.filename)
        existing_fb = db.query(dms_store.FileBlob).filter_by(sha256=fb.sha256).first()
        if existing_fb:
            fb = existing_fb
        else:
            db.add(fb)
            db.flush()
        att = dms_store.DocumentAttachment(
            document_id=doc_id,
            file_blob_id=fb.id,
            category=category or "other",
            description=description or "",
        )
        db.add(att)
        db.commit()
        db.refresh(att)
        return {
            "ok": True,
            "attachment": {
                "id": att.id,
                "document_id": att.document_id,
                "file_blob_id": att.file_blob_id,
                "category": att.category,
                "description": att.description or "",
                "filename": fb.storage_path.split("/")[-1],
                "ext": fb.ext,
                "size": fb.size,
                "mime_type": fb.mime_type,
                "created_at": att.created_at.isoformat() if att.created_at else None,
            },
        }
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("DMS upload attachment failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.delete("/dms/attachments/{attachment_id}")
async def dms_delete_attachment(attachment_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        att = db.query(dms_store.DocumentAttachment).filter_by(id=attachment_id).first()
        if not att:
            raise HTTPException(status_code=404, detail="Attachment not found")
        blob_id = att.file_blob_id
        blob_path = None
        blob = att.file_blob
        if blob:
            blob_path = PROJECT_ROOT / blob.storage_path
        db.delete(att)
        db.flush()
        # Delete file blob if not referenced elsewhere
        refs = db.query(dms_store.DocumentAttachment).filter_by(file_blob_id=blob_id).count()
        rev_refs = db.query(dms_store.Revision).filter_by(file_blob_id=blob_id).count()
        if refs == 0 and rev_refs == 0:
            blob = db.query(dms_store.FileBlob).filter_by(id=blob_id).first()
            if blob:
                db.delete(blob)
        db.commit()
        if blob_path and blob_path.exists():
            try:
                blob_path.unlink(missing_ok=True)
            except Exception:
                logger.warning("Could not delete attachment file on disk: %s", blob_path)
        return {"ok": True, "deleted_attachment_id": attachment_id}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("DMS delete attachment failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.get("/dms/meta-values")
async def dms_meta_values():
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        part_types = sorted({r.value for r in db.query(dms_store.DocumentMeta).filter_by(key='part_type').all() if r.value})
        materials = sorted({r.value for r in db.query(dms_store.DocumentMeta).filter_by(key='material').all() if r.value})
        statuses = sorted({d.status for d in db.query(dms_store.Document).all() if d.status})
        owners = sorted({d.owner for d in db.query(dms_store.Document).all() if d.owner})
        file_types = sorted({r.value for r in db.query(dms_store.DocumentMeta).filter_by(key='file_type').all() if r.value})
        return {
            "part_types": part_types,
            "materials": materials,
            "statuses": statuses,
            "owners": owners,
            "file_types": file_types,
        }
    except Exception as exc:
        logger.exception("DMS meta-values endpoint failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.get("/dms/stats")
async def dms_stats():
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        doc_count = db.query(dms_store.Document).count()
        rev_count = db.query(dms_store.Revision).count()
        proj_count = db.query(dms_store.Project).count()
        org_count = db.query(dms_store.Organization).count()
        file_count = db.query(dms_store.FileBlob).count()
        customer_count = db.query(dms_store.Customer).count()
        part_count = db.query(dms_store.Part).count()
        generated_count = 0
        for r in db.query(dms_store.Revision).all():
            meta = getattr(r, "meta", None) or {}
            if meta.get("source") == "generate":
                generated_count += 1
        return {
            "documents": doc_count,
            "revisions": rev_count,
            "projects": proj_count,
            "organizations": org_count,
            "customers": customer_count,
            "parts": part_count,
            "files": file_count,
            "generated": generated_count,
        }
    except Exception as exc:
        logger.exception("DMS stats endpoint failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Revision Management Endpoints (Phase 1)
# ---------------------------------------------------------------------------

@app.get("/dms/documents/{doc_id}/revisions")
async def dms_document_revisions(doc_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        doc = db.query(dms_store.Document).filter_by(id=doc_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        revs = []
        for r in doc.revisions:
            fb = r.file_blob
            eco_note = ""
            if r.meta:
                try:
                    import json as _json
                    m = _json.loads(r.meta) if isinstance(r.meta, str) else r.meta
                    eco_note = (m or {}).get("eco_note", "")
                except Exception:
                    pass
            revs.append({
                "id": r.id,
                "rev_code": r.rev_code,
                "status": r.status,
                "created_at": r.created_at.isoformat(),
                "created_by": r.created_by or "system",
                "eco_note": eco_note,
                "file": ({
                    "id": fb.id,
                    "ext": fb.ext,
                    "size": fb.size,
                    "mime_type": fb.mime_type,
                } if fb else None),
            })
        revs.reverse()
        return {
            "document": {
                "id": doc.id,
                "number": doc.number,
                "title": doc.title,
                "status": doc.status,
                "owner": doc.owner,
            },
            "revisions": revs,
        }
    finally:
        db.close()


@app.post("/dms/documents/{doc_id}/revisions")
async def dms_create_revision(
    doc_id: int,
    file: UploadFile = File(...),
    rev_code: str = Form(...),
    eco_note: str = Form(""),
    status: str = Form("Draft"),
    current_user: dict = Depends(auth_service.get_current_user_optional if _HAS_AUTH else lambda: {"sub": "api"}),
):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        doc = db.query(dms_store.Document).filter_by(id=doc_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        content = await file.read()
        import io
        buf = io.BytesIO(content)
        fb, created_new = dms_store._store_upload(buf, file.filename or doc.number)
        existing_fb = db.query(dms_store.FileBlob).filter_by(sha256=fb.sha256).first()
        if existing_fb:
            fb = existing_fb
        else:
            db.add(fb)
            db.flush()
        user_sub = current_user.get("sub", "api") if current_user else "api"
        rev = dms_store.Revision(
            document_id=doc.id,
            rev_code=rev_code,
            status=status,
            created_by=user_sub,
            file_blob_id=fb.id,
            meta={"eco_note": eco_note, "source": "revision_upload"},
        )
        db.add(rev)
        doc.status = status
        doc.updated_at = _dt.utcnow()
        db.commit()
        db.refresh(rev)
        return {
            "ok": True,
            "revision": {
                "id": rev.id,
                "rev_code": rev.rev_code,
                "status": rev.status,
                "created_at": rev.created_at.isoformat(),
                "created_by": rev.created_by,
                "eco_note": eco_note,
                "file_id": fb.id,
            },
        }
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Create revision failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Assembly / BOM Management Endpoints (Phase 2)
# ---------------------------------------------------------------------------

def _bom_tree(db, doc_id, level=0, visited=None):
    """Recursively build BOM tree from AssemblyComponent relationships."""
    if visited is None:
        visited = set()
    if doc_id in visited:
        return []
    visited.add(doc_id)
    doc = db.query(dms_store.Document).filter_by(id=doc_id).first()
    if not doc:
        return []
    components = db.query(dms_store.AssemblyComponent).filter_by(assembly_doc_id=doc_id).all()
    tree = []
    for comp in components:
        child_doc = db.query(dms_store.Document).filter_by(id=comp.component_doc_id).first()
        if not child_doc:
            continue
        latest = child_doc.revisions[-1] if child_doc.revisions else None
        meta_dict = {m.key: m.value for m in child_doc.meta_entries}
        node = {
            "component_id": comp.id,
            "document_id": child_doc.id,
            "number": child_doc.number,
            "title": child_doc.title,
            "quantity": comp.quantity,
            "level": level + 1,
            "status": child_doc.status,
            "material": meta_dict.get("material", ""),
            "part_type": meta_dict.get("part_type", ""),
            "file_ext": latest.file_blob.ext if latest and latest.file_blob else "",
            "file_id": latest.file_blob_id if latest else None,
            "children": _bom_tree(db, child_doc.id, level + 1, visited.copy()),
        }
        tree.append(node)
    return tree


@app.get("/dms/documents/{doc_id}/bom")
async def dms_get_bom(doc_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        doc = db.query(dms_store.Document).filter_by(id=doc_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        tree = _bom_tree(db, doc_id)
        meta_dict = {m.key: m.value for m in doc.meta_entries}
        latest_rev = doc.revisions[-1] if doc.revisions else None
        return {
            "assembly": {
                "id": doc.id,
                "number": doc.number,
                "title": doc.title,
                "status": doc.status,
                "material": meta_dict.get("material", ""),
                "file_id": latest_rev.file_blob_id if latest_rev else None,
                "file_ext": latest_rev.file_blob.ext if latest_rev and latest_rev.file_blob else "",
            },
            "components": tree,
            "component_count": len(tree),
        }
    finally:
        db.close()


@app.post("/dms/documents/{doc_id}/bom")
async def dms_add_bom_component(doc_id: int, payload: dict):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    component_doc_id = payload.get("component_doc_id")
    quantity = payload.get("quantity", 1)
    if not component_doc_id:
        raise HTTPException(status_code=400, detail="component_doc_id is required")
    if doc_id == component_doc_id:
        raise HTTPException(status_code=400, detail="Cannot add a document as its own component")
    db = dms_store.get_session()
    try:
        assembly = db.query(dms_store.Document).filter_by(id=doc_id).first()
        component = db.query(dms_store.Document).filter_by(id=component_doc_id).first()
        if not assembly:
            raise HTTPException(status_code=404, detail="Assembly document not found")
        if not component:
            raise HTTPException(status_code=404, detail="Component document not found")
        existing = db.query(dms_store.AssemblyComponent).filter_by(
            assembly_doc_id=doc_id, component_doc_id=component_doc_id
        ).first()
        if existing:
            raise HTTPException(status_code=409, detail="Component already exists in this BOM")
        comp = dms_store.AssemblyComponent(
            assembly_doc_id=doc_id,
            component_doc_id=component_doc_id,
            quantity=int(quantity) if quantity else 1,
            level=1,
        )
        db.add(comp)
        db.commit()
        db.refresh(comp)
        return {
            "ok": True,
            "component": {
                "component_id": comp.id,
                "assembly_doc_id": comp.assembly_doc_id,
                "component_doc_id": comp.component_doc_id,
                "quantity": comp.quantity,
            },
        }
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.put("/dms/bom/{component_id}")
async def dms_update_bom_component(component_id: int, payload: dict):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        comp = db.query(dms_store.AssemblyComponent).filter_by(id=component_id).first()
        if not comp:
            raise HTTPException(status_code=404, detail="BOM component not found")
        if "quantity" in payload:
            comp.quantity = int(payload["quantity"]) if payload["quantity"] else 1
        db.commit()
        return {"ok": True, "component_id": component_id, "quantity": comp.quantity}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.delete("/dms/bom/{component_id}")
async def dms_delete_bom_component(component_id: int):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        comp = db.query(dms_store.AssemblyComponent).filter_by(id=component_id).first()
        if not comp:
            raise HTTPException(status_code=404, detail="BOM component not found")
        db.delete(comp)
        db.commit()
        return {"ok": True, "deleted_component_id": component_id}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Full-Text Search Enhancement (Phase 3)
# ---------------------------------------------------------------------------

@app.get("/dms/search")
async def dms_search(q: str = "", customer_id: int = 0, page: int = 1, per_page: int = 0):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    if not q.strip():
        return {"results": [], "count": 0}
    db = dms_store.get_session()
    try:
        pattern = f"%{q}%"
        docs = db.query(dms_store.Document).filter(
            (dms_store.Document.number.ilike(pattern)) |
            (dms_store.Document.title.ilike(pattern)) |
            (dms_store.Document.customer.ilike(pattern)) |
            (dms_store.Document.owner.ilike(pattern)) |
            (dms_store.Document.drawing_type.ilike(pattern))
        ).all()
        matched_ids = {d.id for d in docs}
        meta_matches = db.query(dms_store.DocumentMeta).filter(
            dms_store.DocumentMeta.value.ilike(pattern)
        ).all()
        for m in meta_matches:
            matched_ids.add(m.document_id)
        # Search by customer name — find all docs belonging to matching customers
        cust_matches = db.query(dms_store.Customer).filter(
            dms_store.Customer.name.ilike(pattern)
        ).all()
        for cust in cust_matches:
            cust_projects = db.query(dms_store.Project).filter_by(customer_id=cust.id).all()
            for p in cust_projects:
                for d in p.documents:
                    matched_ids.add(d.id)
        # Search by part name/number
        part_matches = db.query(dms_store.Part).filter(
            (dms_store.Part.part_number.ilike(pattern)) |
            (dms_store.Part.part_name.ilike(pattern)) |
            (dms_store.Part.material.ilike(pattern))
        ).all()
        for pt in part_matches:
            pt_docs = db.query(dms_store.Document).filter_by(part_id=pt.id).all()
            for d in pt_docs:
                matched_ids.add(d.id)
        link_matches = db.query(dms_store.DocumentLink).all()
        # Batch-fetch all documents referenced by links to avoid N+1 queries
        link_doc_ids = set()
        for lk in link_matches:
            link_doc_ids.add(lk.source_document_id)
            link_doc_ids.add(lk.target_document_id)
        link_docs_cache = {
            d.id: d for d in db.query(dms_store.Document).filter(
                dms_store.Document.id.in_(list(link_doc_ids))
            ).all()
        } if link_doc_ids else {}
        for lk in link_matches:
            src = link_docs_cache.get(lk.source_document_id)
            tgt = link_docs_cache.get(lk.target_document_id)
            if src and tgt:
                if (q.lower() in (src.number or "").lower() or q.lower() in (src.title or "").lower()):
                    matched_ids.add(tgt.id)
                if (q.lower() in (tgt.number or "").lower() or q.lower() in (tgt.title or "").lower()):
                    matched_ids.add(src.id)
        # Filter by customer_id if provided
        if customer_id:
            cust_proj_ids = {p.id for p in db.query(dms_store.Project).filter_by(customer_id=customer_id).all()}
            # Batch-fetch all matched documents in one query
            cust_filter_docs = db.query(dms_store.Document).filter(
                dms_store.Document.id.in_(list(matched_ids))
            ).all() if matched_ids else []
            matched_ids = {d.id for d in cust_filter_docs if d.project_id in cust_proj_ids}
        results = []
        # Build lookup caches
        projects_cache = {p.id: p for p in db.query(dms_store.Project).all()}
        customers_cache = {c.id: c for c in db.query(dms_store.Customer).all()}
        parts_cache = {pt.id: pt for pt in db.query(dms_store.Part).all()}
        # Batch-fetch all matched documents in one query (fixes N+1)
        matched_docs = db.query(dms_store.Document).filter(
            dms_store.Document.id.in_(list(matched_ids))
        ).all() if matched_ids else []
        for d in matched_docs:
            latest = d.revisions[-1] if d.revisions else None
            meta_dict = {m.key: m.value for m in d.meta_entries}
            proj = projects_cache.get(d.project_id)
            cust_name = ""
            if proj and proj.customer_id:
                cust_obj = customers_cache.get(proj.customer_id)
                cust_name = cust_obj.name if cust_obj else ""
            part_info = None
            if d.part_id:
                pt = parts_cache.get(d.part_id)
                if pt:
                    part_info = {"id": pt.id, "part_number": pt.part_number, "part_name": pt.part_name}
            results.append({
                "id": d.id,
                "number": d.number,
                "title": d.title,
                "status": d.status,
                "owner": d.owner,
                "drawing_type": d.drawing_type or "",
                "customer_name": cust_name or d.customer or "",
                "project_code": proj.code if proj else "",
                "part": part_info,
                "material": meta_dict.get("material", ""),
                "part_type": meta_dict.get("part_type", ""),
                "file_ext": latest.file_blob.ext if latest and latest.file_blob else "",
                "file_id": latest.file_blob_id if latest else None,
                "created_at": d.created_at.isoformat(),
            })
        results.sort(key=lambda r: r["number"])
        total = len(results)
        if per_page > 0:
            offset = (page - 1) * per_page
            paged = results[offset:offset + per_page]
        else:
            paged = results
        return {"results": paged, "count": total, "pagination": {"page": page, "per_page": per_page, "total": total}}
    except Exception as exc:
        logger.exception("DMS full-text search failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Report Generation (Phase 6)
# ---------------------------------------------------------------------------

@app.get("/dms/reports/document-list")
async def dms_report_document_list(
    project_code: str = "",
    status: str = "",
    format: str = "csv",
):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    db = dms_store.get_session()
    try:
        query = db.query(dms_store.Document)
        if project_code:
            proj = db.query(dms_store.Project).filter_by(code=project_code).first()
            if not proj:
                return {"documents": [], "count": 0}
            query = query.filter_by(project_id=proj.id)
        if status:
            query = query.filter(dms_store.Document.status == status)
        docs = query.all()
        rows = []
        for d in docs:
            meta_dict = {m.key: m.value for m in d.meta_entries}
            latest = d.revisions[-1] if d.revisions else None
            rows.append({
                "number": d.number,
                "title": d.title,
                "status": d.status,
                "owner": d.owner or "",
                "customer": d.customer or "",
                "material": meta_dict.get("material", ""),
                "part_type": meta_dict.get("part_type", ""),
                "revision": latest.rev_code if latest else "",
                "file_ext": latest.file_blob.ext if latest and latest.file_blob else "",
                "created_at": d.created_at.strftime("%Y-%m-%d") if d.created_at else "",
            })
        if format == "csv":
            import csv
            import io as _io
            output = _io.StringIO()
            if rows:
                writer = csv.DictWriter(output, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            csv_content = output.getvalue()
            return JSONResponse({
                "format": "csv",
                "count": len(rows),
                "csv": csv_content,
                "filename": f"drawsync_documents_{_dt.utcnow().strftime('%Y%m%d')}.csv",
            })
        return {"documents": rows, "count": len(rows)}
    except Exception as exc:
        logger.exception("Report generation failed")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        db.close()


@app.post("/auth/register")
async def auth_register(payload: dict):
    if not _HAS_DMS or not _HAS_AUTH:
        raise HTTPException(status_code=503, detail="Auth not available")
    username = (payload.get("username") or "").strip()
    email = (payload.get("email") or "").strip()
    password = payload.get("password") or ""
    if not username or not email or not password:
        raise HTTPException(status_code=400, detail="username, email, and password are required")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    db = dms_store.get_session()
    try:
        if db.query(dms_store.User).filter_by(username=username).first():
            raise HTTPException(status_code=409, detail="Username already taken")
        if db.query(dms_store.User).filter_by(email=email).first():
            raise HTTPException(status_code=409, detail="Email already registered")
        is_first = db.query(dms_store.User).count() == 0
        user = dms_store.User(
            username=username, email=email,
            hashed_password=auth_service.hash_password(password),
            is_superuser=is_first,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        token = auth_service.create_access_token({"sub": user.username, "id": user.id, "su": user.is_superuser})
        return {"access_token": token, "token_type": "bearer",
                "user": {"id": user.id, "username": user.username, "email": user.email, "is_superuser": user.is_superuser}}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        db.close()


@app.post("/auth/login")
async def auth_login(form_data: OAuth2PasswordRequestForm = Depends()):
    if not _HAS_DMS or not _HAS_AUTH:
        raise HTTPException(status_code=503, detail="Auth not available")
    db = dms_store.get_session()
    try:
        user = db.query(dms_store.User).filter_by(username=form_data.username).first()
        if not user or not auth_service.verify_password(form_data.password, user.hashed_password):
            raise HTTPException(status_code=401, detail="Invalid username or password",
                                headers={"WWW-Authenticate": "Bearer"})
        if not user.is_active:
            raise HTTPException(status_code=403, detail="Account disabled")
        token = auth_service.create_access_token({"sub": user.username, "id": user.id, "su": user.is_superuser})
        return {"access_token": token, "token_type": "bearer",
                "user": {"id": user.id, "username": user.username, "email": user.email, "is_superuser": user.is_superuser}}
    except HTTPException:
        raise
    finally:
        db.close()


@app.get("/auth/me")
async def auth_me(payload: dict = Depends(auth_service.require_auth if _HAS_AUTH else lambda: None)):
    return {"username": payload.get("sub"), "id": payload.get("id"), "is_superuser": payload.get("su", False)}


@app.post("/dms/upload")
async def dms_upload(
    file: UploadFile = File(...),
    project_code: str = Form("SANDBOX"),
    number: str = Form(...),
    title: str = Form(...),
    rev_code: str = Form("A"),
    created_by: str = Form("api"),
    current_user: dict = Depends(auth_service.get_current_user_optional if _HAS_AUTH else lambda: {"sub": "api"}),
):
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    try:
        content = await file.read()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read upload: {exc}") from exc
    db = dms_store.get_session()
    try:
        org, proj = dms_store.ensure_org_project(db, org_name=os.environ.get("DRAWSYNC_DMS_ORG", "Default"),
                                                 project_code=project_code, project_name=project_code)
        import io
        buf = io.BytesIO(content)
        user_sub = current_user.get("sub", created_by) if current_user else created_by
        doc, rev, fb, created = dms_store.upsert_document_with_revision(
            db=db,
            org=org,
            project=proj,
            number=number,
            title=title,
            rev_code=rev_code,
            fileobj=buf,
            filename=file.filename or number,
            created_by=user_sub,
            status="Draft",
            metadata={"source": "upload"},
        )
        db.commit()
        # Trigger background thumbnail generation for CAD files
        _ext = (fb.ext or "").lower().lstrip(".")
        if _ext not in ("pdf", "jpg", "jpeg", "png", "gif", "webp", "bmp", "docx", "doc", "xls", "xlsx", "csv", "txt", "md", ""):
            try:
                from .services.cad_thumbnail import generate_thumbnail_background
                generate_thumbnail_background(fb.id, fb.ext, PROJECT_ROOT / fb.storage_path)
            except Exception:
                pass  # non-fatal
        return {
            "document_id": doc.id,
            "revision_id": rev.id,
            "file_id": fb.id,
            "created": created,
        }
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Upload failed: {exc}") from exc
    finally:
        db.close()


@app.post("/dms/ocr-preview")
async def dms_ocr_preview(file: UploadFile = File(...)):
    """Preview AI-OCR extraction without saving the document. Returns fields + thumbnail."""
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    if not _HAS_OCR:
        raise HTTPException(status_code=503, detail="OCR service is not enabled on this server")
    try:
        content = await file.read()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read upload: {exc}") from exc

    try:
        extracted = ocr_service.extract_from_drawing(content, file.filename or "drawing.pdf")
        thumbnail = ocr_service.render_page_thumbnail(content, file.filename or "drawing.pdf")
        return {
            "ok": True,
            "filename": file.filename,
            "extracted": extracted,
            "thumbnail": f"data:image/jpeg;base64,{base64.b64encode(thumbnail).decode('utf-8')}" if thumbnail else None,
        }
    except Exception as exc:
        logger.exception("OCR preview failed")
        raise HTTPException(status_code=500, detail=f"OCR preview failed: {exc}") from exc


@app.post("/dms/ocr-commit")
async def dms_ocr_commit(
    file: UploadFile = File(...),
    project_code: str = Form("SANDBOX"),
    rev_code: str = Form("A"),
    created_by: str = Form("api"),
    confirmed_fields: str = Form("{}"),
    part_id: str = Form(""),
    project_id: str = Form(""),
    drawing_type: str = Form(""),
    item_name: str = Form(""),
    part_number: str = Form(""),
    current_user: dict = Depends(auth_service.get_current_user_optional if _HAS_AUTH else lambda: {"sub": "api"}),
):
    """Upload a drawing and save the manually confirmed fields to DMS."""
    if not _HAS_DMS:
        raise HTTPException(status_code=503, detail="DMS is not enabled on this server")
    try:
        content = await file.read()
        fields = json.loads(confirmed_fields) if confirmed_fields else {}
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid confirmed_fields JSON: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read upload: {exc}") from exc

    db = dms_store.get_session()
    try:
        if project_id:
            proj = db.query(dms_store.Project).filter_by(id=int(project_id)).first()
            if not proj:
                raise HTTPException(status_code=404, detail="Project not found")
            org = db.query(dms_store.Organization).filter_by(id=proj.org_id).first()
        else:
            org, proj = dms_store.ensure_org_project(
                db,
                org_name=os.environ.get("DRAWSYNC_DMS_ORG", "Default"),
                project_code=project_code,
                project_name=project_code,
            )
        import io
        buf = io.BytesIO(content)
        doc, rev, fb, created = dms_store.upsert_document_with_revision(
            db=db,
            org=org,
            project=proj,
            number=part_number or fields.get("part_number") or "MANUAL-IMPORT",
            title=item_name or fields.get("item_name") or "Manual Upload",
            rev_code=rev_code,
            fileobj=buf,
            filename=file.filename or (fields.get("part_number") or "manual_import"),
            created_by=current_user.get("sub", created_by) if current_user else created_by,
            status="Draft",
            metadata={"source": "manual"},
        )

        # Update core Document fields directly
        if part_number:
            doc.number = part_number
        elif fields.get("part_number"):
            doc.number = fields["part_number"]
        if item_name:
            doc.title = item_name
        elif fields.get("item_name"):
            doc.title = fields["item_name"]
        if fields.get("customer_name"):
            doc.customer = fields["customer_name"]
        if part_id:
            part = db.query(dms_store.Part).filter_by(id=int(part_id), project_id=proj.id).first()
            if not part:
                raise HTTPException(status_code=404, detail="Part not found for project")
            doc.part_id = part.id
        if drawing_type:
            doc.drawing_type = drawing_type

        # Save remaining fields as document_meta
        meta_keys = {
            "material": "material",
            "sheet_thickness": "sheet_thickness",
            "drawing_date": "drawing_date",
        }
        for src_key, meta_key in meta_keys.items():
            if fields.get(src_key):
                # Avoid duplicate meta keys for this document
                existing = db.query(dms_store.DocumentMeta).filter_by(
                    document_id=doc.id, key=meta_key
                ).first()
                if existing:
                    existing.value = str(fields[src_key])
                else:
                    db.add(dms_store.DocumentMeta(
                        document_id=doc.id,
                        key=meta_key,
                        value=str(fields[src_key]),
                    ))

        db.commit()
        db.refresh(doc)
        db.refresh(rev)
        # Trigger background thumbnail generation for CAD files
        _ext = (fb.ext or "").lower().lstrip(".")
        if _ext not in ("pdf", "jpg", "jpeg", "png", "gif", "webp", "bmp", "docx", "doc", "xls", "xlsx", "csv", "txt", "md", ""):
            try:
                from .services.cad_thumbnail import generate_thumbnail_background
                generate_thumbnail_background(fb.id, fb.ext, PROJECT_ROOT / fb.storage_path)
            except Exception:
                pass  # non-fatal
        return {
            "document_id": doc.id,
            "revision_id": rev.id,
            "file_id": fb.id,
            "created": created,
            "fields": fields,
        }
    except Exception as exc:
        db.rollback()
        logger.exception("OCR commit failed")
        raise HTTPException(status_code=500, detail=f"OCR commit failed: {exc}") from exc
    finally:
        db.close()


@app.api_route("/download/{filename}", methods=["GET", "HEAD"])
async def download_file(filename: str):
    file_path = OUTPUT_DIR / filename
    if not file_path.exists():
        return JSONResponse({"detail": "File not found"}, status_code=404)
    ext = file_path.suffix.lower()
    media_types = {
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".py": "text/x-python",
        ".stp": "application/step",
        ".step": "application/step",
        ".stl": "application/sla",
        ".fcstd": "application/octet-stream",
        ".png": "image/png",
        ".pdf": "application/pdf",
    }
    media_type = media_types.get(ext, "application/octet-stream")
    return FileResponse(path=file_path, filename=filename, media_type=media_type)
