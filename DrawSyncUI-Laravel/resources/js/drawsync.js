// DrawSync Engineering Portal
import Alpine from 'alpinejs';
import { createThreeState, API_BASE } from './shared/constants.js';
import { cadForgeMixin } from './modules/cad-forge.js';
import { cadViewerMixin } from './modules/cad-viewer.js';
import { stlViewerMixin } from './modules/three-cad-viewer.js';
import { workspaceMixin } from './modules/workspace.js';
import { dashboardMixin } from './modules/dashboard.js';
import { projectsMixin } from './modules/projects.js';

// Three.js state MUST live outside Alpine's reactive proxy to prevent
// "property 'modelViewMatrix' is a read-only and non-configurable data property" errors.
// Alpine wraps object properties in Proxy; Three.js internals break when proxied.
const _threeState = {
    forge: createThreeState(),
    viewer: createThreeState(),
};

Alpine.data('engineeringPortal', () => ({
        // Core UI state
        currentModule: 'dashboard',
        sidebarOpen: true,
        toasts: [],

        // Returns the active Three.js state based on current module
        // Reads from module-level _threeState, NOT from Alpine reactive properties
        _t() {
            return this.currentModule === 'cadviewer' ? _threeState.viewer : _threeState.forge;
        },

        navItems: [
            { id: 'dashboard', name: 'Dashboard', icon: 'fas fa-chart-pie' },
            { id: 'customers', name: 'Workspace', icon: 'fas fa-briefcase' },
            { id: 'projects', name: 'Project Tracker', icon: 'fas fa-tasks' },
            { id: 'cadforge', name: 'CAD Forge (AI)', icon: 'fas fa-robot' },
        ],

        showToast(message, type = 'info') {
            const id = Date.now() + Math.random();
            const icons = { info: 'fa-info-circle', success: 'fa-check-circle', warning: 'fa-exclamation-triangle', error: 'fa-times-circle' };
            const colors = { info: '#268BD2', success: '#859900', warning: '#B58900', error: '#DC322F' };
            this.toasts.push({ id, message, type, icon: icons[type] || icons.info, color: colors[type] || colors.info });
            setTimeout(() => {
                this.toasts = this.toasts.filter(t => t.id !== id);
            }, 4000);
        },
        dismissToast(id) {
            this.toasts = this.toasts.filter(t => t.id !== id);
        },

        init() {
            // Load AI model list eagerly so the model badge shows the real default on first render
            this.loadCadModels();

            // Watch for STL URL changes and viewer visibility to (re)load the 3D model reliably
            this.$watch('stlUrl', (value) => {
                if (value && this.cadView === 'viewer' && this.currentModule !== 'cadviewer') {
                    this.$nextTick(() => this.loadSTL(value, 'threejs-container'));
                }
            });
            this.$watch('cadView', (value) => {
                if (value === 'viewer' && this.stlUrl && this.currentModule !== 'cadviewer') {
                    this.$nextTick(() => this.loadSTL(this.stlUrl, 'threejs-container'));
                }
            });
            // CAD Viewer: watch its own stlUrl (but don't re-trigger if
            // loadGLBAssembly already handled it via $nextTick — both
            // assemblies and non-STEP single parts use GLB now)
            this.$watch('cvStlUrl', (value) => {
                if (value && this.currentModule === 'cadviewer' && this.cadViewerMode !== 'assembly' && this.cadViewerMode !== '2d' && !this.cadViewerFileUrl?.endsWith('/glb')) {
                    this.$nextTick(() => this.loadSTL(value, 'cadviewer-container'));
                }
            });
            // Capture uncaught JS errors so they appear in the CAD Forge log
            window.addEventListener('error', (e) => {
                const msg = e.message || 'Unknown error';
                const line = e.lineno || 0;
                const col = e.colno || 0;
                const filename = e.filename || 'inline';
                const err = e.error;
                let detail = `${msg} (line ${line}:${col} in ${filename})`;
                if (err && err.stack) {
                    detail += ' | ' + err.stack.split('\n').slice(0, 3).join(' -> ');
                }
                console.error('[DrawSync] Caught error:', e);
                // Ignore common benign errors
                if (msg.includes('ResizeObserver loop')) return;
                if (msg === 'Script error.' && line === 0) {
                    detail += ' [likely from a CDN script; if features work, this can be ignored]';
                }
                this.cadMessages.push({ role: 'system', content: `⚠️ JS Error: ${detail}` });
            });
            window.addEventListener('unhandledrejection', (e) => {
                const reason = e.reason;
                const msg = reason?.message || String(reason);
                const stack = reason?.stack ? ' | ' + reason.stack.split('\n').slice(0, 3).join(' -> ') : '';
                console.error('[DrawSync] Unhandled promise rejection:', reason);
                this.cadMessages.push({ role: 'system', content: `⚠️ Promise Error: ${msg}${stack}` });
            });
            // Global keyboard shortcuts
            window.addEventListener('keydown', (e) => {
                // Ignore when typing in inputs/textareas
                const tag = e.target.tagName;
                if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
                // Esc: close any open panel or detail view
                if (e.key === 'Escape') {
                    if (this.cvUploadShow) { this.cvCloseUpload(); return; }
                    if (this.showProjectModal) { this.showProjectModal = false; return; }
                    if (this.projSelected) { this.projSelected = false; this.projSelectedDetail = null; return; }
                    if (this.partDetailView) { this.partDetailView = false; return; }
                    if (this.custSelected) { this.custSelected = null; this.custSelectedProjects = []; return; }
                    // Close CAD viewer overlay panels
                    if (this.cvPanelModelTree) { this.cvPanelModelTree = false; return; }
                    if (this.cvPanelView) { this.cvPanelView = false; return; }
                    if (this.cvPanelMeasure) { this.cvPanelMeasure = false; return; }
                    if (this.cvPanelClip) { this.cvPanelClip = false; return; }
                    if (this.cvPanelExplode) { this.cvPanelExplode = false; return; }
                }
                // F: fit/reset view in CAD viewer
                if (e.key === 'f' || e.key === 'F') {
                    if (this.currentModule === 'cadviewer' && this.cvStlUrl) {
                        e.preventDefault();
                        this.viewerReset();
                    }
                }
                // Ctrl+S: prevent browser save in CAD Forge
                if ((e.ctrlKey || e.metaKey) && e.key === 's') {
                    if (this.currentModule === 'cadforge') {
                        e.preventDefault();
                        if (this.cadView === 'viewer') this.downloadStl();
                    }
                }
                // S: screenshot in CAD viewer
                if ((e.key === 's' || e.key === 'S') && !e.ctrlKey && !e.metaKey) {
                    if (this.currentModule === 'cadviewer' && this.cvStlUrl) {
                        e.preventDefault();
                        this.cvCaptureScreenshot();
                    }
                }
            });

            // Load dashboard projects on init
            this.loadDashProjects();
            // Load custom pipeline stages from localStorage
            try {
                const saved = localStorage.getItem('drawsync_pipeline_stages');
                if (saved) {
                    const parsed = JSON.parse(saved);
                    if (Array.isArray(parsed) && parsed.length > 0) this.projCustomStages = parsed;
                }
            } catch (e) { console.warn('[Projects] could not load saved stages', e); }
            this._projRecomputeStages();
        },

        // ─── Global Search (inlined from searchMixin) ───────────────────
        globalSearchQuery: '',
        globalSearchResults: [],
        globalSearchLoading: false,
        showGlobalSearchDropdown: false,

        async performGlobalSearch() {
            const q = this.globalSearchQuery.trim();
            if (!q) {
                this.globalSearchResults = [];
                this.showGlobalSearchDropdown = false;
                return;
            }
            this.globalSearchLoading = true;
            this.showGlobalSearchDropdown = true;
            try {
                const resp = await fetch(`${API_BASE}/dms/search?q=${encodeURIComponent(q)}`);
                if (!resp.ok) throw new Error('Search failed');
                const data = await resp.json();
                this.globalSearchResults = data.results || [];
            } catch (err) {
                console.error('[Search] error:', err);
                this.globalSearchResults = [];
            } finally {
                this.globalSearchLoading = false;
            }
        },

        selectSearchResult(doc) {
            this.globalSearchQuery = '';
            this.globalSearchResults = [];
            this.showGlobalSearchDropdown = false;
            this.showToast(`Document: ${doc.number} — ${doc.title}`, 'info');
        },

        // Spread all module mixins — each returns an object with state + methods
        ...cadForgeMixin(),
        ...cadViewerMixin(),
        ...stlViewerMixin(),
        ...workspaceMixin(),
        ...dashboardMixin(),
        ...projectsMixin(),
    }));

// Start Alpine after all data is registered
Alpine.start();
