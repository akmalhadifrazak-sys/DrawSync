import { API_BASE } from '../shared/constants.js';
export function projectsMixin() {
    return {
        // Project Tracker State
        projLoaded: false,
        projLoading: false,
        projLoadError: '',
        projList: [],
        projSortedList: [],
        projViewMode: 'kanban',
        projDefaultStages: [
            'Before quotation',
            'Quoted',
            'In production',
            'Delivered & invoiced',
            'Lost order'
        ],
        projCustomStages: [],
        projAllStagesList: [],
        projProjectsByStageMap: {},
        projStageColors: {
            'Before quotation': 'border-[#268BD2] bg-data-1-soft',
            'Quoted': 'border-[#2AA198] bg-data-2-soft',
            'In production': 'border-[#6C71C4] bg-data-3-soft',
            'Delivered & invoiced': 'border-[#859900] bg-data-5-soft',
            'Lost order': 'border-[#DC322F] bg-data-6-soft',
        },
        projColorPalette: [
            'border-[#268BD2] bg-data-1-soft',
            'border-[#2AA198] bg-data-2-soft',
            'border-[#6C71C4] bg-data-3-soft',
            'border-[#CB4B16] bg-data-4-soft',
            'border-[#859900] bg-data-5-soft',
            'border-[#DC322F] bg-data-6-soft',
        ],
        projShowAddStage: false,
        projNewStageName: '',
        projEditingStage: null,
        projEditingStageName: '',
        projDraggedId: null,
        projDragOverStage: '',
        projSelected: false,
        projSelectedDetail: null,
        showProjectModal: false,
        projEditId: null,
        projForm: {
            code: '', name: '', customer: '', customer_id: null,
            image_file_id: null, image_file_ext: ''
        },
        projImageFile: null,
        projImagePreview: '',
        projDocumentFile: null,
        projFormError: '',
        projFormSaving: false,
        // Inline "add new customer" form state (inside project modal)
        projShowNewCustomer: false,
        projNewCustomerName: '',
        projNewCustomerAddress: '',

        // ─── Navigation ────────────────────────────────────────
        navigateTo(module) {
            const prev = this.currentModule;
            this.currentModule = module;

            // Module leave hook — clean up previous module
            if (prev !== module) this.onModuleLeave(prev);

            // Module enter hook — initialize new module
            if (module === 'projects') {
                this.loadProjects();
            }
            if (module === 'cadviewer') {
                this.onModuleEnter('cadviewer');
            }
            if (module === 'cadforge') {
                this.onModuleEnter('cadforge');
            }
        },

        // ─── Module Lifecycle Hooks ────────────────────────────
        onModuleEnter(module) {
            if (module === 'cadviewer') {
                // Ensure viewer is visible (no code/viewer toggle in CAD Viewer)
                this.cadView = 'viewer';
                // Load DMS documents if not already loaded
                if (!this.cadViewerLoaded) this.loadCadViewerDocs();
            }
            if (module === 'cadforge') {
                // CAD Forge keeps its own cadView state ('code' or 'viewer')
                // No special init needed — state persists
            }
        },

        onModuleLeave(module) {
            if (module === 'cadviewer') {
                // CAD Viewer leaves no residue — its Three.js state is separate
                // Just reset shared viewer state so it doesn't leak into CAD Forge
                this.viewerDims = { x: 0, y: 0, z: 0, volume: 0 };
                this.viewerMeasureActive = false;
                this.viewerMeasureDistance = null;
                this.viewerClipActive = false;
                this.viewerBoundingBox = false;
                this.viewerWireframe = false;
                this.viewerExplodeActive = false;
                this.viewerExplodeFactor = 0;
                this.viewerAssemblyParts = [];
            }
            if (module === 'cadforge') {
                // CAD Forge leaves its Three.js state intact for when user returns
            }
        },

        // ─── Project Tracker Methods ─────────────────────────
        async loadProjects() {
            this.projLoading = true;
            this.projLoadError = '';
            try {
                const resp = await fetch(`${API_BASE}/dms/projects?_=` + Date.now(), {
                    cache: 'no-store', headers: { 'Cache-Control': 'no-cache' }
                });
                if (!resp.ok) throw new Error('Failed to fetch projects');
                const data = await resp.json();
                this.projList = data.projects || [];
                this.projLoaded = true;
                this._projRecomputeStages();
            } catch (err) {
                console.error('[Projects] loadProjects error:', err);
                this.projList = [];
                this.projLoadError = err.message || 'Could not load projects';
            } finally {
                this.projLoading = false;
            }
        },

        _projRecomputeStages() {
            // Compute stages list
            let stages;
            if (this.projCustomStages.length > 0) {
                stages = [...this.projCustomStages];
            } else {
                stages = [];
                const seen = new Set();
                for (const proj of this.projList) {
                    const ps = proj.pipeline_stages || this.projDefaultStages;
                    for (const s of ps) {
                        if (!seen.has(s)) {
                            seen.add(s);
                            stages.push(s);
                        }
                    }
                }
                if (stages.length === 0) stages = [...this.projDefaultStages];
            }
            // Also include any project status values not covered by any stage,
            // so projects don't disappear from the tracker
            const stageSet = new Set(stages);
            for (const proj of this.projList) {
                const st = proj.status || 'Before quotation';
                if (!stageSet.has(st)) {
                    stageSet.add(st);
                    stages.push(st);
                }
            }

            this.projAllStagesList = stages;

            // Compute projects by stage map
            const map = {};
            for (const stage of stages) {
                map[stage] = this.projList.filter(p => (p.status || 'Before quotation') === stage);
            }
            this.projProjectsByStageMap = map;

            // Recompute sorted list for list view
            this.projSortedList = [...this.projList].sort((a, b) => {
                const da = a.delivery_date || '9999-12-31';
                const db = b.delivery_date || '9999-12-31';
                return da.localeCompare(db);
            });
        },

        get projAllStages() {
            return this.projAllStagesList;
        },

        get projProjectsByStage() {
            return this.projProjectsByStageMap;
        },

        projStageBadgeClass(status) {
            const knownMap = {
                'Before quotation': 'bg-data-1-soft text-[#268BD2] border-[#268BD2]/20',
                'Quoted': 'bg-data-2-soft text-[#2AA198] border-[#2AA198]/20',
                'In production': 'bg-data-3-soft text-[#6C71C4] border-[#6C71C4]/20',
                'Delivered & invoiced': 'bg-data-5-soft text-[#859900] border-[#859900]/20',
                'Lost order': 'bg-data-6-soft text-[#DC322F] border-[#DC322F]/20',
            };
            if (knownMap[status]) return knownMap[status];
            const idx = this.projAllStagesList.indexOf(status);
            const palette = [
                'bg-data-4-soft text-[#CB4B16] border-[#CB4B16]/20',
                'bg-data-1-soft text-[#268BD2] border-[#268BD2]/20',
                'bg-data-2-soft text-[#2AA198] border-[#2AA198]/20',
                'bg-data-3-soft text-[#6C71C4] border-[#6C71C4]/20',
                'bg-data-5-soft text-[#859900] border-[#859900]/20',
            ];
            return palette[idx % palette.length] || 'bg-slate-50 text-slate-600 border-slate-200';
        },

        projStageColorClass(stage) {
            if (this.projStageColors[stage]) return this.projStageColors[stage];
            const idx = this.projAllStagesList.indexOf(stage);
            const knownCount = Object.keys(this.projStageColors).length;
            const extraIdx = (idx - knownCount + 10) % this.projColorPalette.length;
            if (idx < 0) return 'border-slate-300 bg-slate-50';
            if (idx < knownCount) {
                return Object.values(this.projStageColors)[idx];
            }
            return this.projColorPalette[extraIdx] || 'border-slate-300 bg-slate-50';
        },

        async projAddStage() {
            const name = this.projNewStageName.trim();
            if (!name) return;
            if (this.projAllStagesList.includes(name)) {
                this.showToast('Stage "' + name + '" already exists', 'warning');
                return;
            }
            const newStages = [...this.projAllStagesList, name];
            await this.projSyncStages(newStages);
            this.projNewStageName = '';
            this.projShowAddStage = false;
        },

        startEditStage(stage) {
            this.projEditingStage = stage;
            this.projEditingStageName = stage;
        },

        cancelEditStage() {
            this.projEditingStage = null;
            this.projEditingStageName = '';
        },

        async projRenameStage() {
            const oldName = this.projEditingStage;
            const newName = this.projEditingStageName.trim();
            if (!newName || newName === oldName) {
                this.cancelEditStage();
                return;
            }
            if (this.projAllStagesList.includes(newName) && newName !== oldName) {
                this.showToast('Stage "' + newName + '" already exists', 'warning');
                return;
            }
            const newStages = this.projAllStagesList.map(s => s === oldName ? newName : s);
            await this.projSyncStages(newStages, { rename: { old: oldName, new: newName } });
            this.cancelEditStage();
        },

        async projDeleteStage(stage) {
            const projectsInStage = this.projProjectsByStageMap[stage] || [];
            if (projectsInStage.length > 0) {
                this.showToast('Cannot delete "' + stage + '" — ' + projectsInStage.length + ' project(s) are in this stage. Move them first.', 'warning');
                return;
            }
            if (!confirm('Delete stage "' + stage + '"?')) return;
            const newStages = this.projAllStagesList.filter(s => s !== stage);
            await this.projSyncStages(newStages);
        },

        async projSyncStages(newStages, opts = {}) {
            try {
                // 1. Update local state IMMEDIATELY — UI updates right away
                this.projCustomStages = newStages.slice();
                try {
                    localStorage.setItem('drawsync_pipeline_stages', JSON.stringify(this.projCustomStages));
                } catch (e) { console.warn('[Projects] could not save stages', e); }
                // 2. If renaming or deleting a stage that projects are in, update project statuses locally
                if (opts.rename) {
                    for (const proj of this.projList) {
                        if (proj.status === opts.rename.old) proj.status = opts.rename.new;
                    }
                } else {
                    const fallbackStatus = newStages[0] || '';
                    for (const proj of this.projList) {
                        if (!newStages.includes(proj.status)) proj.status = fallbackStatus;
                    }
                }

                // 3. Force Alpine to re-render by updating reactive properties
                this._projRecomputeStages();
                // 4. Sync to backend in the background (non-blocking)
                const fallbackStatus = newStages[0] || '';
                (async () => {
                    for (const proj of this.projList) {
                        try {
                            const formData = new FormData();
                            formData.append('pipeline_stages', JSON.stringify(newStages.slice()));
                            if (opts.rename && proj.status === opts.rename.new) {
                                formData.append('status', opts.rename.new);
                            } else if (!newStages.includes(proj.status)) {
                                formData.append('status', fallbackStatus);
                            }
                            const resp = await fetch(`${API_BASE}/dms/projects/${proj.id}`, {
                                method: 'PUT',
                                body: formData,
                            });
                            if (!resp.ok) console.warn('[Projects] failed to sync stages for project', proj.id);
                        } catch (e) {
                            console.warn('[Projects] could not sync stages for project', proj.id, e);
                        }
                    }
                })();
            } catch (err) {
                console.error('[Projects] projSyncStages error:', err);
                this.showToast('Could not update stages: ' + err.message, 'error');
            }
        },

        // ─── Drag and Drop ────────────────────────────────────
        projDragStart(event, proj) {
            this.projDraggedId = proj.id;
            event.dataTransfer.effectAllowed = 'move';
            event.dataTransfer.setData('text/plain', String(proj.id));
        },

        projDragEnd() {
            this.projDraggedId = null;
            this.projDragOverStage = '';
        },

        async projDropProject(targetStage) {
            const projectId = this.projDraggedId;
            this.projDragOverStage = '';
            this.projDraggedId = null;
            if (!projectId) return;
            const proj = this.projList.find(p => p.id === projectId);
            if (!proj || proj.status === targetStage) return;
            await this.projChangeStage(projectId, targetStage);
        },

        projDeliveryUrgency(dateStr) {
            if (!dateStr) return 'text-slate-500';
            const today = new Date();
            today.setHours(0, 0, 0, 0);
            const due = new Date(dateStr);
            const diffDays = Math.ceil((due - today) / (1000 * 60 * 60 * 24));
            if (diffDays < 0) return 'text-[#DC322F] font-bold';
            if (diffDays <= 7) return 'text-[#CB4B16] font-semibold';
            if (diffDays <= 30) return 'text-[#268BD2]';
            return 'text-slate-500';
        },

        projFormatDate(dateStr) {
            if (!dateStr) return '';
            const d = new Date(dateStr);
            return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
        },

        async selectProject(proj) {
            this.projSelected = true;
            this.projSelectedDetail = proj;
            try {
                const resp = await fetch(`${API_BASE}/dms/projects/${proj.id}?_=${Date.now()}`, {
                    cache: 'no-store', headers: { 'Cache-Control': 'no-cache' }
                });
                if (!resp.ok) throw new Error('Failed to fetch project detail');
                this.projSelectedDetail = await resp.json();
            } catch (err) {
                console.error('[Projects] selectProject error:', err);
            }
        },

        async projChangeStage(projectId, newStatus) {
            try {
                const resp = await fetch(`${API_BASE}/dms/projects/${projectId}/status`, {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ status: newStatus }),
                });
                if (!resp.ok) throw new Error('Failed to update status');
                await this.loadProjects();
                if (this.projSelectedDetail) {
                    const updated = this.projList.find(p => p.id === projectId);
                    if (updated) await this.selectProject(updated);
                }
            } catch (err) {
                this.showToast('Could not change stage: ' + err.message, 'error');
            }
        },

        openNewProjectModal(preselectedCustomer = null) {
            this.projEditId = null;
            this.projImageFile = null;
            this.projImagePreview = '';
            this.projDocumentFile = null;
            this.projForm = {
                code: '', name: '', customer: '', customer_id: null,
                image_file_id: null, image_file_ext: ''
            };
            if (preselectedCustomer) {
                this.projForm.customer = preselectedCustomer.name || '';
                this.projForm.customer_id = preselectedCustomer.id || null;
            }
            this.projFormError = '';
            // Ensure customers are loaded for the dropdown
            if (this.custList.length === 0) {
                this.loadCustomers();
            }
            this.showProjectModal = true;
        },

        registerProductFromCustomer(customer) {
            this.$nextTick(() => {
                this.openNewProjectModal(customer);
            });
        },

        openEditProjectModal(proj) {
            this.projEditId = proj.id;
            this.projImageFile = null;
            this.projImagePreview = '';
            this.projDocumentFile = null;
            this.projForm = {
                code: proj.code || '',
                name: proj.name || '',
                customer: proj.customer || '',
                customer_id: proj.customer_id || null,
                image_file_id: proj.image_file_id || null,
                image_file_ext: proj.image_file_ext || '',
            };
            this.projFormError = '';
            // Ensure customers are loaded for the dropdown
            if (this.custList.length === 0) {
                this.loadCustomers();
            }
            this.$nextTick(() => {
                this.showProjectModal = true;
            });
        },

        async saveProject() {
            this.projFormSaving = true;
            this.projFormError = '';
            try {
                const url = this.projEditId
                    ? `${API_BASE}/dms/projects/${this.projEditId}`
                    : `${API_BASE}/dms/projects`;
                const method = this.projEditId ? 'PUT' : 'POST';

                const formData = new FormData();
                formData.append('code', this.projForm.code || '');
                formData.append('name', this.projForm.name || '');
                formData.append('customer', this.projForm.customer || '');
                formData.append('customer_id', this.projForm.customer_id || '');

                if (this.projImageFile) {
                    formData.append('image', this.projImageFile);
                }

                const resp = await fetch(url, {
                    method,
                    body: formData,
                });
                if (!resp.ok) {
                    const err = await resp.json();
                    throw new Error(err.detail || 'Save failed');
                }
                this.showProjectModal = false;
                this.projEditId = null;
                this.projImageFile = null;
                this.projImagePreview = '';
                this.projDocumentFile = null;
                await this.loadProjects();
                if (this.custSelected) {
                    await this.selectCustomer(this.custSelected);
                }
            } catch (err) {
                this.projFormError = err.message;
            } finally {
                this.projFormSaving = false;
            }
        },

        // Create a new customer from within the project edit modal and
        // immediately assign it to the current project form.
        async projCreateCustomer() {
            if (!this.projNewCustomerName.trim()) {
                this.projFormError = 'Customer name is required';
                return;
            }
            this.projFormError = '';
            try {
                const resp = await fetch(`${API_BASE}/dms/customers`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        name: this.projNewCustomerName.trim(),
                        address: this.projNewCustomerAddress.trim(),
                    }),
                });
                if (!resp.ok) {
                    const e = await resp.json();
                    throw new Error(e.detail || 'Failed to create customer');
                }
                const created = await resp.json();
                // Reload customer list so the dropdown includes the new one
                await this.loadCustomers();
                // Select the newly created customer in the form
                this.projForm.customer_id = created.id;
                this.projForm.customer = created.name;
                // Reset the inline form
                this.projShowNewCustomer = false;
                this.projNewCustomerName = '';
                this.projNewCustomerAddress = '';
            } catch (err) {
                this.projFormError = err.message;
            }
        },

        async deleteProject(projectId) {
            if (!confirm('Delete this project? This cannot be undone.')) return;
            try {
                const resp = await fetch(`${API_BASE}/dms/projects/${projectId}`, {
                    method: 'DELETE',
                });
                if (!resp.ok) throw new Error('Delete failed');
                this.showProjectModal = false;
                this.projSelected = false;
                this.projEditId = null;
                await this.loadProjects();
            } catch (err) {
                this.showToast('Could not delete: ' + err.message, 'error');
            }
        },
    };
}
