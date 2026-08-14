import os
import hashlib
import logging
import mimetypes
import struct
import threading
import re
from pathlib import Path
from datetime import datetime
from typing import Optional, Tuple, List

logger = logging.getLogger(__name__)

# eDrawings uses a COM/ActiveX control that cannot handle concurrent access.
# This lock ensures only one eDrawings conversion runs at a time.
_edrawings_lock = threading.Lock()

from sqlalchemy import (
    create_engine, Column, Integer, String, DateTime, ForeignKey, Text, JSON, UniqueConstraint, Boolean
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker, Session

# Storage and DB paths
BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent
DATA_DIR = PROJECT_ROOT / 'data'
FILES_DIR = PROJECT_ROOT / 'storage' / 'files'
DATA_DIR.mkdir(parents=True, exist_ok=True)
FILES_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.environ.get('DRAWSYNC_DMS_DB', f"sqlite:///{str(DATA_DIR / 'dms.sqlite3')}")

_engine_kwargs = {'future': True}
if DATABASE_URL.startswith('postgresql'):
    _engine_kwargs.update({
        'pool_size': 10,
        'max_overflow': 20,
        'pool_pre_ping': True,
        'pool_recycle': 3600,
    })
engine = create_engine(DATABASE_URL, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()


class Organization(Base):
    __tablename__ = 'organizations'
    id = Column(Integer, primary_key=True)
    name = Column(String(200), unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    projects = relationship('Project', back_populates='organization')


class Customer(Base):
    __tablename__ = 'customers'
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    address = Column(Text, default='')
    contact_person = Column(String(200), default='')
    contact_email = Column(String(200), default='')
    contact_phone = Column(String(64), default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    projects = relationship('Project', back_populates='customer_rel')


DEFAULT_PIPELINE_STAGES = [
    "Before quotation", "Quoted", "In production",
    "Delivered & invoiced", "Lost order"
]

# ZUMEN-style document link categories
DOCUMENT_LINK_TYPES = [
    "cad", "drawing", "pdf", "quotation", "bom",
    "photo", "production_instruction", "inspection_report",
    "product_sample", "steps", "related", "other",
]

LINK_TYPE_ICONS = {
    "cad": "fa-cube",
    "drawing": "fa-drafting-compass",
    "pdf": "fa-file-pdf",
    "quotation": "fa-file-invoice-dollar",
    "bom": "fa-list-ul",
    "photo": "fa-camera",
    "production_instruction": "fa-tools",
    "inspection_report": "fa-clipboard-check",
    "product_sample": "fa-flask",
    "steps": "fa-shoe-prints",
    "related": "fa-link",
    "other": "fa-paperclip",
}

LINK_TYPE_COLORS = {
    "cad": "#2563EB",
    "drawing": "#0EA5E9",
    "pdf": "#E11D48",
    "quotation": "#059669",
    "bom": "#10B981",
    "photo": "#F59E0B",
    "production_instruction": "#6366F1",
    "inspection_report": "#8B5CF6",
    "product_sample": "#EC4899",
    "steps": "#14B8A6",
    "related": "#64748B",
    "other": "#94A3B8",
}


class Project(Base):
    __tablename__ = 'projects'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey('organizations.id'), nullable=False)
    customer_id = Column(Integer, ForeignKey('customers.id'), nullable=True)
    code = Column(String(64), nullable=False)
    name = Column(String(200), nullable=False)
    description = Column(Text, default='')
    status = Column(String(64), default='Before quotation')
    customer = Column(String(200), nullable=True)
    quotation_number = Column(String(128), nullable=True)
    delivery_date = Column(DateTime, nullable=True)
    image_file_id = Column(Integer, ForeignKey('file_blobs.id'), nullable=True)
    pipeline_stages = Column(JSON, default=lambda: list(DEFAULT_PIPELINE_STAGES))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (UniqueConstraint('org_id', 'code', name='uq_project_org_code'),)

    organization = relationship('Organization', back_populates='projects')
    customer_rel = relationship('Customer', back_populates='projects')
    image_file = relationship('FileBlob')
    documents = relationship('Document', back_populates='project')
    parts = relationship('Part', back_populates='project', cascade='all, delete-orphan')


class Part(Base):
    __tablename__ = 'parts'
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey('projects.id'), nullable=False)
    part_number = Column(String(128), nullable=False)
    part_name = Column(String(400), nullable=False)
    material = Column(String(200), default='')
    quantity = Column(Integer, default=1)
    status = Column(String(32), default='Draft')  # Draft / In Review / Released
    notes = Column(Text, default='')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (UniqueConstraint('project_id', 'part_number', name='uq_part_project_number'),)

    project = relationship('Project', back_populates='parts')
    documents = relationship('Document', back_populates='part', cascade='all, delete-orphan')


class Document(Base):
    __tablename__ = 'documents'
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, nullable=False)
    project_id = Column(Integer, ForeignKey('projects.id'), nullable=False)
    part_id = Column(Integer, ForeignKey('parts.id'), nullable=True)
    number = Column(String(128), nullable=False)  # drawing/document number
    title = Column(String(400), nullable=False)
    drawing_type = Column(String(128), default='')  # e.g. Machine drawing, Tooling drawing, etc.
    customer = Column(String(200), nullable=True)
    status = Column(String(32), default='Draft')
    owner = Column(String(128), default='system')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (UniqueConstraint('project_id', 'number', name='uq_doc_project_number'),)

    project = relationship('Project', back_populates='documents')
    part = relationship('Part', back_populates='documents')
    revisions = relationship('Revision', back_populates='document', order_by='Revision.id')
    meta_entries = relationship('DocumentMeta', back_populates='document', cascade='all, delete-orphan')
    attachments = relationship('DocumentAttachment', back_populates='document', cascade='all, delete-orphan')


class FileBlob(Base):
    __tablename__ = 'file_blobs'
    id = Column(Integer, primary_key=True)
    sha256 = Column(String(64), unique=True, nullable=False)
    size = Column(Integer, nullable=False)
    mime_type = Column(String(128), default='application/octet-stream')
    ext = Column(String(16), default='')
    storage_path = Column(String(1024), nullable=False)  # relative to project root
    created_at = Column(DateTime, default=datetime.utcnow)


class Revision(Base):
    __tablename__ = 'revisions'
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey('documents.id'), nullable=False)
    rev_code = Column(String(32), default='A')
    status = Column(String(32), default='Draft')
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(String(128), default='system')
    file_blob_id = Column(Integer, ForeignKey('file_blobs.id'), nullable=False)
    meta = Column(JSON, nullable=True)

    document = relationship('Document', back_populates='revisions')
    file_blob = relationship('FileBlob')


class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    username = Column(String(64), unique=True, nullable=False)
    email = Column(String(200), unique=True, nullable=False)
    hashed_password = Column(String(256), nullable=False)
    is_active = Column(Boolean, default=True)
    is_superuser = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    memberships = relationship('ProjectMember', back_populates='user')


class ProjectMember(Base):
    __tablename__ = 'project_members'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    project_id = Column(Integer, ForeignKey('projects.id'), nullable=False)
    role = Column(String(32), default='viewer')  # viewer | editor | admin
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint('user_id', 'project_id', name='uq_member_user_project'),)

    user = relationship('User', back_populates='memberships')
    project = relationship('Project')


class DocumentMeta(Base):
    __tablename__ = 'document_meta'
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey('documents.id'), nullable=False)
    key = Column(String(64), nullable=False)
    value = Column(String(500), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint('document_id', 'key', name='uq_doc_meta_key'),)

    document = relationship('Document', back_populates='meta_entries')


class DocumentLink(Base):
    __tablename__ = 'document_links'
    id = Column(Integer, primary_key=True)
    source_document_id = Column(Integer, ForeignKey('documents.id'), nullable=False)
    target_document_id = Column(Integer, ForeignKey('documents.id'), nullable=False)
    link_type = Column(String(64), default='related')  # cad, drawing, quotation, inspection, production, other
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint('source_document_id', 'target_document_id', name='uq_doc_link'),)

    source_document = relationship('Document', foreign_keys=[source_document_id])
    target_document = relationship('Document', foreign_keys=[target_document_id])


