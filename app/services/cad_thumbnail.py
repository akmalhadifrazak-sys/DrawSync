"""
CAD Thumbnail Renderer: Generates 2D PNG/JPEG thumbnails from 3D CAD files
using trimesh (mesh loading) + PIL (software rasterisation).

Supports:
  - STL files (loaded directly by trimesh)
  - STEP / IGES / FCStd / native CAD (converted to STL via dms_store first,
    then rendered)

The renderer uses painter's algorithm with simple Lambert shading to produce
a clean isometric view without needing OpenGL/GPU/pyglet.
"""

from __future__ import annotations

import io
import logging
import time
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)

# Thumbnail size
_THUMB_SIZE = (240, 180)

# Isometric view angles (radians) — classic 30° iso
_ISO_ELEV = np.radians(30)
_ISO_AZIM = np.radians(-45)


def _load_mesh_safely(path: Path):
    """Load a mesh file, returning a trimesh.Trimesh or trimesh.Scene."""
    import trimesh
    try:
        mesh = trimesh.load(str(path), force='mesh')
        if hasattr(mesh, 'vertices') and len(mesh.vertices) > 0:
            return mesh
        # Could be a Scene (multi-mesh) — merge
        if hasattr(mesh, 'geometry') and len(mesh.geometry) > 0:
            combined = trimesh.util.concatenate(list(mesh.geometry.values()))
            if hasattr(combined, 'vertices') and len(combined.vertices) > 0:
                return combined
    except Exception as exc:
        logger.warning("trimesh load failed for %s: %s", path, exc)
    return None


# Maximum face count for direct rendering. Meshes larger than this are
# simplified via random face subsampling to preserve shape details.
_MAX_RENDER_FACES = 80000


def _simplify_mesh(mesh):
    """Simplify a mesh if it has too many faces for the software renderer.

    For very large meshes (>80k faces), the painter's algorithm would be
    extremely slow. We use random face subsampling which preserves the
    shape's concave features (e.g. rotor blades, gear teeth) unlike
    convex hull which would flatten them into a solid silhouette.
    """
    n_faces = len(mesh.faces) if hasattr(mesh, 'faces') else 0
    if n_faces <= _MAX_RENDER_FACES:
        return mesh

    target_faces = _MAX_RENDER_FACES
    logger.info("Simplifying mesh: %d faces → %d (random subsample)", n_faces, target_faces)
    try:
        import trimesh
        # Randomly subsample faces — preserves shape far better than convex hull
        indices = np.random.default_rng(42).choice(
            n_faces, size=target_faces, replace=False
        )
        faces = np.asarray(mesh.faces)[indices]
        # Collect unique vertices used by the selected faces
        unique_verts, inverse = np.unique(faces.reshape(-1), return_inverse=True)
        new_faces = inverse.reshape(-1, 3)
        new_verts = np.asarray(mesh.vertices)[unique_verts]
        simplified = trimesh.Trimesh(vertices=new_verts, faces=new_faces, process=False)
        if hasattr(simplified, 'faces') and len(simplified.faces) > 0:
            logger.info("Simplified to %d faces", len(simplified.faces))
            return simplified
    except Exception as exc:
        logger.warning("Mesh subsampling failed: %s, trying quadric decimation", exc)
        try:
            simplified = mesh.simplify_quadric_decimation(target_faces)
            if hasattr(simplified, 'faces') and len(simplified.faces) > 0:
                logger.info("Quadric decimation simplified to %d faces", len(simplified.faces))
                return simplified
        except Exception as exc2:
            logger.warning("Quadric decimation also failed: %s, using original", exc2)

    return mesh


