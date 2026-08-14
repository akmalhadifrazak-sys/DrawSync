import { API_BASE } from '../shared/constants.js';
// No _three import needed — cad-forge uses this._t() from drawsync.js

export function cadForgeMixin() {
    return {
        // CAD Forge State
        cadInput: '',
        cadProcessing: false,
        cadView: 'code',
        cadResult: '',
        cadFilename: '',
        cadSource: '',
        cadActualModel: '',
        cadModelFallback: false,
        cadShowShapes: [],
        fcstdPath: '',
        stlUrl: '',
        cadImageFiles: [],
        cadImagePreviews: [],
        // AI Model selection — filtered to models that officially support text+image+video (per Models.dev)
        cadModel: '',
        modelOpen: false,
        cadModelOptions: [],
        cadModelsLoading: false,
        cadModelSearch: '',
        // Official multimodal models (text + image + video) from Models.dev crosscheck
        _multimodalModels: {
            'kimi-k3':           'text · image · video',
            'kimi-k2.7-code':    'text · image · video',
            'kimi-k2.6':         'text · image · video',
            'kimi-k2.5':         'text · image · video',
            'qwen3.7-plus':      'text · image · video',
            'qwen3.6-plus':      'text · image · video',
            'qwen3.5-plus':      'text · image · video',
            'qwen3.8-max':       'text · image · video',
            'minimax-m3':         'text · image · video',
            'mimo-v2.5':         'text · image · audio · video',
            'mimo-v2-omni':      'text · image · audio · video · pdf',
        },
        cadModelLabel() {
            const m = this.cadModelOptions.find(o => o.id === this.cadModel);
            return m ? m.label : 'Select Model';
        },
        filteredCadModelOptions() {
            const q = this.cadModelSearch.trim().toLowerCase();
            if (!q) return this.cadModelOptions;
            return this.cadModelOptions.filter(o => o.label.toLowerCase().includes(q) || o.id.toLowerCase().includes(q));
        },
        async loadCadModels() {
            if (this.cadModelOptions.length > 0) return;
            this.cadModelsLoading = true;
            try {
                const resp = await fetch(`${API_BASE}/cad/models`);
                if (resp.ok) {
                    const data = await resp.json();
                    const allModels = data.models || [];
                    // Filter to only models that officially support text+image+video
                    this.cadModelOptions = allModels
                        .filter(m => this._multimodalModels[m.id])
                        .map(m => ({
                            id: m.id,
                            label: m.label,
                            modalities: this._multimodalModels[m.id],
                        }));
                    if (this.cadModelOptions.length > 0 && !this.cadModel) {
                        // Prefer kimi-k2.7-code (best for code+image), then kimi-k2.6, then qwen3.7-plus
                        const preferred = this.cadModelOptions.find(o => o.id === 'kimi-k2.7-code')
                            || this.cadModelOptions.find(o => o.id === 'kimi-k2.6')
                            || this.cadModelOptions.find(o => o.id === 'qwen3.7-plus')
                            || this.cadModelOptions[0];
                        this.cadModel = preferred.id;
                    }
                }
            } catch (e) {
                console.error('Failed to load AI models:', e);
            } finally {
                this.cadModelsLoading = false;
            }
        },
        openModelDropdown() {
            this.loadCadModels();
            this.cadModelSearch = '';
            this.modelOpen = true;
        },
        selectModel(id) {
            this.cadModel = id;
            this.modelOpen = false;
            this.cadModelSearch = '';
        },
        cadMessages: [
            { role: 'assistant', content: "Hi! I'm your CAD assistant. I can help you create 3D parts using natural language.\n\nJust describe the part you want to make — for example:\n• \"A bracket with 4 mounting holes\"\n• \"A gear with 24 teeth, module 2\"\n• \"A plate 100×50×5mm with a 10mm hole in the center\"\n\nYou can also attach a sketch or drawing image and I'll analyze it. What would you like to create?" }
        ],
        // Conversation history sent to backend (only user + assistant turns, no system logs)
        cadConversation: [],

        formatMessage(text) {
            return text.replace(/\n/g, '<br>');
        },

        clearCadSession() {
            // Clear chat with fresh welcome message
            this.cadMessages = [
                { role: 'assistant', content: "Hi! I'm your CAD assistant. I can help you create 3D parts using natural language.\n\nJust describe the part you want to make — for example:\n• \"A bracket with 4 mounting holes\"\n• \"A gear with 24 teeth, module 2\"\n• \"A plate 100×50×5mm with a 10mm hole in the center\"\n\nYou can also attach a sketch or drawing image and I'll analyze it. What would you like to create?" }
            ];
            // Clear conversation history
            this.cadConversation = [];
            // Clear inputs and results
            this.cadInput = '';
            this.cadResult = '';
            this.cadFilename = '';
            this.cadSource = '';
            this.cadActualModel = '';
            this.cadModelFallback = false;
            this.cadShowShapes = [];
            this.fcstdPath = '';
            this.stlUrl = '';
            // Reset viewer state
            this.viewerDims = { x: 0, y: 0, z: 0, volume: 0 };
            this.viewerMeasureActive = false;
            this.viewerMeasureDistance = null;
            this.viewerMeasureP1 = null;
            this.viewerMeasureP2 = null;
            this.viewerWireframe = false;
            this.viewerClipActive = false;
            this.viewerBoundingBox = false;
            this.viewerExplodeActive = false;
            this.viewerExplodeFactor = 0;
            this.viewerAssemblyParts = [];
            this.viewerShowModelTree = false;
            this.cvMeasurePanelVisible = false;
            this.cvMeasureResults = '';
            // Clear image attachments
            this.cadImageFiles = [];
            this.cadImagePreviews = [];
            // Dispose three-cad-viewer if present
            this._tcvDisposeViewer();
            this.cadView = 'code';
        },

        async generateCAD() {
            const text = this.cadInput.trim();
            if (!text || this.cadProcessing) return;

            const userMsg = { role: 'user', content: text, images: [] };
            if (this.cadImagePreviews.length > 0) {
                userMsg.images = [...this.cadImagePreviews];
            }
            this.cadMessages.push(userMsg);
            this.cadInput = '';
            this.cadProcessing = true;
            this.scrollCadChat();

            try {
                const endpoint = `${API_BASE}/cad/generate-ai`;

                const formData = new FormData();
                formData.append('text', text);
                if (this.cadModel) {
                    formData.append('model', this.cadModel);
                }
                this.cadImageFiles.forEach(file => {
                    formData.append('images', file);
                });
                // Send conversation history for conversational mode
                if (this.cadConversation.length > 0) {
                    formData.append('history', JSON.stringify(this.cadConversation));
                }
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 180000); // 3 min hard cap
                let response;
                try {
                    response = await fetch(endpoint, {
                        method: 'POST',
                        body: formData,
                        signal: controller.signal,
                    });
                } finally {
                    clearTimeout(timeoutId);
                }

                if (!response.ok) {
                    const err = await response.json();
                    if (err.detail && typeof err.detail === 'object' && err.detail.agent_log) {
                        err.detail.agent_log.forEach(msg => this.cadMessages.push({ role: 'system', content: msg }));
                        throw new Error(err.detail.message || 'AI generation failed');
                    }
                    throw new Error(typeof err.detail === 'string' ? err.detail : 'Generation failed');
                }

                const data = await response.json();

                // Show agent log messages as subtle system messages
                if (data.agent_log && Array.isArray(data.agent_log)) {
                    data.agent_log.forEach(msg => this.cadMessages.push({ role: 'system', content: msg }));
                }

                // Handle AI clarifying question or conversational reply
                if (data.type === 'question') {
                    this.cadMessages.push({ role: 'assistant', content: data.question });
                    // Track in conversation for next round
                    this.cadConversation.push({ role: 'user', content: text });
                    this.cadConversation.push({ role: 'assistant', content: data.question });
                    this.scrollCadChat();
                    return;
                }

                // Handle successful code generation
                if (data.type === 'result' || data.macro) {
                    this.cadResult = data.macro;
                    this.cadFilename = data.filename || 'ai_part.py';
                    this.cadSource = data.source || '';
                    this.cadActualModel = data.actual_model || '';
                    this.cadModelFallback = !!data.model_fallback;
                    this.cadShowShapes = data.show_shapes || [];
                    this.fcstdPath = data.fcstd_path ? data.fcstd_path.split('\\').pop().split('/').pop() : '';

                    // Track in conversation for future modifications
                    this.cadConversation.push({ role: 'user', content: text });
                    this.cadConversation.push({ role: 'assistant', content: data.macro });

                    let reply = `✅ Part generated successfully! **${data.filename}**\n`;
                    if (data.geometry && data.geometry.bbox_mm) {
                        const b = data.geometry.bbox_mm;
                        reply += `Dimensions: ${b[0]}×${b[1]}×${b[2]} mm | Volume: ${data.geometry.volume_mm3} mm³\n`;
                    }
                    reply += data.executed ? `The 3D model is ready to view.` : `⚠️ Code generated, but execution was skipped.`;
                    this.cadMessages.push({ role: 'assistant', content: reply });

                    if (data.stl_path) {
                        const stlFilename = data.stl_path.split('\\').pop().split('/').pop();
                        this.stlUrl = `${API_BASE}/download/${stlFilename}`;
                        this.cadView = 'viewer';
                        const urlToLoad = this.stlUrl;
                        this.$nextTick(() => this.loadSTL(urlToLoad));
                    }
                    this.scrollCadChat();
                    return;
                }

                // Handle error type
                if (data.type === 'error') {
                    this.cadMessages.push({ role: 'assistant', content: `❌ ${data.message || 'Unknown error'}` });
                    this.scrollCadChat();
                    return;
                }

            } catch (error) {
                const msg = error.name === 'AbortError'
                    ? 'Request timed out after 3 minutes. The AI model may be overloaded — try again or pick a different model.'
                    : error.message;
                this.cadMessages.push({ role: 'assistant', content: `❌ Error: ${msg}` });
                this.scrollCadChat();
            } finally {
                this.cadProcessing = false;
                // Clear images after sending
                this.cadImageFiles = [];
                this.cadImagePreviews = [];
                this.scrollCadChat();
            }
        },

        scrollCadChat() {
            this.$nextTick(() => {
                const chat = document.getElementById('ai-chat');
                if (chat) {
                    chat.scrollTop = chat.scrollHeight;
                }
            });
        },

        onCadImageSelect(event) {
            const files = Array.from(event.target.files);
            if (!files.length) return;
            for (const file of files) {
                if (!file.type.startsWith('image/')) {
                    this.cadMessages.push({ role: 'system', content: `⚠️ ${file.name} is not an image file` });
                    continue;
                }
                if (file.size > 10 * 1024 * 1024) {
                    this.cadMessages.push({ role: 'system', content: `⚠️ ${file.name} is too large (max 10MB)` });
                    continue;
                }
                this.cadImageFiles.push(file);
                const reader = new FileReader();
                const idx = this.cadImageFiles.length - 1;
                reader.onload = (e) => { this.cadImagePreviews.push(e.target.result); };
                reader.readAsDataURL(file);
            }
            // Reset input so same file can be re-selected
            event.target.value = '';
        },

        removeCadImage(index) {
            this.cadImageFiles.splice(index, 1);
            this.cadImagePreviews.splice(index, 1);
        },

        downloadStep() {
            if (!this.cadResult) return;
            const stepFilename = this.cadFilename ? this.cadFilename.replace('.py', '.step') : 'part.step';
            window.open(`${API_BASE}/download/${stepFilename}`, '_blank');
        },

        downloadStl() {
            if (!this.stlUrl) return;
            const stlFilename = this.stlUrl.split('/').pop();
            window.open(`${API_BASE}/download/${stlFilename}`, '_blank');
        },

        async downloadMacro() {
            if (!this.cadResult) return;
            const filename = this.cadFilename || 'ai_part.py';
            try {
                const resp = await fetch(`${API_BASE}/cad/save-macro`, {
                    method: 'POST',
                    body: (() => {
                        const fd = new FormData();
                        fd.append('macro', this.cadResult);
                        fd.append('filename', filename);
                        return fd;
                    })(),
                });
                if (resp.ok) {
                    const data = await resp.json();
                    window.open(data.download_url, '_blank');
                } else {
                    this.showToast('Failed to save macro', 'error');
                }
            } catch (err) {
                this.showToast('Error saving macro: ' + err.message, 'error');
            }
        },

        async saveToDMS() {
            if (!this.cadResult && !this.stlUrl) {
                this.showToast('Generate a part first', 'warning');
                return;
            }
            const baseName = (this.cadFilename || 'ai_part.py').replace('.py', '');
            const savedFiles = [];

            // Save macro (.py)
            if (this.cadResult) {
                try {
                    const resp = await fetch(`${API_BASE}/cad/save-macro`, {
                        method: 'POST',
                        body: (() => {
                            const fd = new FormData();
                            fd.append('macro', this.cadResult);
                            fd.append('filename', this.cadFilename || 'ai_part.py');
                            return fd;
                        })(),
                    });
                    if (resp.ok) savedFiles.push({ path: (await resp.json()).filename, label: 'Macro' });
                } catch (e) { /* non-fatal */ }
            }

            // Upload STL to DMS
            if (this.stlUrl) {
                try {
                    const stlFilename = this.stlUrl.split('/').pop();
                    const stlResp = await fetch(`${API_BASE}/download/${stlFilename}`);
                    if (stlResp.ok) {
                        const stlBlob = await stlResp.blob();
                        const uploadResp = await fetch(`${API_BASE}/dms/upload`, {
                            method: 'POST',
                            body: (() => {
                                const fd = new FormData();
                                fd.append('file', stlBlob, stlFilename);
                                fd.append('project_code', 'CAD_FORGE');
                                fd.append('number', baseName + '_STL');
                                fd.append('title', baseName.replace(/_/g, ' '));
                                fd.append('rev_code', 'A');
                                fd.append('created_by', 'cad-forge');
                                return fd;
                            })(),
                        });
                        if (uploadResp.ok) savedFiles.push({ label: 'STL' });
                    }
                } catch (e) { /* non-fatal */ }
            }

            // Upload STEP to DMS
            const stepFilename = baseName + '.step';
            try {
                const stepResp = await fetch(`${API_BASE}/download/${stepFilename}`);
                if (stepResp.ok) {
                    const stepBlob = await stepResp.blob();
                    const uploadResp = await fetch(`${API_BASE}/dms/upload`, {
                        method: 'POST',
                        body: (() => {
                            const fd = new FormData();
                            fd.append('file', stepBlob, stepFilename);
                            fd.append('project_code', 'CAD_FORGE');
                            fd.append('number', baseName + '_STEP');
                            fd.append('title', baseName.replace(/_/g, ' '));
                            fd.append('rev_code', 'A');
                            fd.append('created_by', 'cad-forge');
                            return fd;
                        })(),
                    });
                    if (uploadResp.ok) savedFiles.push({ label: 'STEP' });
                }
            } catch (e) { /* non-fatal */ }

            // Upload macro (.py) to DMS
            if (this.cadResult) {
                try {
                    const macroBlob = new Blob([this.cadResult], { type: 'text/x-python' });
                    const uploadResp = await fetch(`${API_BASE}/dms/upload`, {
                        method: 'POST',
                        body: (() => {
                            const fd = new FormData();
                            fd.append('file', macroBlob, this.cadFilename || 'ai_part.py');
                            fd.append('project_code', 'CAD_FORGE');
                            fd.append('number', baseName + '_MACRO');
                            fd.append('title', baseName.replace(/_/g, ' '));
                            fd.append('rev_code', 'A');
                            fd.append('created_by', 'cad-forge');
                            return fd;
                        })(),
                    });
                    if (uploadResp.ok) savedFiles.push({ label: 'Macro' });
                } catch (e) { /* non-fatal */ }
            }

            if (savedFiles.length > 0) {
                const labels = savedFiles.map(f => f.label).join(', ');
                this.cadMessages.push({ role: 'system', content: `💾 Saved to DMS: ${labels}` });
                this.showToast(`Saved ${savedFiles.length} file(s) to DMS (CAD_FORGE project)`, 'success');
            } else {
                this.showToast('No files could be saved to DMS', 'warning');
            }
            this.scrollCadChat();
        },

        // Mayo-inspired: Batch CAD format conversion
        async convertCadFormat(targetFormat) {
            const inViewer = this.currentModule === 'cadviewer';
            const msgArr = inViewer ? this.cadViewerMessages : this.cadMessages;
            if (!inViewer && !this.cadResult && !this.stlUrl) {
                this.showToast('Generate or load a part first', 'warning');
                return;
            }
            if (inViewer && !this.cadViewerFileId) {
                this.showToast('Load a CAD file first', 'warning');
                return;
            }
            this.cadProcessing = true;
            msgArr.push({ role: 'system', content: `🔄 Converting to ${targetFormat.toUpperCase()}...` });
            try {
                const resp = await fetch(`${API_BASE}/cad/convert`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        file_id: this.cadViewerFileId || this._convertFileId || null,
                        target_format: targetFormat,
                        precision: 0.1,
                    })
                });
                if (!resp.ok) {
                    const err = await resp.json().catch(() => ({ detail: 'Unknown error' }));
                    throw new Error(err.detail || 'Conversion failed');
                }
                const data = await resp.json();
                msgArr.push({ role: 'system', content: `✅ Converted to ${targetFormat.toUpperCase()}: ${data.filename}` });
                msgArr.push({ role: 'system', content: `📥 Download: ${data.download_url}` });
                window.open(data.download_url, '_blank');
            } catch (err) {
                msgArr.push({ role: 'system', content: `❌ Conversion failed: ${err.message}` });
                this.showToast('Conversion failed: ' + err.message, 'error');
            } finally {
                this.cadProcessing = false;
            }
        },
    };
}