class AssemblyComponent(Base):
    __tablename__ = 'assembly_components'
    id = Column(Integer, primary_key=True)
    assembly_doc_id = Column(Integer, ForeignKey('documents.id'), nullable=False)
    component_doc_id = Column(Integer, ForeignKey('documents.id'), nullable=False)
    quantity = Column(Integer, default=1)
    level = Column(Integer, default=1)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint('assembly_doc_id', 'component_doc_id', name='uq_assembly_component'),)

    assembly = relationship('Document', foreign_keys=[assembly_doc_id])
    component = relationship('Document', foreign_keys=[component_doc_id])


class DocumentAttachment(Base):
    __tablename__ = 'document_attachments'
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey('documents.id'), nullable=False)
    file_blob_id = Column(Integer, ForeignKey('file_blobs.id'), nullable=False)
    category = Column(String(64), default='other')
    description = Column(Text, default='')
    created_at = Column(DateTime, default=datetime.utcnow)

    document = relationship('Document', back_populates='attachments')
    file_blob = relationship('FileBlob')


ATTACHMENT_CATEGORIES = [
    "quotation", "inspection_report", "work_instruction",
    "photo", "video", "cad_reference", "other",
]


class EventLog(Base):
    __tablename__ = 'event_logs'
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=datetime.utcnow)
    actor = Column(String(128), default='system')
    event = Column(String(64), nullable=False)
    details = Column(JSON, nullable=True)


# ----------------------------------------------------------------------------
# AI / Vector tables (pgvector for future AI integration)
# ----------------------------------------------------------------------------

try:
    from pgvector.sqlalchemy import Vector
    _HAS_PGVECTOR = True
except ImportError:
    _HAS_PGVECTOR = False
    logger.warning("pgvector not installed — AI embedding columns will use JSON fallback")


class DocumentEmbedding(Base):
    """AI embeddings for semantic/similar drawing search."""
    __tablename__ = 'document_embeddings'
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey('documents.id'), nullable=False, index=True)
    model_name = Column(String(128), default='text-embedding-3-small')
    dim = Column(Integer, default=1536)
    vector = Column(Vector(1536)) if _HAS_PGVECTOR else Column(JSON)
    source_hash = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    document = relationship('Document')

    __table_args__ = (UniqueConstraint('document_id', 'model_name', name='uq_doc_embedding_model'),)


class AISearchHistory(Base):
    """Track AI search queries and results for analytics."""
    __tablename__ = 'ai_search_history'
    id = Column(Integer, primary_key=True)
    query = Column(Text, nullable=False)
    query_type = Column(String(64), default='semantic')
    results = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


# ----------------------------------------------------------------------------
# DB bootstrap
# ----------------------------------------------------------------------------

def _migrate_add_columns():
    """Add new columns to existing tables (SQLite and PostgreSQL compatible)."""
    from sqlalchemy import inspect, text
    inspector = inspect(engine)

    # Projects table
    if 'projects' in inspector.get_table_names():
        existing_projects = {col['name'] for col in inspector.get_columns('projects')}
        project_new_cols = [
            ("status", "VARCHAR(64) DEFAULT 'Before quotation'"),
            ("customer", "VARCHAR(200)"),
            ("quotation_number", "VARCHAR(128)"),
            ("delivery_date", "TIMESTAMP"),
            ("pipeline_stages", "JSON"),
            ("customer_id", "INTEGER REFERENCES customers(id)"),
        ]
        with engine.connect() as conn:
            for col_name, col_def in project_new_cols:
                if col_name not in existing_projects:
                    try:
                        conn.execute(text(f"ALTER TABLE projects ADD COLUMN {col_name} {col_def}"))
                    except Exception:
                        pass
            conn.commit()

    # Documents table
    if 'documents' in inspector.get_table_names():
        existing_docs = {col['name'] for col in inspector.get_columns('documents')}
        doc_new_cols = [
            ("customer", "VARCHAR(200)"),
            ("part_id", "INTEGER REFERENCES parts(id)"),
            ("drawing_type", "VARCHAR(128) DEFAULT ''"),
        ]
        with engine.connect() as conn:
            for col_name, col_def in doc_new_cols:
                if col_name not in existing_docs:
                    try:
                        conn.execute(text(f"ALTER TABLE documents ADD COLUMN {col_name} {col_def}"))
                    except Exception:
                        pass
            conn.commit()


def init_db():
    _migrate_add_columns()
    Base.metadata.create_all(bind=engine)
    backfill_metadata()


def get_session() -> Session:
    return SessionLocal()


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------

def _sha256_fileobj(fileobj) -> Tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    for chunk in iter(lambda: fileobj.read(1024 * 1024), b''):
        h.update(chunk)
        size += len(chunk)
    fileobj.seek(0)
    return h.hexdigest(), size


def _store_upload(fileobj, filename: str) -> Tuple[FileBlob, bool]:
    sha, size = _sha256_fileobj(fileobj)
    ext = ''.join(Path(filename).suffixes)[-10:]
    mime, _ = mimetypes.guess_type(filename)
    rel = Path('storage') / 'files' / f"{sha}{ext or ''}"
    abs_path = PROJECT_ROOT / rel
    if not abs_path.exists():
        with open(abs_path, 'wb') as f:
            for chunk in iter(lambda: fileobj.read(1024 * 1024), b''):
                f.write(chunk)
            fileobj.seek(0)
        created = True
    else:
        created = False

    fb = FileBlob(sha256=sha, size=size, mime_type=mime or 'application/octet-stream',
                  ext=(Path(filename).suffix.lstrip('.') or ''), storage_path=str(rel))
    return fb, created


# Prefix map for extracting part_type from document names
_PREFIX_MAP = {
    'bolt_': 'bolt',
    'nut_': 'nut',
    'washer_': 'washer',
    'bearing_': 'bearing',
    'pipe_': 'pipe',
    'shs_': 'shs',
    'shaft_': 'shaft',
    'spur_gear_': 'spur_gear',
    'angle_': 'angle',
    'plate_': 'plate',
    'flange_': 'flange',
    'i_beam_': 'i_beam',
    'u_channel_': 'u_channel',
    'disc_anode': 'disc_anode',
    'box_': 'box',
    'cube_': 'cube',
    'cylinder_': 'cylinder',
    'sphere_': 'sphere',
    'cone_': 'cone',
    'torus_': 'torus',
    'trapezium_': 'trapezium',
}


def _extract_part_type(document_name: str) -> str:
    """Extract part type from a document name by prefix matching."""
    name_lower = document_name.lower()
    for prefix, part_type in _PREFIX_MAP.items():
        if name_lower.startswith(prefix):
            return part_type
    return 'unknown'


def _upsert_doc_meta(db: Session, document_id: int, key: str, value: str):
    """Insert or update a DocumentMeta row for a document."""
    if not value:
        return
    existing = db.query(DocumentMeta).filter_by(document_id=document_id, key=key).first()
    if existing:
        if existing.value != value:
            existing.value = value
    else:
        db.add(DocumentMeta(document_id=document_id, key=key, value=value))


def backfill_metadata():
    """Retroactively tag existing documents that have no DocumentMeta rows."""
    db = SessionLocal()
    try:
        docs = db.query(Document).all()
        for doc in docs:
            existing_meta = db.query(DocumentMeta).filter_by(document_id=doc.id).first()
            if existing_meta:
                continue
            part_type = _extract_part_type(doc.number)
            _upsert_doc_meta(db, doc.id, 'part_type', part_type)
            # Try to extract material and source from latest revision meta
            revs = doc.revisions
            if revs:
                latest = revs[-1]
                rev_meta = getattr(latest, 'meta', None) or {}
                source = rev_meta.get('source', '')
                if source:
                    _upsert_doc_meta(db, doc.id, 'source', source)
                file_type = rev_meta.get('type', '')
                if file_type:
                    _upsert_doc_meta(db, doc.id, 'file_type', file_type)
            # Material is not stored in revision meta for existing docs;
            # skip if not available (will be set for new generations)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def ensure_org_project(db: Session, org_name: str = 'Default', project_code: str = 'SANDBOX', project_name: str = 'Sandbox') -> Tuple[Organization, Project]:
    org = db.query(Organization).filter_by(name=org_name).first()
    if not org:
        org = Organization(name=org_name)
        db.add(org)
        db.flush()
    proj = db.query(Project).filter_by(org_id=org.id, code=project_code).first()
    if not proj:
        proj = Project(org_id=org.id, code=project_code, name=project_name)
        db.add(proj)
        db.flush()
    return org, proj


