import { API_BASE } from '../shared/constants.js';
export function workspaceMixin() {
    return {
        // Customer Management State (Level 1)
        custLoaded: false,
        custLoading: false,
        custList: [],
        custSearch: '',
        custSelected: null,
        custSelectedProjects: [],
        showCustModal: false,
        custEditId: null,
        custForm: { name: '', address: '' },
        custFormError: '',
        custFormSaving: false,

        // Part Registration State (Level 2)
        partLoaded: false,
        partLoading: false,
        partList: [],
        partProject: null,
        partCustomer: null,
        partSearch: '',
        partSelected: null,
        partDocuments: [],
        showPartModal: false,
        partEditId: null,
        partForm: { part_number: '', part_name: '', notes: '' },
        partFormError: '',
        partFormSaving: false,
        // Project Documents Hub (Level 2)
        designCategoryView: false,
        engineeringTab: 'machine',       // Row 1: machine / tooling / electrical
        designCategoryTab: 'drawing',    // Row 2: drawing / assembly / cad
        designCategoryLoading: false,
        designCategoryParts: {},
        designCategoryDocs: {},          // 2D map: docs[engineeringTab][categoryTab]
        projectAllDocs: [],              // raw flat list from API
        designCategoryUploading: false,
        designCategoryUploadError: '',
        designCategoryUploadForm: { title: '', category: 'drawing', file: null },
        workspaceViewMode: 'grid', // 'grid' or 'list'
        docSearch: '',             // document search filter in design category view
        projectParts: [],
        selectedPartId: '',
        newPartMode: false,
        newPartForm: { part_number: '', part_name: '' },
        // Part Detail / Drawing Upload State (Level 3)
        partDetailView: false,
        partDetailData: null,
        partDetailDocs: [],
        partDetailGrouped: {},
        partPreviewDoc: null,

        // Drawing Detail Drawer + Related Files State
        showDrawingDrawer: false,
        drawerDoc: null,
        drawerAttachments: [],
        showAttachmentUpload: false,
        attachmentForm: { category: 'other', description: '', file: null },
        attachmentUploading: false,

        // Helper: get icon class for a file extension
        fileIconFor(ext) {
            const e = (ext || '').toLowerCase().replace(/^\./, '');
            const map = {
                pdf: 'fa-file-pdf',
                doc: 'fa-file-word', docx: 'fa-file-word',
                xls: 'fa-file-excel', xlsx: 'fa-file-excel', csv: 'fa-file-csv',
                ppt: 'fa-file-powerpoint', pptx: 'fa-file-powerpoint',
                jpg: 'fa-file-image', jpeg: 'fa-file-image', jpe: 'fa-file-image', png: 'fa-file-image', gif: 'fa-file-image', webp: 'fa-file-image', bmp: 'fa-file-image', svg: 'fa-file-image', tif: 'fa-file-image', tiff: 'fa-file-image', heic: 'fa-file-image', heif: 'fa-file-image',
                // 3D CAD
                step: 'fa-cube', stp: 'fa-cube', stpz: 'fa-cube', stl: 'fa-cube', iges: 'fa-cube', igs: 'fa-cube', brep: 'fa-cube', fcstd: 'fa-cube',
                obj: 'fa-cube', ply: 'fa-cube', '3mf': 'fa-cube', amf: 'fa-cube', dae: 'fa-cube',
                sldprt: 'fa-cogs', sldasm: 'fa-cogs', slddrw: 'fa-cogs',
                catpart: 'fa-cogs', catproduct: 'fa-cogs', catdrawing: 'fa-cogs', cgr: 'fa-cogs', model: 'fa-cogs', exp: 'fa-cogs',
                ipt: 'fa-cogs', iam: 'fa-cogs', idw: 'fa-cogs',
                prt: 'fa-cogs', asm: 'fa-cogs', session: 'fa-cogs',
                x_t: 'fa-cogs', x_b: 'fa-cogs', xmt_txt: 'fa-cogs', xmt_bin: 'fa-cogs',
                p_b: 'fa-cogs', xmp_bin: 'fa-cogs', p_t: 'fa-cogs', xmp_txt: 'fa-cogs',
                sat: 'fa-cogs', sab: 'fa-cogs', asat: 'fa-cogs', asab: 'fa-cogs',
                jt: 'fa-cogs', xcgm: 'fa-cogs',
                par: 'fa-cogs', psm: 'fa-cogs', '3dxml': 'fa-cogs', vda: 'fa-cogs', '3dm': 'fa-cogs',
                // 2D CAD
                dwg: 'fa-drafting-compass', dxf: 'fa-drafting-compass', gxw: 'fa-drafting-compass',
                // Office / Illustrator
                ai: 'fa-file-image',
                // Text / Code
                txt: 'fa-file-lines', md: 'fa-file-lines', nc: 'fa-file-lines', ncd: 'fa-file-lines',
                min: 'fa-file-lines', mpf: 'fa-file-lines', eia: 'fa-file-lines', h: 'fa-file-lines',
                // Archives
                zip: 'fa-file-zipper', rar: 'fa-file-zipper', '7z': 'fa-file-zipper',
                // Media
                mp4: 'fa-file-video', mov: 'fa-file-video', avi: 'fa-file-video',
                mp3: 'fa-file-audio', wav: 'fa-file-audio'
            };
            return map[e] || 'fa-file';
        },
        isImageFile(ext) {
            const e = (ext || '').toLowerCase().replace(/^\./, '');
            return ['jpg','jpeg','jpe','png','gif','webp','bmp','svg','tif','tiff','heic','heif'].includes(e);
        },
        isThumbnailFile(ext) {
            const e = (ext || '').toLowerCase().replace(/^\./, '');
            if (e === 'pdf' || this.isImageFile(e)) return true;
            if (this.isCadFile(e)) return true;
            if (this.isOfficeFile(e)) return true;
            if (this.isTextFile(e)) return true;
            return false;
        },
        isOfficeFile(ext) {
            const e = (ext || '').toLowerCase().replace(/^\./, '');
            return ['xls','xlsx','csv','doc','docx','ppt','pptx','ai'].includes(e);
        },
        isTextFile(ext) {
            const e = (ext || '').toLowerCase().replace(/^\./, '');
            return ['txt','nc','ncd','min','mpf','eia','h','md'].includes(e);
        },
        isCadFile(ext) {
            const e = (ext || '').toLowerCase().replace(/^\./, '');
            return [
                // Mesh formats
                'stl', 'obj', 'ply', '3mf', 'amf', 'dae',
                // BREP / CAD exchange
                'step', 'stp', 'stpz', 'iges', 'igs', 'brep',
                // FreeCAD native
                'fcstd',
                // AutoCAD / 2D
                'dwg', 'dxf',
                // SolidWorks
                'sldprt', 'sldasm', 'slddrw',
                // CATIA
                'catpart', 'catproduct', 'catdrawing', 'cgr', 'model', 'exp',
                // Inventor
                'ipt', 'iam', 'idw',
                // NX / Unigraphics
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
                // GstarCAD
                'gxw',
            ].includes(e);
        },
        is2dCadFile(ext) {
            const e = (ext || '').toLowerCase().replace(/^\./, '');
            return ['dwg', 'dxf', 'gxw'].includes(e);
        },
        preview2dUrl(fileId) {
            return `${API_BASE}/dms/preview-2d/` + fileId;
        },
        cadPreviewUrl(fileId) {
            return `${API_BASE}/dms/preview/` + fileId;
        },
        fileDownloadUrl(fileId) {
            return `${API_BASE}/dms/file/` + fileId + '?download=true';
        },
        filePreviewUrl(fileId) {
            return `${API_BASE}/dms/file/` + fileId;
        },
        fileThumbnailUrl(fileId, ext) {
            const e = (ext || '').toLowerCase().replace(/^\./, '');
            // Images are served directly via /dms/file/, PDFs and CAD files
            // go through the /dms/thumbnail/ renderer endpoint.
            if (this.isImageFile(e)) {
                return this.filePreviewUrl(fileId);
            }
            // Add cache-buster for CAD, office, text files (which may be generated async)
            const bust = (this.isCadFile(e) || this.isOfficeFile(e) || this.isTextFile(e)) ? `?t=${this._thumbBust(fileId)}` : '';
            return `${API_BASE}/dms/thumbnail/${fileId}${bust}`;
        },
        _thumbBustCache: {},
        _thumbBust(fileId) {
            return this._thumbBustCache[fileId] || Date.now();
        },
        onThumbError(doc) {
            const e = (doc.latest_ext || '').toLowerCase().replace(/^\./, '');
            // Retry for CAD, office, text files (thumbnail may still be generating in background)
            if ((this.isCadFile(e) || this.isOfficeFile(e) || this.isTextFile(e)) && (doc._thumbRetries || 0) < 3) {
                doc._thumbRetries = (doc._thumbRetries || 0) + 1;
                // Update cache-buster and retry after 3s
                setTimeout(() => {
                    this._thumbBustCache[doc.latest_file_id] = Date.now();
                    doc._thumbFailed = false;
                }, 3000);
            } else {
                doc._thumbFailed = true;
            }
        },

        // ─── Customer Methods (Level 1) ─────────────────────────
        async loadCustomers() {
            this.custLoading = true;
            try {
                const resp = await fetch(`${API_BASE}/dms/customers?_=` + Date.now(), {
                    cache: 'no-store', headers: { 'Cache-Control': 'no-cache' }
                });
                if (!resp.ok) throw new Error('Failed to fetch customers');
                const data = await resp.json();
                this.custList = data.customers || [];
                this.custLoaded = true;
            } catch (err) {
                console.error('[Customers] load error:', err);
                this.showToast('Failed to load customers', 'error');
            } finally {
                this.custLoading = false;
            }
        },

        async selectCustomer(c) {
            this.custSelected = c;
            try {
                const resp = await fetch(`${API_BASE}/dms/customers/${c.id}/projects?_=${Date.now()}`, {
                    cache: 'no-store', headers: { 'Cache-Control': 'no-cache' }
                });
                if (!resp.ok) throw new Error('Failed');
                const data = await resp.json();
                this.custSelectedProjects = data.projects || [];
            } catch (err) {
                console.error('[Customers] select error:', err);
                this.showToast('Failed to load customer projects', 'error');
                this.custSelectedProjects = [];
            }
        },

        async saveCustomer() {
            if (!this.custForm.name.trim()) { this.custFormError = 'Name is required'; return; }
            this.custFormSaving = true;
            this.custFormError = '';
            try {
                const url = this.custEditId
                    ? `${API_BASE}/dms/customers/${this.custEditId}`
                    : `${API_BASE}/dms/customers`;
                const method = this.custEditId ? 'PUT' : 'POST';
                const resp = await fetch(url, {
                    method, headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(this.custForm)
                });
                if (!resp.ok) { const e = await resp.json(); throw new Error(e.detail || 'Failed'); }
                this.showCustModal = false;
                await this.loadCustomers();
            } catch (err) {
                this.custFormError = err.message;
            } finally {
                this.custFormSaving = false;
            }
        },

        async deleteCustomer(id) {
            if (!confirm('Delete this customer?')) return;
            try {
                const resp = await fetch(`${API_BASE}/dms/customers/${id}`, {method: 'DELETE'});
                if (!resp.ok) { const e = await resp.json(); this.showToast(e.detail || 'Failed', 'error'); return; }
                await this.loadCustomers();
                this.showToast('Customer deleted', 'success');
            } catch (err) {
                this.showToast('Error: ' + err.message, 'error');
            }
        },

        // ─── Part Methods (Level 2) ──────────────────────────────
        async openProjectParts(proj) {
            this.partCustomer = this.custSelected;
            this.custSelected = null;
            this.partProject = proj;
            this.partDetailView = false;
            this.partDetailData = null;
            await this.openDesignCategories(proj);
        },

        // Parse a drawing_type string into { engineering, category }
        parseDocType(drawingType) {
            const dt = (drawingType || '').toLowerCase().trim();
            let engineering = null;
            if (dt.startsWith('machine')) engineering = 'machine';
            else if (dt.startsWith('tooling')) engineering = 'tooling';
            else if (dt.startsWith('electrical')) engineering = 'electrical';
            let category = 'drawing';
            if (dt.includes('assembly')) category = 'assembly';
            else if (dt.includes('cad')) category = 'cad';
            else if (dt.includes('drawing') || dt === '') category = 'drawing';
            return { engineering, category };
        },

        // Build 2D map from flat doc list
        buildDocMap(docs) {
            const engTypes = ['machine', 'tooling', 'electrical'];
            const catTypes = ['drawing', 'assembly', 'cad'];
            const map = {};
            for (const eng of engTypes) {
                map[eng] = {};
                for (const cat of catTypes) map[eng][cat] = [];
            }
            for (const doc of docs) {
                const { engineering, category } = this.parseDocType(doc.drawing_type);
                if (engineering) {
                    map[engineering][category].push(doc);
                } else {
                    // Generic docs (no engineering prefix) go into all three
                    for (const eng of engTypes) map[eng][category].push(doc);
                }
            }
            return map;
        },

        // Get docs for current tab selection, filtered by docSearch
        currentTabDocs() {
            if (!this.designCategoryDocs[this.engineeringTab]) return [];
            let docs = this.designCategoryDocs[this.engineeringTab][this.designCategoryTab] || [];
            if (this.docSearch && this.docSearch.trim()) {
                const q = this.docSearch.toLowerCase().trim();
                docs = docs.filter(d =>
                    (d.number || '').toLowerCase().includes(q) ||
                    (d.title || '').toLowerCase().includes(q) ||
                    (d.part_number || '').toLowerCase().includes(q)
                );
            }
            return docs;
        },

        async openDesignCategories(proj) {
            this.partProject = proj;
            this.designCategoryView = true;
            this.engineeringTab = 'machine';
            this.designCategoryTab = 'drawing';
            this.designCategoryLoading = true;
            this.selectedPartId = '';
            this.newPartMode = false;
            this.newPartForm = { part_number: '', part_name: '' };
            try {
                const cb = '?_=' + Date.now();
                const hdrs = { cache: 'no-store', headers: { 'Cache-Control': 'no-cache' } };
                const [docsResp, partsResp] = await Promise.all([
                    fetch(`${API_BASE}/dms/projects/${proj.id}/documents${cb}`, hdrs),
                    fetch(`${API_BASE}/dms/projects/${proj.id}/parts${cb}`, hdrs),
                ]);
                if (!docsResp.ok) throw new Error('Failed to load project documents');
                const data = await docsResp.json();
                const groups = data.groups || {};
                this.projectAllDocs = Object.values(groups).flat();
                this.designCategoryDocs = this.buildDocMap(this.projectAllDocs);
                if (partsResp.ok) {
                    const partsData = await partsResp.json();
                    this.projectParts = partsData.parts || [];
                }
            } catch (err) {
                console.error('[ProjectDocuments] load error:', err);
                this.showToast('Failed to load project documents', 'error');
                this.projectAllDocs = [];
                this.designCategoryDocs = this.buildDocMap([]);
                this.projectParts = [];
            } finally {
                this.designCategoryLoading = false;
            }
        },

        async refreshDesignCategoryDocs() {
            const proj = this.partProject;
            if (!proj) return;
            try {
                const resp = await fetch(`${API_BASE}/dms/projects/${proj.id}/documents?_=${Date.now()}`, {
                    cache: 'no-store', headers: { 'Cache-Control': 'no-cache' }
                });
                if (!resp.ok) return;
                const data = await resp.json();
                const groups = data.groups || {};
                this.projectAllDocs = Object.values(groups).flat();
                this.designCategoryDocs = this.buildDocMap(this.projectAllDocs);
            } catch (err) {
                console.error('[ProjectDocuments] refresh error:', err);
            }
        },

        async uploadDesignCategoryDrawing() {
            if (!this.designCategoryUploadForm.file) {
                this.designCategoryUploadError = 'Please select a file'; return;
            }
            if (!this.designCategoryUploadForm.title.trim()) {
                this.designCategoryUploadError = 'Title is required'; return;
            }
            this.designCategoryUploading = true;
            this.designCategoryUploadError = '';
            try {
                const engNames = {
                    machine: 'Machine',
                    tooling: 'Tooling',
                    electrical: 'Electrical'
                };
                const catNames = {
                    drawing: 'Drawing',
                    assembly: 'Assembly drawing',
                    cad: 'CAD'
                };
                const eng = this.engineeringTab || 'machine';
                const cat = this.designCategoryUploadForm.category || 'drawing';
                const drawingType = `${engNames[eng]} ${catNames[cat]}`;

                const formData = new FormData();
                formData.append('file', this.designCategoryUploadForm.file);
                formData.append('project_id', this.partProject.id);
                formData.append('project_code', this.partProject.code);
                formData.append('drawing_type', drawingType);
                formData.append('item_name', this.designCategoryUploadForm.title);
                formData.append('part_number', `${this.partProject.code}-${engNames[eng].toUpperCase()}-${catNames[cat].toUpperCase()}-${Date.now()}`);
                const resp = await fetch(`${API_BASE}/dms/ocr-commit`, {
                    method: 'POST',
                    body: formData
                });
                if (!resp.ok) { const e = await resp.json(); throw new Error(e.detail || 'Upload failed'); }
                this.designCategoryUploadForm.title = '';
                this.designCategoryUploadForm.file = null;
                if (this.$refs.dcFileInput) this.$refs.dcFileInput.value = '';
                await this.refreshDesignCategoryDocs();
            } catch (err) {
                this.designCategoryUploadError = err.message;
            } finally {
                this.designCategoryUploading = false;
            }
        },

        async savePart() {
            if (!this.partForm.part_number.trim() || !this.partForm.part_name.trim()) {
                this.partFormError = 'Part number and name are required'; return;
            }
            this.partFormSaving = true;
            this.partFormError = '';
            try {
                const url = this.partEditId
                    ? `${API_BASE}/dms/parts/${this.partEditId}`
                    : `${API_BASE}/dms/projects/${this.partProject.id}/parts`;
                const method = this.partEditId ? 'PUT' : 'POST';
                const resp = await fetch(url, {
                    method, headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(this.partForm)
                });
                if (!resp.ok) { const e = await resp.json(); throw new Error(e.detail || 'Failed'); }
                this.showPartModal = false;
                await this.openProjectParts(this.partProject);
                // Refresh parts list and docs for the project documents view
                if (this.designCategoryView) {
                    const pr = await fetch(`${API_BASE}/dms/projects/${this.partProject.id}/parts?_=${Date.now()}`, {
                        cache: 'no-store', headers: { 'Cache-Control': 'no-cache' }
                    });
                    if (pr.ok) { const pd = await pr.json(); this.projectParts = pd.parts || []; }
                    await this.refreshDesignCategoryDocs();
                }
            } catch (err) {
                this.partFormError = err.message;
            } finally {
                this.partFormSaving = false;
            }
        },

        async deletePart(id) {
            if (!confirm('Delete this part?')) return;
            try {
                const resp = await fetch(`${API_BASE}/dms/parts/${id}`, {method: 'DELETE'});
                if (!resp.ok) { const e = await resp.json(); this.showToast(e.detail || 'Failed', 'error'); return; }
                await this.openProjectParts(this.partProject);
                await this.refreshDesignCategoryDocs();
                this.showToast('Part deleted', 'success');
            } catch (err) {
                this.showToast('Error: ' + err.message, 'error');
            }
        },

        async editDocumentTitle(doc) {
            const title = window.prompt('Enter part name', doc.title || '');
            if (title === null || !title.trim() || title.trim() === doc.title) return;
            try {
                const resp = await fetch(`${API_BASE}/dms/documents/${doc.id}`, {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ title: title.trim() })
                });
                if (!resp.ok) { const e = await resp.json(); throw new Error(e.detail || 'Failed to update part name'); }
                await this.refreshDesignCategoryDocs();
                this.showToast('Part name updated', 'success');
            } catch (err) {
                this.showToast('Error: ' + err.message, 'error');
            }
        },

        async deleteDocument(doc) {
            if (!confirm('Delete this document? This cannot be undone.')) return;
            try {
                const resp = await fetch(`${API_BASE}/dms/documents/${doc.id}`, { method: 'DELETE' });
                if (!resp.ok) { const e = await resp.json(); this.showToast(e.detail || 'Failed to delete', 'error'); return; }
                this.showToast('Document deleted', 'success');
                if (this.partDetailView) {
                    // Refresh part detail docs
                    const partId = this.partDetailData?.id;
                    if (partId) {
                        const r = await fetch(`${API_BASE}/dms/parts/${partId}/documents?_=${Date.now()}`, {
                            cache: 'no-store', headers: { 'Cache-Control': 'no-cache' }
                        });
                        if (r.ok) { const d = await r.json(); this.partDetailGrouped = d.groups || {}; }
                    }
                }
                await this.refreshDesignCategoryDocs();
            } catch (err) {
                this.showToast('Error: ' + err.message, 'error');
            }
        },

        // ─── Part Detail Methods (Level 3) ───────────────────────
        uploadForPart(part) {
            this.partDetailView = false;
            this.partDetailData = null;
            this.partDetailDocs = [];
            this.partDetailGrouped = {};
            this.selectedPartId = String(part.id || '');
            this.newPartMode = false;
        },

        selectDocumentPreview(doc) {
            this.partPreviewDoc = doc;
            // If 3D CAD file, navigate to CAD Viewer module and load it there
            // 2D CAD files (dwg/dxf/gxw) are previewed inline via /dms/preview-2d/
            if (doc.latest_file_id && this.isCadFile(doc.latest_ext) && !this.is2dCadFile(doc.latest_ext)) {
                this._openInCadViewer(doc);
            }
        },

        _openInCadViewer(doc) {
            const ext = (doc.latest_ext || '').toLowerCase().replace(/^\./, '');
            const isNativeCad = ['step', 'stp', 'iges', 'igs'].includes(ext);
            const fileUrl = isNativeCad
                ? this.filePreviewUrl(doc.latest_file_id)
                : this.cadPreviewUrl(doc.latest_file_id);
            const fileNameOverride = isNativeCad ? `file_${doc.latest_file_id}.${ext}` : null;

            // Build a doc object compatible with cadViewerLoadDoc
            const cadDoc = {
                id: doc.id,
                number: doc.number || '',
                title: doc.title || '',
                revisions: [{
                    rev_code: doc.latest_rev_code || 'A',
                    file: {
                        id: doc.latest_file_id,
                        ext: ext,
                        size: doc.latest_file_size || 0,
                    }
                }]
            };

            // Navigate to CAD Viewer module
            this.navigateTo('cadviewer');

            // Wait for the CAD Viewer container to be rendered, then load
            this.$nextTick(() => {
                const tryLoad = (attempt) => {
                    const container = document.getElementById('cadviewer-container');
                    if (container && container.clientWidth > 0 && container.clientHeight > 0) {
                        this.cadViewerLoadDoc(cadDoc);
                    } else if (attempt < 60) {
                        setTimeout(() => tryLoad(attempt + 1), 5);
                    } else {
                        console.warn('[Workspace] CAD Viewer container not ready after 60 retries');
                    }
                };
                tryLoad(0);
            });
        },

        async openPartDetail(item) {
            // item can be a Part object or a Document object
            let partId = item.id;
            let partData = item;
            // If item looks like a document (has part_id or drawing_type), resolve the part
            if (item.drawing_type !== undefined || item.part_id !== undefined) {
                partId = item.part_id;
                if (!partId) {
                    // Project-level doc with no part — show doc info directly
                    this.partDetailView = true;
                    this.partDetailData = {
                        part_number: item.number,
                        part_name: item.title,
                    };
                    this.partDetailGrouped = { [item.drawing_type || 'Document']: [item] };
                    this.selectDocumentPreview(item);
                    return;
                }
                try {
                    const ptResp = await fetch(`${API_BASE}/dms/parts/${partId}?_=${Date.now()}`, {
                        cache: 'no-store', headers: { 'Cache-Control': 'no-cache' }
                    });
                    if (ptResp.ok) {
                        const ptData = await ptResp.json();
                        partData = ptData.part;
                    }
                } catch (e) { /* fall through with doc data */ }
            }
            this.partDetailView = true;
            this.partDetailData = partData;
            this.partPreviewDoc = null;
            try {
                const resp = await fetch(`${API_BASE}/dms/parts/${partId}/documents?_=${Date.now()}`, {
                    cache: 'no-store', headers: { 'Cache-Control': 'no-cache' }
                });
                if (!resp.ok) throw new Error('Failed');
                const data = await resp.json();
                this.partDetailGrouped = data.groups || {};
                const firstDoc = Object.values(this.partDetailGrouped).flat()[0] || null;
                if (firstDoc) {
                    this.selectDocumentPreview(firstDoc);
                } else {
                    this.partPreviewDoc = null;
                }
            } catch (err) {
                console.error('[PartDetail] load error:', err);
                this.showToast('Failed to load part details', 'error');
                this.partDetailGrouped = {};
                this.partPreviewDoc = null;
            }
        },

        // ─── Drawing Drawer + Related Files Methods ─────────────
        async openDrawingDrawer(doc) {
            this.drawerDoc = doc;
            this.drawerAttachments = [];
            this.showAttachmentUpload = false;
            this.attachmentForm = { category: 'other', description: '', file: null };
            this.showDrawingDrawer = true;
            await this.loadAttachments(doc.id);
        },

        async loadAttachments(docId) {
            try {
                const resp = await fetch(`${API_BASE}/dms/documents/${docId}/attachments`);
                if (!resp.ok) throw new Error('Failed');
                const data = await resp.json();
                this.drawerAttachments = data.attachments || [];
            } catch (err) {
                console.error('[Attachments] load error:', err);
                this.showToast('Failed to load attachments', 'error');
                this.drawerAttachments = [];
            }
        },

        async uploadAttachment() {
            if (!this.attachmentForm.file || !this.drawerDoc) return;
            this.attachmentUploading = true;
            try {
                const fd = new FormData();
                fd.append('file', this.attachmentForm.file);
                fd.append('category', this.attachmentForm.category || 'other');
                fd.append('description', this.attachmentForm.description || '');
                const resp = await fetch(`${API_BASE}/dms/documents/${this.drawerDoc.id}/attachments`, {
                    method: 'POST',
                    body: fd,
                });
                if (!resp.ok) throw new Error('Upload failed');
                const data = await resp.json();
                if (data.ok) {
                    this.drawerAttachments.push(data.attachment);
                    this.showAttachmentUpload = false;
                    this.attachmentForm = { category: 'other', description: '', file: null };
                }
            } catch (err) {
                console.error('[Attachments] upload error:', err);
                this.showToast('Failed to upload file: ' + err.message, 'error');
            } finally {
                this.attachmentUploading = false;
            }
        },

        async deleteAttachment(att) {
            if (!confirm('Delete this related file?')) return;
            try {
                const resp = await fetch(`${API_BASE}/dms/attachments/${att.id}`, { method: 'DELETE' });
                if (!resp.ok) throw new Error('Delete failed');
                this.drawerAttachments = this.drawerAttachments.filter(a => a.id !== att.id);
            } catch (err) {
                console.error('[Attachments] delete error:', err);
                this.showToast('Failed to delete attachment', 'error');
            }
        },

        formatFileSize(bytes) {
            if (!bytes) return '—';
            if (bytes < 1024) return bytes + ' B';
            if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
            return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
        },
    };
}
