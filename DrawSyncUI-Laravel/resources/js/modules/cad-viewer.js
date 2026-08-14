import { API_BASE } from '../shared/constants.js';
// No _three import needed — cad-viewer uses this._t() from drawsync.js

export function cadViewerMixin() {
    return {
        // CAD Viewer module state
        cadViewerLoaded: false,
        cadViewerDocs: [],
        cadViewerSearch: '',
        cadViewerSelectedId: null,
        cadViewerSelectedDoc: null,
        cadViewerLoading: false,
        cadViewerMode: 'single', // 'single' | 'assembly'
        cadViewerFileUrl: '',
        cadViewerFileId: null,
        cadViewerMessages: [],
        // Isolated viewer state (not shared with CAD Forge)
        cvStlUrl: '',
        cvViewerDims: { x: 0, y: 0, z: 0, volume: 0 },
        cvViewerMeasureActive: false,
        cvViewerMeasureDistance: null,
        cvViewerClipActive: false,
        cvViewerBoundingBox: false,
        cvViewerWireframe: false,
        cvViewerExplodeActive: false,
        cvViewerExplodeFactor: 0,
        cvViewerAssemblyParts: [],
        cvViewerCurrentFace: 'iso',
        cvViewerGridVisible: true,
        cvViewerClipNormal: 'y',
        // Upload state
        cvUploadShow: false,       // toggle upload modal
        cvUploadTab: 'search',     // 'search' | 'upload'
        cvUploadFile: null,       // selected file
        cvUploadNumber: '',       // document number
        cvUploadTitle: '',        // document title
        cvUploadDrawingType: 'CAD', // drawing type
        cvUploadProjectId: '',     // project ID (optional)
        cvUploading: false,       // upload in progress
        cvUploadError: '',        // error message

        // Load DMS documents filtered to CAD-compatible types
        async loadCadViewerDocs() {
            this.cadViewerLoading = true;
            try {
                const resp = await fetch(`${API_BASE}/dms/documents`, {
                    headers: { 'Cache-Control': 'no-cache' }
                });
                if (!resp.ok) throw new Error('Failed to load documents');
                const data = await resp.json();
                // Filter to CAD-compatible file types
                const cadExts = [
                    // Mesh formats
                    'stl', 'obj', 'ply', '3mf', 'amf', 'dae',
                    // BREP / exchange
                    'step', 'stp', 'stpz', 'iges', 'igs', 'brep',
                    // FreeCAD
                    'fcstd',
                    // CATIA
                    'catpart', 'catproduct', 'catdrawing', 'cgr', 'model', 'exp',
                    // AutoCAD / 2D
                    'dwg', 'dxf', 'gxw',
                    // SolidWorks
                    'sldprt', 'sldasm', 'slddrw',
                    // Inventor
                    'ipt', 'iam', 'idw',
                    // NX
                    'prt', 'asm', 'session',
                    // Parasolid
                    'x_t', 'x_b', 'xmt_txt', 'xmt_bin', 'p_b', 'xmp_bin', 'p_t', 'xmp_txt',
                    // ACIS
                    'sat', 'sab', 'asat', 'asab',
                    // JT / XCGM
                    'jt', 'xcgm',
                    // Solid Edge
                    'par', 'psm',
                    // Other 3D
                    '3dxml', 'vda', '3dm',
                ];
                this.cadViewerDocs = (data.documents || []).filter(doc => {
                    if (!doc.revisions || doc.revisions.length === 0) return false;
                    const latestRev = doc.revisions[doc.revisions.length - 1];
                    if (!latestRev || !latestRev.file) return false;
                    const ext = (latestRev.file.ext || '').toLowerCase().replace(/^\.+/, '');
                    return cadExts.includes(ext);
                });
                this.cadViewerLoaded = true;
            } catch (err) {
                console.error('[CAD Viewer] load docs error:', err);
                this.cadViewerMessages.push({ role: 'system', content: `Failed to load documents: ${err.message}` });
            } finally {
                this.cadViewerLoading = false;
            }
        },

        cadViewerFilteredDocs() {
            if (!this.cadViewerSearch) return this.cadViewerDocs;
            const query = this.cadViewerSearch.toLowerCase().trim();
            const qTokens = query.split(/\s+/).filter(t => t.length > 0);

            const scored = this.cadViewerDocs.map(doc => {
                const number = (doc.number || '').toLowerCase();
                const title = (doc.title || '').toLowerCase();
                const numberTokens = number.split(/[-_\s]+/).filter(t => t);
                const titleTokens = title.split(/\s+/).filter(t => t);
                let score = 0;

                for (const qt of qTokens) {
                    // Exact substring match in number — highest weight
                    if (number.includes(qt)) {
                        score += 10;
                        // Prefix match bonus
                        if (number.startsWith(qt)) score += 5;
                    }
                    // Exact substring match in title
                    if (title.includes(qt)) {
                        score += 8;
                        if (title.startsWith(qt)) score += 4;
                    }
                    // Token-level matching (e.g. "brg" matches "BRG-001" token "brg")
                    for (const nt of numberTokens) {
                        if (nt === qt) score += 6;
                        else if (nt.startsWith(qt)) score += 4;
                        else if (nt.includes(qt)) score += 2;
                        // Fuzzy: check if query token chars appear in order
                        else if (this._fuzzyMatch(qt, nt)) score += 1;
                    }
                    for (const tt of titleTokens) {
                        if (tt === qt) score += 5;
                        else if (tt.startsWith(qt)) score += 3;
                        else if (tt.includes(qt)) score += 1;
                        else if (this._fuzzyMatch(qt, tt)) score += 0.5;
                    }
                }

                // Multi-token bonus: all query tokens matched something
                if (qTokens.length > 1 && score >= qTokens.length * 2) score += 3;

                return { doc, score };
            });

            return scored
                .filter(s => s.score > 0)
                .sort((a, b) => b.score - a.score)
                .map(s => s.doc);
        },

        // Simple fuzzy match: check if all chars of `query` appear in `target` in order
        _fuzzyMatch(query, target) {
            if (query.length === 0) return true;
            if (query.length > target.length) return false;
            let qi = 0;
            for (let ti = 0; ti < target.length && qi < query.length; ti++) {
                if (target[ti] === query[qi]) qi++;
            }
            return qi === query.length;
        },

        // Get the latest file info from a document
        _getDocFileInfo(doc) {
            if (!doc.revisions || doc.revisions.length === 0) return null;
            const rev = doc.revisions[doc.revisions.length - 1];
            return rev?.file || null;
        },

        // Load a document into the 3D viewer
        async cadViewerLoadDoc(doc) {
            const fileInfo = this._getDocFileInfo(doc);
            if (!fileInfo) {
                this.showToast('No file attached to this document', 'warning');
                return;
            }
            this.cadViewerSelectedId = doc.id;
            this.cadViewerSelectedDoc = doc;
            this.cadViewerFileId = fileInfo.id;
            const ext = (fileInfo.ext || '').toLowerCase().replace(/^\.+/, '');

            // Reset isolated viewer state
            this.cvViewerExplodeActive = false;
            this.cvViewerExplodeFactor = 0;
            this.cvViewerAssemblyParts = [];
            this.cvViewerDims = { x: 0, y: 0, z: 0, volume: 0 };
            this.cvViewerMeasureActive = false;
            this.cvViewerMeasureDistance = null;
            this.cvViewerClipActive = false;
            this.cvViewerBoundingBox = false;
            this.cvViewerWireframe = false;

            // Sync shared viewer state so stl-viewer methods work correctly
            this.viewerDims = this.cvViewerDims;
            this.viewerMeasureActive = false;
            this.viewerMeasureDistance = null;
            this.viewerClipActive = false;
            this.viewerBoundingBox = false;
            this.viewerWireframe = false;
            this.viewerExplodeActive = false;
            this.viewerExplodeFactor = 0;
            this.viewerAssemblyParts = [];
            this.cvMeasurePanelVisible = false;
            this.cvMeasureResults = '';
            this.cvMeasureActive = false;

            // 2D CAD files (DWG, DXF, GXW, etc.) — show 2D rendered preview
            const twoDExts = ['dwg', 'dxf', 'gxw', 'slddrw', 'catdrawing', 'idw'];
            if (twoDExts.includes(ext)) {
                const preview2dUrl = `${API_BASE}/dms/preview-2d/${fileInfo.id}`;
                this.cadViewerFileUrl = preview2dUrl;
                this.cadViewerMode = '2d';
                this.cvStlUrl = preview2dUrl;
                this.$nextTick(() => this.load2DPreview(preview2dUrl, 'cadviewer-container'));
                return;
            }

            const isAssembly = ['catproduct', 'sldasm', 'iam'].includes(ext);

            // STEP/IGES: try client-side occt-import-js first (more reliable
            // than backend GLB conversion which may not be configured).
            // Falls back to GLB → image preview automatically if occt fails.
            if (['step', 'stp', 'iges', 'igs'].includes(ext)) {
                const rawUrl = `${API_BASE}/dms/file/${fileInfo.id}`;
                const fileNameOverride = `file_${fileInfo.id}.${ext}`;
                this.cadViewerFileUrl = rawUrl;
                this.cadViewerMode = 'single';
                this.cvStlUrl = rawUrl;
                this.$nextTick(() => this.loadSTL(rawUrl, 'cadviewer-container', fileNameOverride));
                return;
            }

            // All other CAD formats use the backend GLB endpoint + three-cad-viewer
            {
                const glbUrl = `${API_BASE}/dms/preview/${fileInfo.id}/glb`;
                const fileNameOverride = `file_${fileInfo.id}.${ext}`;
                this.cadViewerFileUrl = glbUrl;
                this.cadViewerMode = isAssembly ? 'assembly' : 'single';
                this.cvStlUrl = glbUrl;
                this.$nextTick(() => this.loadGLBAssembly(glbUrl, 'cadviewer-container', fileNameOverride));
            }
        },

        // Load a 2D CAD preview (SVG or PNG) into the viewer container
        async load2DPreview(url, containerId) {
            const container = document.getElementById(containerId);
            if (!container) return;
            // Clear existing viewer content (keep empty state hidden)
            const emptyState = container.querySelector('.cad-viewer-empty-state');
            if (emptyState) emptyState.style.display = 'none';
            Array.from(container.children).forEach(child => {
                if (child !== emptyState) child.remove();
            });

            // Create 2D preview wrapper with toolbar
            const wrapper = document.createElement('div');
            wrapper.className = 'absolute inset-0 flex flex-col bg-slate-100';

            // Toolbar
            const toolbar = document.createElement('div');
            toolbar.className = 'flex items-center gap-2 px-3 py-1.5 bg-white border-b border-slate-200 text-xs text-slate-600 flex-shrink-0';
            toolbar.innerHTML = `
                <button class="px-2 py-1 rounded hover:bg-slate-100 transition-colors" onclick="this.dispatchEvent(new CustomEvent('zoom-out',{bubbles:true}))" title="Zoom out">
                    <i class="fas fa-search-minus"></i>
                </button>
                <button class="px-2 py-1 rounded hover:bg-slate-100 transition-colors" onclick="this.dispatchEvent(new CustomEvent('zoom-in',{bubbles:true}))" title="Zoom in">
                    <i class="fas fa-search-plus"></i>
                </button>
                <button class="px-2 py-1 rounded hover:bg-slate-100 transition-colors" onclick="this.dispatchEvent(new CustomEvent('zoom-fit',{bubbles:true}))" title="Fit to screen">
                    <i class="fas fa-expand"></i>
                </button>
                <span class="text-slate-400 ml-1">2D CAD Preview</span>
                <span class="ml-auto text-slate-400" id="cv2dStatus">Loading...</span>
            `;
            wrapper.appendChild(toolbar);

            // Scrollable content area
            const content = document.createElement('div');
            content.className = 'flex-1 overflow-auto flex items-center justify-center p-4 relative';
            content.style.cursor = 'grab';
            wrapper.appendChild(content);

            // Error fallback
            const errorDiv = document.createElement('div');
            errorDiv.className = 'hidden flex-col items-center justify-center text-slate-400 p-8';
            errorDiv.innerHTML = `
                <i class="fas fa-image text-4xl mb-3"></i>
                <p class="text-sm font-medium">Could not render 2D preview</p>
                <p class="text-xs mt-1">Download the file to view it in your CAD application</p>
            `;
            content.appendChild(errorDiv);

            container.appendChild(wrapper);

            // State for zoom/pan
            let zoomLevel = 1;
            let panX = 0, panY = 0;
            let isDragging = false;
            let dragStartX = 0, dragStartY = 0;
            let previewEl = null;

            const applyTransform = () => {
                if (previewEl) {
                    previewEl.style.transform = `translate(${panX}px, ${panY}px) scale(${zoomLevel})`;
                }
            };

            // Zoom controls
            wrapper.addEventListener('zoom-out', () => {
                zoomLevel = Math.max(0.1, zoomLevel * 0.8);
                applyTransform();
            });
            wrapper.addEventListener('zoom-in', () => {
                zoomLevel = Math.min(20, zoomLevel * 1.25);
                applyTransform();
            });
            wrapper.addEventListener('zoom-fit', () => {
                zoomLevel = 1; panX = 0; panY = 0;
                applyTransform();
            });

            // Mouse wheel zoom
            content.addEventListener('wheel', (e) => {
                e.preventDefault();
                const delta = e.deltaY > 0 ? 0.9 : 1.1;
                zoomLevel = Math.max(0.1, Math.min(20, zoomLevel * delta));
                applyTransform();
            }, { passive: false });

            // Pan (drag)
            content.addEventListener('mousedown', (e) => {
                if (e.target === previewEl || previewEl?.contains(e.target)) {
                    isDragging = true;
                    dragStartX = e.clientX - panX;
                    dragStartY = e.clientY - panY;
                    content.style.cursor = 'grabbing';
                }
            });
            content.addEventListener('mousemove', (e) => {
                if (isDragging) {
                    panX = e.clientX - dragStartX;
                    panY = e.clientY - dragStartY;
                    applyTransform();
                }
            });
            content.addEventListener('mouseup', () => {
                isDragging = false;
                content.style.cursor = 'grab';
            });
            content.addEventListener('mouseleave', () => {
                isDragging = false;
                content.style.cursor = 'grab';
            });

            // Fetch the 2D preview
            try {
                const resp = await fetch(url);
                if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
                const contentType = resp.headers.get('content-type') || '';

                if (contentType.includes('image/svg+xml') || contentType.includes('text/xml')) {
                    // SVG: embed inline for interactive zoom
                    const svgText = await resp.text();
                    const svgContainer = document.createElement('div');
                    svgContainer.className = 'relative';
                    svgContainer.style.transformOrigin = 'center center';
                    svgContainer.style.transition = 'transform 0.1s ease-out';
                    svgContainer.innerHTML = svgText;
                    // Style the SVG
                    const svgEl = svgContainer.querySelector('svg');
                    if (svgEl) {
                        svgEl.style.maxWidth = '100%';
                        svgEl.style.maxHeight = '100%';
                        svgEl.style.width = 'auto';
                        svgEl.style.height = 'auto';
                        svgEl.style.boxShadow = '0 4px 12px rgba(0,0,0,0.1)';
                        svgEl.style.border = '1px solid #e2e8f0';
                        svgEl.style.borderRadius = '8px';
                        svgEl.style.background = '#ffffff';
                    }
                    errorDiv.remove();
                    content.appendChild(svgContainer);
                    previewEl = svgContainer;
                    applyTransform();
                    const status = wrapper.querySelector('#cv2dStatus');
                    if (status) status.textContent = 'SVG vector preview';
                } else {
                    // PNG or other image: use img element
                    const blob = await resp.blob();
                    const imgUrl = URL.createObjectURL(blob);
                    const img = document.createElement('img');
                    img.src = imgUrl;
                    img.alt = '2D CAD Preview';
                    img.className = 'max-w-full max-h-full object-contain shadow-lg border border-slate-200 rounded-lg bg-white';
                    img.style.transformOrigin = 'center center';
                    img.style.transition = 'transform 0.1s ease-out';
                    img.onload = () => {
                        errorDiv.remove();
                        const status = wrapper.querySelector('#cv2dStatus');
                        if (status) status.textContent = 'Image preview';
                    };
                    img.onerror = () => {
                        img.remove();
                        errorDiv.classList.remove('hidden');
                        errorDiv.classList.add('flex');
                        const status = wrapper.querySelector('#cv2dStatus');
                        if (status) status.textContent = 'Failed to load';
                    };
                    content.appendChild(img);
                    previewEl = img;
                    applyTransform();
                }
            } catch (err) {
                errorDiv.classList.remove('hidden');
                errorDiv.classList.add('flex');
                const status = wrapper.querySelector('#cv2dStatus');
                if (status) status.textContent = 'Error: ' + err.message;
            }
        },

        // Format file size for display
        formatFileSize(bytes) {
            if (!bytes) return '—';
            if (bytes < 1024) return bytes + ' B';
            if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
            return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
        },

        // Get file extension icon
        cadViewerFileIcon(ext) {
            const e = (ext || '').toLowerCase().replace('.', '');
            const icons = {
                // Mesh
                stl: 'fa-cube', obj: 'fa-cube', ply: 'fa-cube',
                '3mf': 'fa-cube', amf: 'fa-cube', dae: 'fa-cube',
                // BREP / exchange
                step: 'fa-file-code', stp: 'fa-file-code', stpz: 'fa-file-code',
                iges: 'fa-file-code', igs: 'fa-file-code', brep: 'fa-file-code',
                // FreeCAD
                fcstd: 'fa-file-alt',
                // AutoCAD / 2D
                dwg: 'fa-drafting-compass', dxf: 'fa-drafting-compass', gxw: 'fa-drafting-compass',
                // SolidWorks
                sldprt: 'fa-cogs', sldasm: 'fa-cogs', slddrw: 'fa-cogs',
                // CATIA
                catpart: 'fa-cogs', catproduct: 'fa-cogs', catdrawing: 'fa-cogs',
                cgr: 'fa-cogs', model: 'fa-cogs', exp: 'fa-cogs',
                // Inventor
                ipt: 'fa-cogs', iam: 'fa-cogs', idw: 'fa-cogs',
                // NX
                prt: 'fa-cogs', asm: 'fa-cogs', session: 'fa-cogs',
                // Parasolid
                x_t: 'fa-cogs', x_b: 'fa-cogs', xmt_txt: 'fa-cogs', xmt_bin: 'fa-cogs',
                p_b: 'fa-cogs', xmp_bin: 'fa-cogs', p_t: 'fa-cogs', xmp_txt: 'fa-cogs',
                // ACIS
                sat: 'fa-cogs', sab: 'fa-cogs', asat: 'fa-cogs', asab: 'fa-cogs',
                // JT / XCGM
                jt: 'fa-cogs', xcgm: 'fa-cogs',
                // Solid Edge
                par: 'fa-cogs', psm: 'fa-cogs',
                // Other 3D
                '3dxml': 'fa-cogs', vda: 'fa-cogs', '3dm': 'fa-cogs',
            };
            return icons[e] || 'fa-file';
        },

        // Download the original uploaded file
        cvDownloadOriginal() {
            if (!this.cadViewerFileId) {
                this.showToast('No file to download', 'warning');
                return;
            }
            window.open(`${API_BASE}/dms/file/${this.cadViewerFileId}?download=true`, '_blank');
        },

        // Capture a screenshot of the current 3D view as PNG
        cvCaptureScreenshot() {
            const viewer = this._tcvViewer;
            if (!viewer || !viewer.renderer) {
                this.showToast('No 3D model loaded', 'warning');
                return;
            }
            try {
                // Force a render to ensure the framebuffer is up-to-date
                if (viewer.update) viewer.update();
                const canvas = viewer.renderer.domElement;
                const dataURL = canvas.toDataURL('image/png');
                const link = document.createElement('a');
                const name = this.cadViewerSelectedDoc?.number || 'cad';
                link.download = `${name}-screenshot-${Date.now()}.png`;
                link.href = dataURL;
                link.click();
                this.showToast('Screenshot saved', 'success');
            } catch (err) {
                console.error('[CAD Viewer] Screenshot failed:', err);
                this.showToast('Screenshot failed — check console', 'error');
            }
        },

        // ─── Upload Methods ────────────────────────────────

        // Close the current 3D model and return to empty state.
        // Disposes the Three.js viewer to free GPU memory.
        cvCloseViewer() {
            // Dispose the viewer (frees WebGL resources)
            if (this._tcvDisposeViewer) {
                this._tcvDisposeViewer();
            }
            // Reset all viewer state
            this.cvStlUrl = '';
            this.cadViewerSelectedDoc = null;
            this.viewerDims = { x: 0, y: 0, z: 0, volume: 0 };
            this.viewerAssemblyParts = [];
            this.viewerAssemblySearch = '';
            this.viewerSelectedPartIndex = null;
            this.viewerCurrentFace = 'iso';
            this.viewerOrtho = true;
            this.viewerAxesVisible = false;
            this.viewerGridXY = false;
            this.viewerGridXZ = false;
            this.viewerGridYZ = false;
            // Close all overlay panels
            this.cvPanelModelTree = false;
            this.cvPanelView = false;
            this.cvPanelMeasure = false;
            this.cvPanelClip = false;
            this.cvPanelExplode = false;
            // Reset clip state
            this.cvClipX = false; this.cvClipY = false; this.cvClipZ = false;
            this.cvClipXValue = 50; this.cvClipYValue = 50; this.cvClipZValue = 50;
            this.cvClipIntersection = false;
            // Reset explode state
            this.cvExplodeActive = false; this.cvExplodeFactor = 0;
            // Reset measure state
            this.cvMeasureActive = null; this.cvMeasureResults = '';
            this.cvMeasureType = 'vertex'; this.cvMeasureUnit = 'mm';
            this.cvMeasureHint = ''; this.cvMeasureTable = null;
            this._cvLastMeasureResponse = null; this._cvActiveMeasureTool = null;
            this._cvLastPickedPoint = null;
            this._cvOrigDistanceHandleSelection = null;
            this._cvOrigHandleSelectedObj = null;
            // Clear the canvas container — remove ALL viewer DOM, not just canvases.
            // The Three.js viewer creates wrapper divs (tcv_cad_viewer, tcv_cad_body,
            // tcv_cad_view) with black backgrounds that would cover the empty state.
            const container = document.getElementById('cadviewer-container');
            if (container) {
                // The vendor dispose() may remove every child, including the
                // Alpine empty state. Remove the viewer DOM and reliably restore
                // the prompt so another file can be opened.
                let emptyState = container.querySelector('.cad-viewer-empty-state');
                Array.from(container.children).forEach(child => {
                    if (child !== emptyState) child.remove();
                });

                if (!emptyState) {
                    emptyState = document.createElement('div');
                    emptyState.className = 'cad-viewer-empty-state absolute inset-0 flex items-center justify-center flex-col pointer-events-none z-10 gap-3';
                    emptyState.innerHTML = `
                        <i class="fas fa-cubes text-[72px] text-slate-300"></i>
                        <div class="text-center">
                            <p class="text-slate-500 font-semibold text-sm">Select a CAD file to inspect</p>
                            <p class="text-slate-400 text-xs mt-1">STEP &bull; STL &bull; IGES &bull; FCStd &bull; SolidWorks &bull; CATIA &bull; AutoCAD &bull; Inventor &bull; NX &bull; +more</p>
                        </div>
                        <button type="button" class="cad-viewer-upload-empty mt-1 px-4 py-2 bg-[#268BD2] text-white text-xs font-bold rounded-lg hover:bg-[#268BD2]/90 transition-colors shadow-sm flex items-center gap-2 pointer-events-auto">
                            <i class="fas fa-cloud-arrow-up text-[11px]"></i> Upload a CAD File
                        </button>`;
                    container.appendChild(emptyState);
                    emptyState.querySelector('.cad-viewer-upload-empty')?.addEventListener('click', () => this.cvOpenUpload());
                }
                emptyState.style.display = '';
            }
        },

        // Open upload modal
        async cvOpenUpload() {
            this.cvUploadShow = true;
            this.cvUploadTab = 'search';
            this.cvUploadError = '';
            this.cvUploadFile = null;
            this.cvUploadNumber = '';
            this.cvUploadTitle = '';
            this.cvUploadDrawingType = 'CAD';
            this.cvUploadProjectId = this.dashSelectedProject?.id || '';
            // Ensure projects are loaded
            if (!this.dashProjects || this.dashProjects.length === 0) {
                await this.loadDashProjects();
            }
            // Load documents if not already loaded
            if (!this.cadViewerLoaded) {
                this.loadCadViewerDocs();
            }
        },

        // Close upload modal
        cvCloseUpload() {
            this.cvUploadShow = false;
            this.cvUploadError = '';
            this.cvUploading = false;
        },

        // Handle file selection — auto-fill number/title from filename
        cvOnFileSelect(event) {
            const file = event.target.files[0];
            if (!file) return;
            this.cvUploadFile = file;
            // Auto-fill number/title from filename (without extension)
            const name = file.name.replace(/\.[^.]+$/, '');
            if (!this.cvUploadNumber) this.cvUploadNumber = name.toUpperCase().replace(/\s+/g, '-');
            if (!this.cvUploadTitle) this.cvUploadTitle = name;
        },

        // Submit upload to backend
        async cvSubmitUpload() {
            if (!this.cvUploadFile) {
                this.cvUploadError = 'Please select a file';
                return;
            }
            if (!this.cvUploadNumber.trim()) {
                this.cvUploadError = 'Document number is required';
                return;
            }
            if (!this.cvUploadTitle.trim()) {
                this.cvUploadError = 'Document title is required';
                return;
            }
            this.cvUploading = true;
            this.cvUploadError = '';
            try {
                const formData = new FormData();
                formData.append('file', this.cvUploadFile);
                formData.append('part_number', this.cvUploadNumber.trim());
                formData.append('item_name', this.cvUploadTitle.trim());
                formData.append('drawing_type', this.cvUploadDrawingType);
                formData.append('rev_code', 'A');
                if (this.cvUploadProjectId) formData.append('project_id', this.cvUploadProjectId);

                const resp = await fetch(`${API_BASE}/dms/ocr-commit`, {
                    method: 'POST',
                    body: formData,
                });
                if (!resp.ok) {
                    const err = await resp.json().catch(() => ({ detail: 'Upload failed' }));
                    throw new Error(err.detail);
                }
                const data = await resp.json();
                this.showToast('✅ CAD document uploaded successfully', 'success');
                this.cvCloseUpload();
                // Refresh document list
                this.cadViewerLoaded = false;
                await this.loadCadViewerDocs();
                // Auto-load the newly uploaded document
                if (data.document_id) {
                    const newDoc = this.cadViewerDocs.find(d => d.id === data.document_id);
                    if (newDoc) {
                        this.cadViewerLoadDoc(newDoc);
                    } else {
                        console.warn('[CAD Viewer] Uploaded doc not found in filtered list. It may not be a CAD file type.');
                    }
                }
            } catch (err) {
                this.cvUploadError = err.message;
            } finally {
                this.cvUploading = false;
            }
        },
    };
}
