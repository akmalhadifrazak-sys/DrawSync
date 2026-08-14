import { API_BASE } from '../shared/constants.js';

export function dashboardMixin() {
    return {
        // Dashboard state
        dashLoading: false,
        dashCadFiles: [],
        dashSearch: '',
        dashFilterExt: '',

        // ─── Dashboard: CAD File Browser ──────────────────────
        async loadDashCadFiles() {
            this.dashLoading = true;
            try {
                const resp = await fetch(`${API_BASE}/dms/documents/3d?_=` + Date.now(), {
                    cache: 'no-store',
                    headers: { 'Cache-Control': 'no-cache' }
                });
                if (!resp.ok) { this.showToast('Failed to load CAD files', 'error'); return; }
                const data = await resp.json();
                this.dashCadFiles = data.documents || [];
            } catch (err) {
                console.error('[Dashboard] loadDashCadFiles error:', err);
                this.showToast('Network error loading CAD files', 'error');
            } finally {
                this.dashLoading = false;
            }
        },

        dashFilteredCadFiles() {
            let files = this.dashCadFiles.filter(f => {
                const code = (f.project_code || '').toLowerCase();
                const name = (f.project_name || '').toLowerCase();
                return code !== 'sandbox' && !name.includes('sandbox');
            });
            if (this.dashFilterExt) {
                files = files.filter(f => (f.ext || '').toLowerCase() === this.dashFilterExt.toLowerCase());
            }
            if (!this.dashSearch) return files;
            const q = this.dashSearch.toLowerCase().trim();
            return files.filter(f =>
                (f.number || '').toLowerCase().includes(q) ||
                (f.title || '').toLowerCase().includes(q) ||
                (f.project_code || '').toLowerCase().includes(q) ||
                (f.project_name || '').toLowerCase().includes(q)
            );
        },

        dashUniqueExts() {
            const exts = [...new Set(this.dashCadFiles.map(f => (f.ext || '').toLowerCase()).filter(Boolean))];
            return exts.sort();
        },

        dashThumbnailUrl(fileId) {
            return `${API_BASE}/dms/thumbnail/${fileId}?t=${Date.now()}`;
        },

        dashFileIcon(ext) {
            const e = (ext || '').toLowerCase();
            const icons = {
                stl: 'fa-cube', obj: 'fa-cube', ply: 'fa-cube', '3mf': 'fa-cube',
                step: 'fa-cubes', stp: 'fa-cubes', iges: 'fa-cubes', igs: 'fa-cubes',
                fcstd: 'fa-cubes', sldprt: 'fa-cube', sldasm: 'fa-cubes',
                catpart: 'fa-cube', catproduct: 'fa-cubes', ipt: 'fa-cube', iam: 'fa-cubes',
                prt: 'fa-cube', x_t: 'fa-cube', x_b: 'fa-cube',
            };
            return icons[e] || 'fa-file-code';
        },

        dashStatusColor(status) {
            const s = (status || 'Draft').toLowerCase();
            if (s === 'released') return '#859900';
            if (s === 'in review') return '#CB4B16';
            return '#64748B';
        },

        dashOpenInViewer(file) {
            const fakeDoc = {
                id: file.id,
                number: file.number,
                title: file.title,
                drawing_type: file.drawing_type || '',
                status: file.status || 'Draft',
                revisions: [{ file: { id: file.file_id, ext: file.ext } }],
            };
            this.currentModule = 'cadviewer';
            this.$nextTick(() => {
                if (typeof this.cadViewerLoadDoc === 'function') {
                    this.cadViewerLoadDoc(fakeDoc);
                }
            });
        },

        dashFormatDate(iso) {
            if (!iso) return '—';
            return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
        },
    };
}