def _rotate_vertices(vertices: np.ndarray, elev: float, azim: float) -> np.ndarray:
    """Apply elevation + azimuth rotation (isometric view)."""
    # Rotate around Y (azimuth)
    cos_a, sin_a = np.cos(azim), np.sin(azim)
    R_az = np.array([
        [cos_a, 0, sin_a],
        [0, 1, 0],
        [-sin_a, 0, cos_a],
    ])
    # Rotate around X (elevation)
    cos_e, sin_e = np.cos(elev), np.sin(elev)
    R_el = np.array([
        [1, 0, 0],
        [0, cos_e, -sin_e],
        [0, sin_e, cos_e],
    ])
    return vertices @ R_az.T @ R_el.T


def render_mesh_thumbnail(
    mesh,
    size: tuple[int, int] = _THUMB_SIZE,
    bg_color: tuple = (241, 245, 249),
) -> bytes:
    """Render a trimesh mesh to a PNG byte string using software rasterisation.

    Uses painter's algorithm with Lambert shading for a clean isometric view.
    """
    verts = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces)

    if len(verts) == 0 or len(faces) == 0:
        raise ValueError("Mesh has no geometry to render")

    # Rotate to isometric view
    rotated = _rotate_vertices(verts, _ISO_ELEV, _ISO_AZIM)

    # Compute face normals (in rotated space, for shading)
    v0 = rotated[faces[:, 0]]
    v1 = rotated[faces[:, 1]]
    v2 = rotated[faces[:, 2]]
    normals = np.cross(v1 - v0, v2 - v0)
    norm_lens = np.linalg.norm(normals, axis=1, keepdims=True)
    norm_lens[norm_lens == 0] = 1
    normals = normals / norm_lens

    # Light direction (from upper-left-front, softer)
    light = np.array([0.4, -0.3, 0.85])
    light = light / np.linalg.norm(light)

    # Lambert intensity — compressed range for softer shading
    # Map [0, 1] → [0.55, 1.0] so even dark faces stay reasonably light
    intensity = np.dot(normals, light)
    intensity = np.clip(intensity, 0.0, 1.0) * 0.45 + 0.55

    # Project to 2D (orthographic — drop Z)
    pts_2d = rotated[:, :2]

    # Normalise to image coordinates
    xmin, ymin = pts_2d.min(axis=0)
    xmax, ymax = pts_2d.max(axis=0)
    span_x = xmax - xmin or 1.0
    span_y = ymax - ymin or 1.0

    w, h = size
    margin = 0.9
    scale = min(w / span_x, h / span_y) * margin
    ox = (w - span_x * scale) / 2
    oy = (h - span_y * scale) / 2

    # Sort faces by average Z (far first — painter's algorithm)
    face_z = rotated[faces, 2].mean(axis=1)
    order = np.argsort(-face_z)

    # Create image
    img = Image.new('RGB', (w, h), bg_color)
    draw = ImageDraw.Draw(img, 'RGBA')

    # Base colour (light steel blue)
    base_r, base_g, base_b = 150, 180, 215

    for idx in order:
        tri = pts_2d[faces[idx]]
        # Transform to screen coords (flip Y for image space)
        screen = [
            (ox + (p[0] - xmin) * scale, h - oy - (p[1] - ymin) * scale)
            for p in tri
        ]
        i = intensity[idx]
        r = int(base_r * i)
        g = int(base_g * i)
        b = int(base_b * i)
        fill = (r, g, b, 255)
        # Very subtle edge — just enough to define polygon boundaries
        edge = (max(0, r - 15), max(0, g - 15), max(0, b - 15), 100)
        draw.polygon(screen, fill=fill, outline=edge)

    return _image_to_png(img)


def render_cad_thumbnail(
    file_path: Path,
    size: tuple[int, int] = _THUMB_SIZE,
) -> Optional[bytes]:
    """Render a CAD file to a PNG thumbnail.

    For STL files: loaded directly by trimesh.
    For other CAD files: expects an existing STL preview at
    storage/previews/{file_id}.stl (created by dms_store.get_or_create_preview).

    Args:
        file_path: Path to the STL file (or any mesh file trimesh can load).
        size: Thumbnail dimensions (width, height).

    Returns:
        PNG bytes, or None if rendering failed.
    """
    if not file_path.exists():
        logger.warning("Thumbnail source not found: %s", file_path)
        return None

    mesh = _load_mesh_safely(file_path)
    if mesh is None:
        logger.warning("Could not load mesh from %s", file_path)
        return None

    # Simplify large meshes for fast, clean rendering
    mesh = _simplify_mesh(mesh)

    try:
        return render_mesh_thumbnail(mesh, size=size)
    except Exception as exc:
        logger.exception("Mesh thumbnail render failed for %s: %s", file_path, exc)
        return None