def upsert_document_with_revision(
    db: Session,
    org: Organization,
    project: Project,
    number: str,
    title: str,
    rev_code: str,
    fileobj,
    filename: str,
    created_by: str = 'system',
    status: str = 'Draft',
    metadata: Optional[dict] = None,
) -> Tuple[Document, Revision, FileBlob, bool]:
    # Store file (dedup by sha)
    fb, created_new = _store_upload(fileobj, filename)
    existing_fb = db.query(FileBlob).filter_by(sha256=fb.sha256).first()
    if existing_fb:
        fb = existing_fb
    else:
        db.add(fb)
        db.flush()

    # Find or create document
    doc = db.query(Document).filter_by(project_id=project.id, number=number).first()
    if not doc:
        doc = Document(org_id=org.id, project_id=project.id, number=number, title=title, status='Draft')
        db.add(doc)
        db.flush()

    # Create new revision (append-only)
    rev = Revision(document_id=doc.id, rev_code=rev_code or 'A', status=status or 'Draft',
                   created_by=created_by, file_blob_id=fb.id, meta=metadata or {})
    db.add(rev)
    db.add(EventLog(actor=created_by, event='upload', details={
        'document_id': doc.id, 'rev_id': None, 'rev_code': rev_code, 'number': number, 'title': title,
        'file_sha256': fb.sha256, 'filename': filename,
    }))
    db.flush()
    return doc, rev, fb, created_new


def index_generated_outputs(
    db: Session,
    dsl: dict,
    outputs: dict,
    org_name: str = 'Default',
    project_code: str = 'SANDBOX',
    project_name: str = 'Sandbox',
    actor: str = 'pipeline'
) -> List[Tuple[Document, Revision, FileBlob, bool]]:
    """Index STEP/STL/FCStd outputs as document revisions using document_name as number/title."""
    name = dsl.get('document_name', 'part')
    org, proj = ensure_org_project(db, org_name, project_code, project_name)
    results = []
    # Map known output keys to a friendly type label
    type_map = {
        'step_path': 'step',
        'stl_path': 'stl',
        'fcstd_path': 'fcstd',
        'macro_path': 'macro',
    }
    for key in ('step_path', 'stl_path', 'fcstd_path', 'macro_path'):
        p = outputs.get(key)
        if not p:
            continue
        abs_p = Path(p)
        if not abs_p.exists():
            continue
        with open(abs_p, 'rb') as f:
            doc, rev, fb, created = upsert_document_with_revision(
                db=db,
                org=org,
                project=proj,
                number=name,
                title=name,
                rev_code=datetime.utcnow().strftime('%Y%m%d%H%M%S'),
                fileobj=f,
                filename=abs_p.name,
                created_by=actor,
                status='Draft',
                metadata={'source': 'generate', 'path': str(abs_p), 'type': type_map.get(key, key)}
            )
            # Upsert document metadata for multi-axis search
            part_type = _extract_part_type(name)
            _upsert_doc_meta(db, doc.id, 'part_type', part_type)
            _upsert_doc_meta(db, doc.id, 'source', 'generate')
            _upsert_doc_meta(db, doc.id, 'file_type', type_map.get(key, key))
            material = dsl.get('material', '')
            if material:
                _upsert_doc_meta(db, doc.id, 'material', material)
            standards = dsl.get('standards', [])
            if standards:
                _upsert_doc_meta(db, doc.id, 'standards', ','.join(standards))
            results.append((doc, rev, fb, created))
    db.commit()
    return results


# ----------------------------------------------------------------------------
# PDF Split helpers
# ----------------------------------------------------------------------------

PREVIEW_DIR = PROJECT_ROOT / 'storage' / 'previews'
PREVIEW_DIR.mkdir(parents=True, exist_ok=True)


def convert_dwg_to_dxf(file_blob_id: int, dwg_path: Path) -> Optional[Path]:
    """Convert a DWG file to DXF using the ODA File Converter (free tool from
    the Open Design Alliance). Returns the path to the cached DXF, or None if
    the converter is not configured or the conversion fails.

    ODA File Converter operates on directories (batch mode), so the source
    file is copied into a temp input folder and the resulting DXF copied out
    to a cached location keyed by file_blob_id.
    """
    dxf_cache = PREVIEW_DIR / f"{file_blob_id}_converted.dxf"
    if dxf_cache.exists() and dxf_cache.stat().st_size > 100:
        return dxf_cache

    oda_path = os.environ.get('ODA_CONVERTER_PATH', '').strip()
    if not oda_path or not os.path.isfile(oda_path):
        logger.warning("ODA_CONVERTER_PATH not configured or missing: %s", oda_path)
        return None

    import subprocess
    import tempfile
    import shutil

    with tempfile.TemporaryDirectory() as tmp:
        in_dir = Path(tmp) / 'in'
        out_dir = Path(tmp) / 'out'
        in_dir.mkdir()
        out_dir.mkdir()
        tmp_dwg = in_dir / f"{file_blob_id}.dwg"
        shutil.copy(str(dwg_path), str(tmp_dwg))

        # Args: <InputFolder> <OutputFolder> <OutVersion> <OutType> <Recurse> <Audit>
        logger.info("Running ODA File Converter to convert DWG → DXF for file %s", file_blob_id)
        try:
            result = subprocess.run(
                [oda_path, str(in_dir), str(out_dir), "ACAD2018", "DXF", "0", "1"],
                capture_output=True, text=True, timeout=90,
            )
        except subprocess.TimeoutExpired:
            logger.warning("ODA File Converter timed out for file %s", file_blob_id)
            return None
        except Exception as exc:
            logger.warning("ODA File Converter failed for file %s: %s", file_blob_id, exc)
            return None

        out_dxf = out_dir / f"{file_blob_id}.dxf"
        if out_dxf.exists() and out_dxf.stat().st_size > 100:
            shutil.copy(str(out_dxf), str(dxf_cache))
            return dxf_cache

        stderr = (result.stderr or '').strip() if result else ''
        stdout = (result.stdout or '').strip() if result else ''
        logger.warning(
            "ODA conversion produced no DXF output for file %s. stdout: %s | stderr: %s",
            file_blob_id, stdout[:300], stderr[:300],
        )
        return None


def pdf_page_info(pdf_bytes: bytes) -> dict:
    """Return page count and thumbnail data URIs for a PDF."""
    import fitz  # PyMuPDF
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages = []
    for i, page in enumerate(doc):
        pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
        png_bytes = pix.tobytes("png")
        import base64
        b64 = base64.b64encode(png_bytes).decode('ascii')
        pages.append({
            "index": i,
            "width": page.rect.width,
            "height": page.rect.height,
            "thumbnail": f"data:image/png;base64,{b64}",
        })
    doc.close()
    return {"page_count": len(pages), "pages": pages}


def pdf_split_pages(pdf_bytes: bytes, page_indices: list, rotations: dict = None) -> list:
    """Extract selected pages as separate PDF byte streams.
    rotations: {page_index: 0|90|180|270}
    Returns list of (page_index, pdf_bytes) tuples.
    """
    import fitz
    rotations = rotations or {}
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    results = []
    for idx in page_indices:
        if idx < 0 or idx >= len(doc):
            continue
        new_doc = fitz.open()
        new_doc.insert_pdf(doc, from_page=idx, to_page=idx)
        rot = rotations.get(idx, 0)
        if rot:
            for p in new_doc:
                p.set_rotation(rot)
        pdf_data = new_doc.tobytes()
        new_doc.close()
        results.append((idx, pdf_data))
    doc.close()
    return results