def _image_to_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


def _image_to_jpeg(img: Image.Image, quality: int = 80) -> bytes:
    buf = io.BytesIO()
    if img.mode == 'RGBA':
        img = img.convert('RGB')
    img.save(buf, format='JPEG', quality=quality, optimize=True)
    return buf.getvalue()


# ── Background thumbnail generation ──────────────────────────────────────────

def _generate_and_cache_thumbnail(file_id: int, ext: str, source_path: Path) -> bool:
    """Generate a thumbnail for a CAD file and cache it to disk.

    Called from a background thread at upload time so the on-demand
    endpoint can serve the cached file instantly.

    Returns True if a thumbnail was successfully cached.
    """
    from . import dms_store

    ext_lower = ext.lower().lstrip('.')
    preview_dir = dms_store.PREVIEW_DIR
    thumb_cache = preview_dir / f"{file_id}_thumb.png"

    # Already cached?
    if thumb_cache.exists() and thumb_cache.stat().st_size > 100:
        return True

    # For STL files, render directly. For other CAD files, get/create STL preview.
    if ext_lower == 'stl':
        stl_path = source_path
    else:
        stl_path = preview_dir / f"{file_id}.stl"
        if not stl_path.exists() or stl_path.stat().st_size < 100:
            try:
                dms_store.get_or_create_preview(file_id, ext, source_path)
            except Exception as exc:
                logger.warning("STL preview generation failed for file %s: %s", file_id, exc)
                return False

    png_bytes = render_cad_thumbnail(stl_path, size=_THUMB_SIZE)
    if png_bytes is None:
        return False

    try:
        thumb_cache.write_bytes(png_bytes)
        logger.info("Background thumbnail cached for file %s (%s bytes)", file_id, len(png_bytes))
        return True
    except Exception as exc:
        logger.warning("Failed to cache thumbnail for file %s: %s", file_id, exc)
        return False


_2D_CAD_EXTS = {'dwg', 'dxf', 'gxw', 'slddrw', 'catdrawing', 'idw'}