def commit_pdf_split(
    db: Session,
    pdf_bytes: bytes,
    page_indices: list,
    rotations: dict,
    org_name: str,
    project_code: str,
    project_name: str,
    base_number: str,
    base_title: str,
    rev_code: str,
    created_by: str,
    mode: str = 'separate',
) -> list:
    """Split a PDF and create documents/revisions in the DMS.
    mode: 'separate' = each page is a new Document; 'revisions' = all pages are revisions of one Document.
    Returns list of created (Document, Revision, FileBlob) tuples.
    """
    import io
    org, proj = ensure_org_project(db, org_name, project_code, project_name)
    split_results = pdf_split_pages(pdf_bytes, page_indices, rotations)
    created_items = []

    if mode == 'revisions':
        # All pages become revisions of a single document
        for page_idx, page_pdf in split_results:
            buf = io.BytesIO(page_pdf)
            doc, rev, fb, created = upsert_document_with_revision(
                db=db,
                org=org,
                project=proj,
                number=base_number,
                title=base_title,
                rev_code=f"{rev_code}-P{page_idx + 1}",
                fileobj=buf,
                filename=f"{base_number}_P{page_idx + 1}.pdf",
                created_by=created_by,
                status='Draft',
                metadata={'source': 'pdf-split', 'page_index': page_idx, 'type': 'pdf'},
            )
            _upsert_doc_meta(db, doc.id, 'part_type', 'pdf')
            _upsert_doc_meta(db, doc.id, 'source', 'pdf-split')
            _upsert_doc_meta(db, doc.id, 'file_type', 'pdf')
            created_items.append((doc, rev, fb))
    else:
        # Each page is a separate document
        for page_idx, page_pdf in split_results:
            buf = io.BytesIO(page_pdf)
            number = f"{base_number}-P{page_idx + 1}"
            title = f"{base_title} (Page {page_idx + 1})"
            doc, rev, fb, created = upsert_document_with_revision(
                db=db,
                org=org,
                project=proj,
                number=number,
                title=title,
                rev_code=rev_code,
                fileobj=buf,
                filename=f"{number}.pdf",
                created_by=created_by,
                status='Draft',
                metadata={'source': 'pdf-split', 'page_index': page_idx, 'type': 'pdf'},
            )
            _upsert_doc_meta(db, doc.id, 'part_type', 'pdf')
            _upsert_doc_meta(db, doc.id, 'source', 'pdf-split')
            _upsert_doc_meta(db, doc.id, 'file_type', 'pdf')
            created_items.append((doc, rev, fb))

    db.commit()
    return created_items


# ----------------------------------------------------------------------------
# CAD Preview helpers
# ----------------------------------------------------------------------------

def _merge_binary_stls(stl_paths: List[Path], output_path: Path) -> Path:
    """Merge multiple binary STL files into one binary STL file.
    Each input must have an 80-byte header, 4-byte triangle count, and
    50 bytes per triangle. Output is written to output_path.
    """
    import shutil
    header = b"DrawSync merged assembly" + b" " * (80 - 24)
    total_tris = 0
    triangle_data = bytearray()
    for stl_path in stl_paths:
        data = stl_path.read_bytes()
        if len(data) < 84:
            continue
        tris = struct.unpack("<I", data[80:84])[0]
        expected = 84 + tris * 50
        if len(data) < expected:
            # malformed binary STL — skip or truncate
            continue
        total_tris += tris
        triangle_data.extend(data[84:expected])
    output_path.write_bytes(header + struct.pack("<I", total_tris) + bytes(triangle_data))
    return output_path


def _split_stl_by_components(stl_path: Path, output_dir: Path, file_blob_id: int) -> list:
    """Split a binary STL into separate STLs by connected components.
    Each group of triangles sharing vertices becomes a separate part.
    Returns a list of dicts: [{name, stl_path, index}, ...]
    """
    import numpy as np

    output_dir.mkdir(parents=True, exist_ok=True)

    data = stl_path.read_bytes()
    if len(data) < 84:
        return [{"name": "Main", "stl_path": str(stl_path), "index": 0}]

    num_tris = struct.unpack_from("<I", data, 80)[0]
    if num_tris == 0:
        return [{"name": "Main", "stl_path": str(stl_path), "index": 0}]

    # Parse all triangles: each is 50 bytes (12 normal + 36 verts + 2 attr)
    triangles = []
    vertices_map = {}  # rounded vertex -> index
    vert_list = []

    for i in range(num_tris):
        offset = 84 + i * 50
        # Skip normal (12 bytes), read 3 vertices (36 bytes)
        v0 = struct.unpack_from("<3f", data, offset + 12)
        v1 = struct.unpack_from("<3f", data, offset + 24)
        v2 = struct.unpack_from("<3f", data, offset + 36)

        # Round vertices to merge near-duplicates (STL has duplicate verts)
        # Use 5 decimal places (10 nanometers) — fine enough to separate parts
        # that are close but not exactly touching, while still merging the
        # duplicate vertices within a single part.
        r0 = (round(v0[0], 5), round(v0[1], 5), round(v0[2], 5))
        r1 = (round(v1[0], 5), round(v1[1], 5), round(v1[2], 5))
        r2 = (round(v2[0], 5), round(v2[1], 5), round(v2[2], 5))

        for r in (r0, r1, r2):
            if r not in vertices_map:
                vertices_map[r] = len(vert_list)
                vert_list.append(r)

        triangles.append((vertices_map[r0], vertices_map[r1], vertices_map[r2]))

    # Union-Find over TRIANGLES (not vertices).  Two triangles are only
    # considered part of the same solid if they share a full EDGE (both
    # endpoints), which is how real manifold mesh surfaces are connected.
    #
    # Using shared-VERTEX connectivity (the previous approach) is too
    # permissive: eDrawings' STL export sometimes bridges two physically
    # separate solids inside a single CATPart with one degenerate triangle
    # that only touches each solid at a single coincident point (no shared
    # edge). That single triangle would fuse unrelated geometry into one
    # "component" and produce corrupted-looking shapes (e.g. a construction
    # shaft directly grafted onto a small gear body via a spike).
    parent = list(range(num_tris))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        px, py = find(x), find(y)
        if px != py:
            parent[px] = py

    edge_map = {}  # (min_vertex, max_vertex) -> [triangle_indices]
    for ti, (v0, v1, v2) in enumerate(triangles):
        for a, b in ((v0, v1), (v1, v2), (v2, v0)):
            key = (a, b) if a < b else (b, a)
            edge_map.setdefault(key, []).append(ti)

    for tri_list in edge_map.values():
        if len(tri_list) < 2:
            continue
        first = tri_list[0]
        for other in tri_list[1:]:
            union(first, other)

    # Group triangles by component (grouped by triangle index now)
    components = {}  # component_root -> [triangle_indices]
    for i in range(num_tris):
        root = find(i)
        if root not in components:
            components[root] = []
        components[root].append(i)

    # Filter out tiny components (likely noise/artifacts)
    # Keep components with > 0.2% of triangles or at least 2 triangles.
    # The previous threshold (1% / 10 min) was too aggressive and dropped
    # legitimate small parts like shafts, pins, and small gears in large
    # assemblies (e.g. a 100k-tri assembly would need 1000 tris per part).
    min_tris = max(2, num_tris // 500)
    big_components = {k: v for k, v in components.items() if len(v) >= min_tris}

    if len(big_components) <= 1:
        # Single component — return as one part
        return [{"name": "Main", "stl_path": str(stl_path), "index": 0}]

    # Try to guess part names by matching triangle counts with individual
    # CATPart exports.  Each component's triangle count should closely match
    # one of the individual CATPart STLs (cached in PREVIEW_DIR).
    part_info = []  # [(name, tri_count)]
    try:
        for pf in FILES_DIR.glob('*.CATPart'):
            pname = _guess_part_name(pf)
            if not pname:
                continue
            # Find the cached STL for this CATPart to get its triangle count
            # The STL filename is {file_blob_id}.stl — we need to find it
            # by matching the storage path.
            import glob
            stl_files = glob.glob(str(PREVIEW_DIR / "*.stl"))
            for stl_f in stl_files:
                # Check if this STL was generated from this CATPart
                # by comparing file sizes (rough heuristic)
                pass  # Too complex — use a simpler approach

            # Simpler: just collect unique names with their individual tri counts
            part_info.append(pname)
    except Exception:
        pass

    # Build a mapping of individual CATPart triangle counts -> name
    # by reading the cached STLs
    tri_to_name = {}
    try:
        import psycopg2
        db_url = os.environ.get('DRAWSYNC_DMS_DB', '')
        # Convert SQLAlchemy URL to plain psycopg2 URL
        db_url = db_url.replace('postgresql+psycopg2://', 'postgresql://')
        conn = psycopg2.connect(db_url)
        cur = conn.cursor()
        cur.execute("""
            SELECT f.id, f.storage_path, d.title
            FROM file_blobs f
            JOIN revisions r ON r.file_blob_id = f.id
            JOIN documents d ON d.id = r.document_id
            WHERE lower(f.ext) = 'catpart'
            ORDER BY r.id
        """)
        for fb_id, fb_path, doc_title in cur.fetchall():
            part_path = FILES_DIR / Path(fb_path).name
            pname = doc_title or _guess_part_name(part_path) or part_path.stem
            if not pname:
                continue
            stl_path = PREVIEW_DIR / f"{fb_id}.stl"
            if stl_path.exists() and stl_path.stat().st_size > 84:
                stl_data = stl_path.read_bytes()
                tris = struct.unpack_from("<I", stl_data, 80)[0]
                # Keep the first database-backed title for a triangle count;
                # repeated disconnected components of one physical part share
                # the same title and are named with a suffix below.
                if tris not in tri_to_name:
                    tri_to_name[tris] = pname
        cur.close()
        conn.close()
    except Exception:
        pass

    # Write each component as a separate STL
    result = []
    sorted_components = sorted(big_components.items(), key=lambda x: -len(x[1]))
    used_component_names = set()

    for idx, (root, tri_indices) in enumerate(sorted_components):
        part_stl = output_dir / f"part_{idx}.stl"
        part_tris = len(tri_indices)

        # Write binary STL for this component
        header = b'\0' * 80
        with open(part_stl, 'wb') as f:
            f.write(header)
            f.write(struct.pack("<I", part_tris))
            for ti in tri_indices:
                offset = 84 + ti * 50
                f.write(data[offset:offset + 50])

        # Name the part — try to match by triangle count first
        name = None
        if tri_to_name:
            # Try exact match first
            if part_tris in tri_to_name:
                name = tri_to_name[part_tris]
            else:
                # Try closest match within 5% tolerance
                best_diff = float('inf')
                for t, n in tri_to_name.items():
                    diff = abs(t - part_tris)
                    if diff < best_diff:
                        best_diff = diff
                        if best_diff <= max(10, part_tris * 0.05):
                            name = n
        if not name:
            name = f"Part_{idx + 1}"
        base_name = name
        suffix = 1
        while name in used_component_names:
            name = f"{base_name}_{suffix}"
            suffix += 1
        used_component_names.add(name)

        # Save name file
        name_file = output_dir / f"part_{idx}.name"
        name_file.write_text(name)

        result.append({"name": name, "stl_path": str(part_stl), "index": idx})
        logger.info("Split STL component %d: %s (%d triangles)", idx, name, part_tris)

    return result


def _guess_part_name(part_path: Path) -> Optional[str]:
    """Try to extract the original part name from a CATPart binary.
    CATIA V5 files contain the part name as a readable ASCII string.
    Returns None if no name could be extracted.
    """
    try:
        data = part_path.read_bytes()
        text = data.decode('ascii', errors='ignore')
        # CATIA part files contain the part name as a readable string.
        # Common patterns: "PartNumber", the part name appears near it.
        # Also look for known gear/mechanism part names.
        known_names = [
            'Gear_1', 'Middle_Gear', 'Planet_Carrier', 'Ring_Gear',
            'Sun_Gear', 'Shaft', 'Bearing', 'Housing', 'Support',
            'Carrier', 'Pinion', 'Gear', 'Planet', 'Sun', 'Ring',
        ]
        for name in known_names:
            if re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", text, re.IGNORECASE):
                return name
        # Try to find a PartNumber string and extract the name after it
        idx = text.find('PartNumber')
        if idx >= 0:
            # Look for a readable string near the PartNumber marker
            snippet = text[idx:idx + 200]
            # Filter to printable chars
            clean = ''.join(c if c.isprintable() else '|' for c in snippet)
            # Try to find a name-like token
            import re
            m = re.search(r'[A-Za-z][A-Za-z0-9_]{2,}', clean)
            if m:
                return m.group()
    except Exception:
        pass
    return None


def get_or_create_preview(file_blob_id: int, ext: str, source_path: Path) -> Path:
    """Get or create a preview STL file for a CAD file.
    Returns the path to the preview file.
    """
    ext_lower = ext.lower().lstrip('.')
    preview_path = PREVIEW_DIR / f"{file_blob_id}.stl"

    if ext_lower == 'stl':
        # STL can be served directly — symlink/copy to preview dir for consistency
        if not preview_path.exists():
            import shutil
            shutil.copy2(str(source_path), str(preview_path))
        return preview_path

    if preview_path.exists() and preview_path.stat().st_size > 100:
        return preview_path

    # If individual part STLs are already cached (e.g. from assembly endpoint),
    # merge them directly without re-running FreeCAD. This is much faster and
    # more reliable for large assemblies.
    parts_dir = PREVIEW_DIR / f"{file_blob_id}_parts"
    if parts_dir.exists() and any(parts_dir.glob("*.stl")):
        stl_paths = sorted(parts_dir.glob("*.stl"))
        logger.info("Merging %d cached part STLs for file %s", len(stl_paths), file_blob_id)
        _merge_binary_stls(stl_paths, preview_path)
        if preview_path.exists() and preview_path.stat().st_size > 100:
            return preview_path
        preview_path.unlink(missing_ok=True)

    if ext_lower in ('step', 'stp', 'iges', 'igs'):
        import subprocess
        import tempfile
        src = str(source_path).replace('\\', '/')
        out = str(preview_path).replace('\\', '/')
        script = tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False)
        script.write(f"""
import FreeCAD, Mesh, Import, Part, MeshPart
doc = FreeCAD.newDocument("tmp")
Import.insert("{src}", doc.Name)
shapes = [obj for obj in doc.Objects if hasattr(obj, 'Shape') and obj.Shape.Volume > 0]
if shapes:
    _meshes = [MeshPart.meshFromShape(Shape=s.Shape, Deflection=0.05) for s in shapes]
    Mesh.export(_meshes, "{out}")
FreeCAD.closeDocument("tmp")
""")
        script.close()
        freecad_path = os.environ.get('FREECAD_PATH', r'C:\Program Files\FreeCAD 1.1\bin\freecadcmd.exe')
        logger.info("Running FreeCAD merged STEP/IGES export for file %s", file_blob_id)
        result = subprocess.run([freecad_path, '--console', script.name], capture_output=True, text=True, timeout=120)
        os.unlink(script.name)
        if not preview_path.exists():
            stderr = (result.stderr or '').strip()
            stdout = (result.stdout or '').strip()
            logger.error("FreeCAD STEP export failed. stdout: %s | stderr: %s", stdout, stderr)
            raise RuntimeError(f"FreeCAD STEP conversion failed — no STL produced. stderr: {stderr[:500]}")
        return preview_path

    if ext_lower == 'fcstd':
        import subprocess
        import tempfile
        src = str(source_path).replace('\\', '/')
        out = str(preview_path).replace('\\', '/')
        script = tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False)
        script.write(f"""
import FreeCAD, Mesh
doc = FreeCAD.openDocument("{src}")
shapes = [obj for obj in doc.Objects if hasattr(obj, 'Shape') and obj.Shape.Volume > 0]
if shapes:
    Mesh.export(shapes, "{out}")
doc.close()
""")
        script.close()
        freecad_path = os.environ.get('FREECAD_PATH', r'C:\Program Files\FreeCAD 1.1\bin\freecadcmd.exe')
        logger.info("Running FreeCAD merged FCStd export for file %s", file_blob_id)
        result = subprocess.run([freecad_path, '--console', script.name], capture_output=True, text=True, timeout=120)
        os.unlink(script.name)
        if not preview_path.exists():
            stderr = (result.stderr or '').strip()
            stdout = (result.stdout or '').strip()
            logger.error("FreeCAD FCStd export failed. stdout: %s | stderr: %s", stdout, stderr)
            raise RuntimeError(f"FreeCAD conversion failed — no STL produced. stderr: {stderr[:500]}")
        return preview_path

    # ── eDrawings pre-conversion for proprietary CAD formats ──
    # eDrawings (free, by Dassault Systèmes) can open CATPart, CATProduct,
    # SolidWorks, Inventor, NX, SolidEdge, Pro/E and export to STL via its
    # ActiveX/COM API.  This is the primary converter for proprietary formats
    # because it handles assemblies (CATProduct) that cadmpeg cannot.
    _EDRAWINGS_SUPPORTED = (
        'catpart', 'catproduct',        # CATIA V5
        'sldprt', 'sldasm',             # SolidWorks
        'ipt', 'iam',                   # Autodesk Inventor
        'prt',                          # NX / Pro-E / SolidEdge (ambiguous)
    )

    if ext_lower in _EDRAWINGS_SUPPORTED:
        edraw_exe = os.environ.get('EDRAWINGS_CONVERTER', '').strip()
        if edraw_exe and os.path.isfile(edraw_exe):
            import subprocess as _sp
            import tempfile as _tf
            import shutil as _sh

            # For assemblies (CATProduct, SLDASM, IAM), eDrawings needs to
            # resolve referenced part files.  Create a temp directory with
            # the assembly and ALL same-type part files from storage, using
            # their original filenames so eDrawings can find them.
            with _tf.TemporaryDirectory(prefix='edraw_') as tmpdir:
                tmpdir = Path(tmpdir)
                is_assembly = ext_lower in ('catproduct', 'sldasm', 'iam')

                if is_assembly:
                    # Copy the assembly with a proper extension
                    asm_name = f"assembly.{ext_lower}"
                    asm_path = tmpdir / asm_name
                    _sh.copy2(str(source_path), str(asm_path))

                    # Find all part files of the same CAD family in storage
                    # and copy them with guessed original names.
                    part_ext_map = {
                        'catproduct': '.CATPart',
                        'sldasm': '.SLDPRT',
                        'iam': '.IPT',
                    }
                    part_ext = part_ext_map.get(ext_lower, '')
                    if part_ext:
                        # Prefer the original DMS document title for the CAD
                        # filename.  The CATProduct stores references by the
                        # original CATPart name; hashing the uploaded filename
                        # and guessing from arbitrary binary strings can map a
                        # Support/Union Join file to the wrong component.
                        original_names = {}
                        try:
                            db = get_session()
                            rows = (
                                db.query(FileBlob, Document)
                                .join(Revision, Revision.file_blob_id == FileBlob.id)
                                .join(Document, Document.id == Revision.document_id)
                                .filter(FileBlob.ext.ilike(part_ext.lstrip('.')))
                                .all()
                            )
                            for blob, doc in rows:
                                if doc.title:
                                    original_names[Path(blob.storage_path).name] = doc.title
                        except Exception:
                            logger.exception("Could not load original CAD part names")
                        finally:
                            try:
                                db.close()
                            except Exception:
                                pass

                        used_names = set()
                        for pf in FILES_DIR.glob(f'*{part_ext}'):
                            pname = original_names.get(pf.name) or _guess_part_name(pf)
                            if not pname:
                                pname = pf.stem
                            pname = re.sub(r'[^A-Za-z0-9_]+', '_', pname).strip('_')
                            if not pname:
                                pname = pf.stem
                            # Handle duplicate names without overwriting the
                            # first referenced component.
                            base_name = pname
                            suffix = 1
                            while pname in used_names:
                                pname = f"{base_name}_{suffix}"
                                suffix += 1
                            used_names.add(pname)
                            dst = tmpdir / f"{pname}{part_ext}"
                            _sh.copy2(str(pf), str(dst))
                            logger.info("Copied %s -> %s for assembly resolution",
                                        pf.name, dst.name)

                    input_for_edraw = str(asm_path)
                else:
                    # Single part file — copy with proper extension
                    part_name = f"part.{ext_lower}"
                    part_path = tmpdir / part_name
                    _sh.copy2(str(source_path), str(part_path))
                    input_for_edraw = str(part_path)

                out_stl = tmpdir / "output.stl"
                logger.info("Running eDrawings to convert %s → STL for file %s (acquiring lock...)", ext_lower, file_blob_id)
                # eDrawings COM control cannot handle concurrent access — serialize all calls.
                # The -timeout flag tells edraw_convert to abort after N seconds, but the
                # COM layer can sometimes hang past that (e.g. unsupported SolidWorks version,
                # license dialog, or corrupted file).  We enforce a hard subprocess timeout
                # and kill the entire process tree if it expires.
                with _edrawings_lock:
                    ed_proc = None
                    try:
                        ed_proc = _sp.Popen(
                            [edraw_exe, '-input', input_for_edraw,
                             '-output', str(out_stl), '-timeout', '60'],
                            stdout=_sp.PIPE, stderr=_sp.PIPE, text=True
                        )
                        stdout, stderr = ed_proc.communicate(timeout=90)
                        ed_result = _sp.CompletedProcess(
                            ed_proc.args, ed_proc.returncode, stdout, stderr)
                    except _sp.TimeoutExpired:
                        logger.error("eDrawings conversion TIMED OUT (90s) for file %s (%s). "
                                     "The file may be from an unsupported SolidWorks version "
                                     "or the eDrawings COM control hung.", file_blob_id, ext_lower)
                        # Kill the entire process tree — COM spawns child processes
                        # that subprocess.kill() won't reach.
                        if ed_proc:
                            try:
                                ed_proc.kill()
                            except Exception:
                                pass
                        try:
                            _sp.run(['taskkill', '/F', '/T', '/IM', 'edraw_convert.exe'],
                                    capture_output=True, timeout=5)
                        except Exception:
                            pass
                        try:
                            _sp.run(['taskkill', '/F', '/T', '/IM', 'eDrawingsHost.exe'],
                                    capture_output=True, timeout=5)
                        except Exception:
                            pass
                        # Fall through to cadmpeg / FreeCAD fallback
                        ed_result = None

                if ed_result is None or not out_stl.exists() or out_stl.stat().st_size < 84:
                    stderr = (ed_result.stderr if ed_result else '').strip()
                    stdout = (ed_result.stdout if ed_result else '').strip()
                    logger.error("eDrawings conversion failed for %s. stdout: %s | stderr: %s",
                                 ext_lower, stdout[:300], stderr[:300])
                    # Fall through to cadmpeg / FreeCAD fallback
                else:
                    # eDrawings produced a valid STL — copy to preview path
                    _sh.copy2(str(out_stl), str(preview_path))
                    logger.info("eDrawings STL created (%d bytes) for file %s",
                                preview_path.stat().st_size, file_blob_id)
                    return preview_path
            # If we get here, eDrawings failed — fall through to cadmpeg/FreeCAD

    # ── CADmpeg pre-conversion for proprietary formats ──
    # CADmpeg is a free open-source tool (https://github.com/cadmpeg/cadmpeg)
    # that can decode CATIA V5 .CATPart files and export to STEP without
    # needing CATIA installed.  We use it to convert proprietary formats to
    # STEP, then feed the STEP through the existing FreeCAD → STL pipeline.

    # Formats that FreeCAD can reliably import directly (mesh + BREP + DXF)
    _FREECAD_RELIABLE = ('obj', 'ply', '3mf', 'amf', 'dae', 'brep', 'dxf')

    # Proprietary formats that need conversion to STEP first.
    # cadmpeg-supported formats are tried with cadmpeg first; if cadmpeg
    # is not installed or fails, we fall back to FreeCAD's import (which
    # may work for some formats with addons), and finally to a helpful
    # error message telling the user to convert manually.
    _CADMPEG_SUPPORTED = ('catpart', 'catproduct')  # cadmpeg can decode these
    _PROPRIETARY_FORMATS = {
        'catpart': 'CATIA V5 Part',
        'catproduct': 'CATIA V5 Assembly',
        'catdrawing': 'CATIA V5 Drawing',
        'cgr': 'CATIA V5 CGR',
        'sldprt': 'SolidWorks Part',
        'sldasm': 'SolidWorks Assembly',
        'slddrw': 'SolidWorks Drawing',
        'ipt': 'Autodesk Inventor Part',
        'iam': 'Autodesk Inventor Assembly',
        'idw': 'Autodesk Inventor Drawing',
        'prt': 'Siemens NX Part',
        'dwg': 'AutoCAD Drawing',
        'gxw': 'GstarCAD Drawing',
        'x_t': 'Parasolid Text',
        'x_b': 'Parasolid Binary',
        'xmt_txt': 'Parasolid XMT Text',
        'xmt_bin': 'Parasolid XMT Binary',
        'sat': 'ACIS Text',
        'sab': 'ACIS Binary',
        'jt': 'Siemens JT',
    }

    # ── Step 1: If this is a cadmpeg-supported format, convert to STEP first ──
    if ext_lower in _CADMPEG_SUPPORTED:
        cadmpeg_path = os.environ.get('CADMPEG_PATH', '').strip()
        if cadmpeg_path and os.path.isfile(cadmpeg_path):
            step_path = PREVIEW_DIR / f"{file_blob_id}_converted.step"
            if not step_path.exists() or step_path.stat().st_size < 100:
                import subprocess as _sp
                src_escaped = str(source_path)
                out_escaped = str(step_path)
                logger.info("Running cadmpeg to convert %s → STEP for file %s", ext_lower, file_blob_id)
                cm_result = _sp.run(
                    [cadmpeg_path, 'convert', src_escaped, '-f', 'step', '-o', out_escaped],
                    capture_output=True, text=True, timeout=120
                )
                if not step_path.exists() or step_path.stat().st_size < 100:
                    stderr = (cm_result.stderr or '').strip()
                    logger.error("cadmpeg conversion failed for %s. stderr: %s", ext_lower, stderr[:500])
                    # CATProduct is an assembly file — it references external
                    # CATPart files but contains no geometry itself.
                    if ext_lower == 'catproduct':
                        raise RuntimeError(
                            "CATProduct is an assembly file that references external CATPart files "
                            "but does not contain geometry itself. To preview it, either: "
                            "(1) upload the individual CATPart files it references, or "
                            "(2) open the assembly in CATIA and export as a single STEP file, then upload that."
                        )
                    raise RuntimeError(
                        f"cadmpeg could not convert .{ext_lower} to STEP. "
                        f"The file may use an unsupported variant or be corrupted. "
                        f"Details: {stderr[:300]}"
                    )
            # Now convert the STEP to STL using the existing STEP pipeline
            logger.info("cadmpeg STEP created, now converting to STL via FreeCAD for file %s", file_blob_id)
            return get_or_create_preview(file_blob_id, 'step', step_path)
        # cadmpeg not installed — fall through to FreeCAD attempt, then error

    # ── Step 2: Try FreeCAD import for reliable formats + proprietary fallback ──
    if ext_lower in _FREECAD_RELIABLE or ext_lower in _PROPRIETARY_FORMATS:
        import subprocess
        import tempfile
        src = str(source_path).replace('\\', '/')
        out = str(preview_path).replace('\\', '/')
        script = tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False)
        script.write(f"""
import FreeCAD, Mesh, Import
doc = FreeCAD.newDocument("tmp")
try:
    Import.insert("{src}", doc.Name)
except Exception as e:
    import sys
    print("IMPORT_ERROR: " + str(e), file=sys.stderr)
shapes = [obj for obj in doc.Objects if hasattr(obj, 'Shape') and obj.Shape.Volume > 0]
if shapes:
    Mesh.export(shapes, "{out}")
else:
    # Try mesh-only objects (some importers create Mesh objects, not Shape)
    meshes = [obj for obj in doc.Objects if hasattr(obj, 'Mesh') and obj.Mesh.CountPoints > 0]
    if meshes:
        Mesh.export(meshes, "{out}")
FreeCAD.closeDocument("tmp")
""")
        script.close()
        freecad_path = os.environ.get('FREECAD_PATH', r'C:\Program Files\FreeCAD 1.1\bin\freecadcmd.exe')
        logger.info("Running FreeCAD generic import for %s file %s", ext_lower, file_blob_id)
        result = subprocess.run([freecad_path, '--console', script.name], capture_output=True, text=True, timeout=60)
        os.unlink(script.name)
        if not preview_path.exists() or preview_path.stat().st_size < 100:
            stderr = (result.stderr or '').strip()
            stdout = (result.stdout or '').strip()
            logger.error("FreeCAD generic import failed for %s. stdout: %s | stderr: %s", ext_lower, stdout, stderr)
            # Give a helpful, format-specific error message
            if ext_lower in _PROPRIETARY_FORMATS:
                sw_name = _PROPRIETARY_FORMATS[ext_lower]
                cadmpeg_hint = ""
                if ext_lower in _CADMPEG_SUPPORTED:
                    cadmpeg_hint = (
                        " Install cadmpeg (https://github.com/cadmpeg/cadmpeg) "
                        "and set CADMPEG_PATH in .env to enable automatic conversion, "
                        "or"
                    )
                raise RuntimeError(
                    f"Cannot preview {sw_name} (.{ext_lower}) directly.{cadmpeg_hint} "
                    f"convert the file to STEP (.step/.stp) or IGES (.iges/.igs) "
                    f"using {sw_name.split()[0]} or a CAD converter, then upload the converted file."
                )
            raise RuntimeError(
                f"Could not generate preview for .{ext_lower} file. "
                f"The file may be corrupted or use an unsupported feature. "
                f"stderr: {stderr[:500]}"
            )
        return preview_path

    raise ValueError(f"Unsupported file type for preview: {ext}")