def render_2d_cad_placeholder(ext: str, size: tuple[int, int] = _THUMB_SIZE) -> bytes:
    """Generate a 2D drawing-style placeholder thumbnail for 2D CAD formats
    (DWG, DXF, GXW, etc.) that cannot be rendered as 3D meshes."""
    w, h = size
    img = Image.new('RGB', (w, h), '#F8FAFC')
    draw = ImageDraw.Draw(img)

    # Draw a blueprint-style border
    margin = 12
    draw.rectangle(
        [margin, margin, w - margin, h - margin],
        outline='#94A3B8', width=2,
    )
    # Inner border
    inner = margin + 6
    draw.rectangle(
        [inner, inner, w - inner, h - inner],
        outline='#CBD5E1', width=1,
    )

    # Draw a simple compass/drafting icon in center
    cx, cy = w // 2, h // 2 - 8
    r = 28
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline='#64748B', width=2)
    # Compass cross
    draw.line([cx - r - 4, cy, cx + r + 4, cy], fill='#64748B', width=2)
    draw.line([cx, cy - r - 4, cx, cy + r + 4], fill='#64748B', width=2)
    # Small triangle (drafting symbol)
    draw.polygon(
        [(cx - 14, cy + 18), (cx + 14, cy + 18), (cx, cy - 10)],
        outline='#94A3B8', fill='#E2E8F0', width=1,
    )

    # File extension label
    ext_upper = (ext or '').lstrip('.').upper()
    try:
        font = ImageDraw.FontVariation.__class__  # just use default
    except Exception:
        pass
    label_y = h - margin - 22
    text_w = draw.textlength(ext_upper) if hasattr(draw, 'textlength') else 40
    draw.text(
        ((w - text_w) // 2, label_y),
        ext_upper,
        fill='#475569',
    )

    buf = io.BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


def render_office_placeholder(ext: str, size: tuple[int, int] = _THUMB_SIZE) -> bytes:
    """Generate a document-style placeholder thumbnail for Office and Illustrator files."""
    w, h = size
    img = Image.new('RGB', (w, h), '#F8FAFC')
    draw = ImageDraw.Draw(img)

    # Draw a document/page icon
    margin = 20
    pw, ph = w - 2 * margin, h - 2 * margin
    px, py = margin, margin
    draw.rectangle([px, py, px + pw, py + ph], outline='#94A3B8', width=2, fill='#FFFFFF')
    # Folded corner
    fold = 16
    draw.polygon(
        [(px + pw - fold, py), (px + pw, py), (px + pw, py + fold)],
        outline='#94A3B8', fill='#E2E8F0', width=1,
    )
    # Content lines
    line_y = py + 24
    for i in range(5):
        ly = line_y + i * 16
        if ly + 6 > py + ph - 20:
            break
        line_w = pw - 30 - (10 if i % 2 == 0 else 0)
        draw.line([px + 15, ly, px + 15 + line_w, ly], fill='#CBD5E1', width=2)

    # Extension label
    ext_upper = (ext or '').lstrip('.').upper()
    label_y = h - margin - 14
    text_w = draw.textlength(ext_upper) if hasattr(draw, 'textlength') else 40
    draw.text(((w - text_w) // 2, label_y), ext_upper, fill='#475569')

    buf = io.BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


def render_text_placeholder(ext: str, source_path: Path = None, size: tuple[int, int] = _THUMB_SIZE) -> bytes:
    """Generate a code/text file placeholder thumbnail, optionally showing first few lines."""
    w, h = size
    img = Image.new('RGB', (w, h), '#1E293B')
    draw = ImageDraw.Draw(img)

    # Terminal-style header bar
    draw.rectangle([0, 0, w, 22], fill='#334155')
    # Traffic lights
    for i, color in enumerate(['#EF4444', '#F59E0B', '#10B981']):
        draw.ellipse([8 + i * 14, 7, 18 + i * 14, 17], fill=color)

    # Extension label in header
    ext_upper = (ext or '').lstrip('.').upper()
    text_w = draw.textlength(ext_upper) if hasattr(draw, 'textlength') else 30
    draw.text(((w - text_w) // 2, 5), ext_upper, fill='#94A3B8')

    # Show first few lines of text if available
    lines = []
    if source_path and source_path.exists():
        try:
            raw = source_path.read_bytes()[:2048]
            text = raw.decode('utf-8', errors='replace')
            lines = [ln[:40] for ln in text.splitlines()[:7]]
        except Exception:
            pass

    if lines:
        for i, line in enumerate(lines):
            ly = 30 + i * 18
            if ly + 12 > h - 10:
                break
            # Truncate for display
            display = line[:36]
            draw.text((10, ly), display, fill='#A5B4FC')
    else:
        draw.text((10, 32), '> _', fill='#A5B4FC')

    buf = io.BytesIO()
    img.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


def generate_thumbnail_background(file_id: int, ext: str, source_path: Path) -> None:
    """Spawn a daemon thread to generate a CAD thumbnail in the background.

    Non-blocking — returns immediately. The thumbnail will appear
    once the background thread finishes.
    """
    import threading

    def _worker():
        try:
            _generate_and_cache_thumbnail(file_id, ext, source_path)
        except Exception as exc:
            logger.warning("Background thumbnail generation failed for file %s: %s", file_id, exc)

    thread = threading.Thread(target=_worker, daemon=True, name=f"thumb-{file_id}")
    thread.start()