def get_or_create_assembly_parts(file_blob_id: int, ext: str, source_path: Path) -> list:
    """Export each solid object in a STEP/FCStd assembly as a separate STL.
    Returns a list of dicts: [{name, stl_path, file_id}, ...]
    """
    ext_lower = ext.lower().lstrip('.')

    # STL files are single-part — return as one part
    if ext_lower == 'stl':
        preview_path = get_or_create_preview(file_blob_id, ext, source_path)
        return [{"name": "Main", "stl_path": str(preview_path), "index": 0}]

    # Check cache: look for existing part STLs
    parts_dir = PREVIEW_DIR / f"{file_blob_id}_parts"
    if parts_dir.exists() and any(parts_dir.glob("*.stl")):
        result = []
        for stl_file in sorted(parts_dir.glob("*.stl")):
            idx = int(stl_file.stem.split('_')[-1])
            name_file = parts_dir / f"part_{idx}.name"
            name = name_file.read_text().strip() if name_file.exists() else f"Part {idx}"
            result.append({"name": name, "stl_path": str(stl_file), "index": idx})
        if result:
            return result

    if ext_lower not in ('step', 'stp', 'fcstd', 'iges', 'igs'):
        # For proprietary formats (CATProduct, SLDPRT, etc.), convert to a
        # single merged STL first, then split it into connected components
        # so each physical part shows as a separate item in the viewer.
        preview_path = get_or_create_preview(file_blob_id, ext, source_path)
        if ext_lower in ('catproduct', 'sldasm', 'iam'):
            # Assembly — try to split into individual parts
            try:
                parts = _split_stl_by_components(preview_path, parts_dir, file_blob_id)
                if len(parts) > 1:
                    logger.info("Split %s assembly into %d parts for file %s",
                                ext_lower, len(parts), file_blob_id)
                    return parts
            except Exception as e:
                logger.warning("STL component split failed for file %s: %s", file_blob_id, e)
        # Fallback: single merged STL
        return [{"name": "Main", "stl_path": str(preview_path), "index": 0}]

    import subprocess
    import tempfile
    import json
    parts_dir.mkdir(parents=True, exist_ok=True)
    src = str(source_path).replace('\\', '/')
    parts_out = str(parts_dir).replace('\\', '/')
    manifest_path = parts_dir / "manifest.json"
    manifest_out = str(manifest_path).replace('\\', '/')

    if ext_lower in ('step', 'stp', 'iges', 'igs'):
        script = tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False)
        script.write(f"""
import FreeCAD, Mesh, Import, Part, MeshPart, json
doc = FreeCAD.newDocument("tmp")
Import.insert("{src}", doc.Name)
parts = []
idx = 0
used_names = set()
for obj in doc.Objects:
    if hasattr(obj, 'Shape') and obj.Shape.Volume > 0:
        out = "{parts_out}/part_" + str(idx) + ".stl"
        _mesh = MeshPart.meshFromShape(Shape=obj.Shape, Deflection=0.05)
        Mesh.export([_mesh], out)
        name = obj.Label or obj.Name or ("Part " + str(idx))
        base_name = name
        suffix = 1
        while name in used_names:
            name = base_name + "_" + str(suffix)
            suffix += 1
        used_names.add(name)
        with open("{parts_out}/part_" + str(idx) + ".name", "w") as f:
            f.write(name)
        parts.append({{"name": name, "index": idx}})
        idx += 1
with open("{manifest_out}", "w") as f:
    json.dump(parts, f)
FreeCAD.closeDocument("tmp")
""")
        script.close()
    else:  # fcstd
        script = tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False)
        script.write(f"""
import FreeCAD, Mesh, Import, Part, MeshPart, json
doc = FreeCAD.openDocument("{src}")
parts = []
idx = 0
used_names = set()
for obj in doc.Objects:
    if hasattr(obj, 'Shape') and obj.Shape.Volume > 0:
        out = "{parts_out}/part_" + str(idx) + ".stl"
        _mesh = MeshPart.meshFromShape(Shape=obj.Shape, Deflection=0.05)
        Mesh.export([_mesh], out)
        name = obj.Label or obj.Name or ("Part " + str(idx))
        base_name = name
        suffix = 1
        while name in used_names:
            name = base_name + "_" + str(suffix)
            suffix += 1
        used_names.add(name)
        with open("{parts_out}/part_" + str(idx) + ".name", "w") as f:
            f.write(name)
        parts.append({{"name": name, "index": idx}})
        idx += 1
with open("{manifest_out}", "w") as f:
    json.dump(parts, f)
doc.close()
""")
        script.close()

    freecad_path = os.environ.get('FREECAD_PATH', r'C:\Program Files\FreeCAD 1.1\bin\freecadcmd.exe')
    try:
        subprocess.run([freecad_path, '--console', script.name], capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        logger.warning("FreeCAD per-part export timed out for file %s, will try STL split fallback", file_blob_id)
    os.unlink(script.name)

    # Read manifest
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        result = []
        for p in manifest:
            stl_path = parts_dir / f"part_{p['index']}.stl"
            if stl_path.exists():
                result.append({"name": p["name"], "stl_path": str(stl_path), "index": p["index"]})
        if result:
            return result

    # Fallback: try merged STL + component splitting (same as proprietary formats)
    try:
        preview_path = get_or_create_preview(file_blob_id, ext, source_path)
        parts = _split_stl_by_components(preview_path, parts_dir, file_blob_id)
        if len(parts) > 1:
            logger.info("FreeCAD per-part export failed for %s, split merged STL into %d parts",
                        file_blob_id, len(parts))
            return parts
    except Exception as e:
        logger.warning("Fallback STL split failed for file %s: %s", file_blob_id, e)

    # Final fallback: single merged STL
    preview_path = get_or_create_preview(file_blob_id, ext, source_path)
    return [{"name": "Main", "stl_path": str(preview_path), "index": 0}]


# ---------------------------------------------------------------------------
# Mayo-inspired batch CAD format conversion
# ---------------------------------------------------------------------------

CONVERTIBLE_FORMATS = ('step', 'stp', 'iges', 'igs', 'stl', 'fcstd', 'obj', 'ply')
CONVERT_TARGETS = ('step', 'stl', 'iges', 'obj', 'ply')


def convert_file(source_path: Path, source_ext: str, target_format: str,
                 output_dir: Path = None, precision: float = 0.1) -> Path:
    """Convert a CAD file from one format to another using FreeCAD headless.

    Args:
        source_path: Path to the source CAD file.
        source_ext: Source file extension (without dot, e.g. 'step').
        target_format: Target format (e.g. 'stl', 'step', 'iges', 'obj', 'ply').
        output_dir: Directory for output file. Defaults to PREVIEW_DIR.
        precision: Mesh tessellation precision (0.01=fine, 1.0=coarse). Only
            affects mesh output formats (stl, obj, ply).

    Returns:
        Path to the converted output file.
    """
    src_ext = source_ext.lower().lstrip('.')
    tgt = target_format.lower().lstrip('.')
    if src_ext not in CONVERTIBLE_FORMATS:
        raise ValueError(f"Unsupported source format: {source_ext}")
    if tgt not in CONVERT_TARGETS:
        raise ValueError(f"Unsupported target format: {target_format}")
    if src_ext == tgt:
        raise ValueError("Source and target formats are the same")

    if output_dir is None:
        output_dir = PREVIEW_DIR / 'conversions'
    output_dir.mkdir(parents=True, exist_ok=True)

    stem = Path(source_path).stem
    out_path = output_dir / f"{stem}.{tgt}"
    src = str(source_path).replace('\\', '/')
    out = str(out_path).replace('\\', '/')

    import subprocess
    import tempfile

    # Build FreeCAD conversion script based on source/target combination
    if src_ext == 'fcstd':
        open_cmd = f'doc = FreeCAD.openDocument("{src}")'
        close_cmd = 'doc.close()'
    else:
        open_cmd = f'''
doc = FreeCAD.newDocument("convert")
Import.insert("{src}", doc.Name)'''
        close_cmd = 'FreeCAD.closeDocument("convert")'

    if tgt in ('stl', 'obj', 'ply'):
        # Mesh export with precision
        export_cmd = f'''shapes = [obj for obj in doc.Objects if hasattr(obj, 'Shape') and obj.Shape.Volume > 0]
if not shapes:
    raise Exception("No solid shapes found in document")
import MeshPart
_meshes = []
for s in shapes:
    _m = MeshPart.meshFromShape(Shape=s, Deflection={precision})
    _meshes.append(_m)
import Mesh as _Mesh
_Mesh.export(_meshes, "{out}")'''}
    elif tgt == 'step':
        export_cmd = f'''shapes = [obj for obj in doc.Objects if hasattr(obj, 'Shape') and obj.Shape.Volume > 0]
if not shapes:
    raise Exception("No solid shapes found in document")
Import.export(shapes, "{out}")'''
    elif tgt == 'iges':
        export_cmd = f'''shapes = [obj for obj in doc.Objects if hasattr(obj, 'Shape') and obj.Shape.Volume > 0]
if not shapes:
    raise Exception("No solid shapes found in document")
Import.export(shapes, "{out}")'''
    else:
        raise ValueError(f"Cannot export to {tgt}")

    script = tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False)
    script.write(f'''
import FreeCAD, Mesh, Import
{open_cmd}
{export_cmd}
{close_cmd}
''')
    script.close()

    freecad_path = os.environ.get('FREECAD_PATH', r'C:\Program Files\FreeCAD 1.1\bin\freecadcmd.exe')
    logger.info("Converting %s -> %s (precision=%s)", src_ext, tgt, precision)
    result = subprocess.run(
        [freecad_path, '--console', script.name],
        capture_output=True, text=True, timeout=240
    )
    os.unlink(script.name)

    if not out_path.exists():
        stderr = (result.stderr or '').strip()
        stdout = (result.stdout or '').strip()
        logger.error("Conversion failed. stdout: %s | stderr: %s", stdout, stderr)
        raise RuntimeError(f"Conversion failed: {stderr[:500]}")

    return out_path
