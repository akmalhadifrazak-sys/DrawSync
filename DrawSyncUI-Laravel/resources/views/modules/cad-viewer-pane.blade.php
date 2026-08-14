<!-- CAD Viewer Pane: Top bar + 3D canvas + overlays -->

<!-- Top Bar -->
<div class="px-4 py-2.5 border-b border-slate-200/60 flex justify-between items-center bg-white z-10">
    <div class="flex items-center gap-3">
        <span x-show="cadViewerSelectedDoc" class="text-xs font-medium text-slate-600">
            <span class="font-mono text-[#268BD2]" x-text="cadViewerSelectedDoc?.number || ''"></span>
            <span class="text-slate-400 mx-1">|</span>
            <span x-text="cadViewerSelectedDoc?.title || ''"></span>
        </span>
        <span x-show="!cadViewerSelectedDoc" class="text-xs text-slate-400 italic">No file selected</span>
    </div>
</div>

<!-- 3D Viewer Area -->
<div class="flex-1 relative overflow-hidden">
    <div class="absolute inset-0 canvas-bg flex flex-col" id="cadviewer-container">
        <!-- Empty state -->
        <div x-show="!cvStlUrl" class="cad-viewer-empty-state absolute inset-0 flex items-center justify-center flex-col pointer-events-none z-10 gap-3">
            <i class="fas fa-cubes text-[72px] text-slate-300"></i>
            <div class="text-center">
                <p class="text-slate-500 font-semibold text-sm">Select a CAD file to inspect</p>
                <p class="text-slate-400 text-xs mt-1">STEP &bull; STL &bull; IGES &bull; FCStd &bull; SolidWorks &bull; CATIA &bull; AutoCAD &bull; Inventor &bull; NX &bull; DWG &bull; DXF &bull; +more</p>
            </div>
            <button @click="cvOpenUpload()" class="mt-1 px-4 py-2 bg-[#268BD2] text-white text-xs font-bold rounded-lg hover:bg-[#268BD2]/90 transition-colors shadow-sm flex items-center gap-2 pointer-events-auto">
                <i class="fas fa-cloud-arrow-up text-[11px]"></i> Upload a CAD File
            </button>
        </div>
    </div>
    @include('modules.cad-viewer-overlays')
</div>

<!-- Upload Choice Modal -->
<div x-show="cvUploadShow" x-transition.opacity class="fixed inset-0 z-[200] flex items-center justify-center bg-black/40" style="display: none;">
    <div class="bg-white rounded-2xl shadow-2xl w-[480px] max-w-[90vw] overflow-hidden" @click.outside="cvCloseUpload()">
        <div class="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
            <h3 class="text-sm font-bold text-slate-800">Load CAD File</h3>
            <button @click="cvCloseUpload()" class="text-slate-400 hover:text-slate-600 transition-colors">
                <i class="fas fa-times text-sm"></i>
            </button>
        </div>
        <div class="p-5">
            <!-- Two options -->
            <div class="grid grid-cols-2 gap-3 mb-4">
                <button @click="cvUploadTab = 'search'; if(!cadViewerLoaded) loadCadViewerDocs()"
                    class="p-4 rounded-xl border-2 transition-all text-left"
                    :class="cvUploadTab === 'search' ? 'border-[#268BD2] bg-[#268BD2]/5' : 'border-slate-200 hover:border-slate-300'">
                    <i class="fas fa-search text-[#268BD2] text-lg mb-2"></i>
                    <p class="text-xs font-bold text-slate-700">Search from System</p>
                    <p class="text-[10px] text-slate-500 mt-0.5">Browse existing CAD documents</p>
                </button>
                <button @click="cvUploadTab = 'upload'"
                    class="p-4 rounded-xl border-2 transition-all text-left"
                    :class="cvUploadTab === 'upload' ? 'border-[#268BD2] bg-[#268BD2]/5' : 'border-slate-200 hover:border-slate-300'">
                    <i class="fas fa-cloud-arrow-up text-[#859900] text-lg mb-2"></i>
                    <p class="text-xs font-bold text-slate-700">Upload from External</p>
                    <p class="text-[10px] text-slate-500 mt-0.5">Upload a new CAD file</p>
                </button>
            </div>

            <!-- Search from System -->
            <div x-show="cvUploadTab === 'search'">
                <div class="relative mb-3">
                    <i class="fas fa-search absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 text-xs"></i>
                    <input type="text" x-model="cadViewerSearch" placeholder="Search by number or title..."
                        class="w-full pl-9 pr-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:border-[#268BD2] focus:ring-1 focus:ring-[#268BD2] transition-colors">
                </div>
                <div class="max-h-[280px] overflow-y-auto border border-slate-100 rounded-lg">
                    <div x-show="cadViewerLoading" class="flex items-center justify-center py-6 text-slate-400">
                        <i class="fas fa-spinner fa-spin text-sm mr-2"></i>
                        <span class="text-xs">Loading...</span>
                    </div>
                    <div x-show="!cadViewerLoading && cadViewerFilteredDocs().length === 0" class="text-center py-6 text-slate-400">
                        <p class="text-xs">No CAD files found</p>
                    </div>
                    <template x-for="doc in cadViewerFilteredDocs()" :key="doc.id">
                        <button @click="cadViewerLoadDoc(doc); cvCloseUpload()"
                            class="w-full text-left px-3 py-2.5 border-b border-slate-100 hover:bg-slate-50 transition-colors">
                            <div class="flex items-start gap-2">
                                <i class="fas text-slate-400 text-sm mt-0.5"
                                   :class="cadViewerFileIcon(doc.revisions?.[doc.revisions.length-1]?.file?.ext || '')"></i>
                                <div class="min-w-0 flex-1">
                                    <p class="text-[11px] font-mono text-[#268BD2] truncate" x-text="doc.number"></p>
                                    <p class="text-xs font-medium text-slate-700 truncate" x-text="doc.title"></p>
                                    <div class="flex items-center gap-2 mt-0.5">
                                        <span class="text-[9px] font-bold uppercase px-1.5 py-0.5 rounded text-slate-500 bg-slate-100"
                                              x-text="(doc.revisions?.[doc.revisions.length-1]?.file?.ext || '').replace('.', '').toUpperCase()"></span>
                                        <span class="text-[9px] text-slate-400" x-text="formatFileSize(doc.revisions?.[doc.revisions.length-1]?.file?.size || 0)"></span>
                                    </div>
                                </div>
                            </div>
                        </button>
                    </template>
                </div>
            </div>

            <!-- Upload from External -->
            <div x-show="cvUploadTab === 'upload'">
                <div class="space-y-3">
                    <div>
                        <label class="text-[11px] font-semibold text-slate-600 block mb-1">CAD File</label>
                        <div class="border-2 border-dashed border-slate-200 rounded-lg p-4 text-center hover:border-[#268BD2] transition-colors cursor-pointer relative">
                            <input type="file" @change="cvOnFileSelect($event)" class="absolute inset-0 opacity-0 cursor-pointer"
                                accept=".stl,.step,.stp,.stpz,.fcstd,.iges,.igs,.obj,.ply,.3mf,.amf,.dae,.brep,.dwg,.dxf,.gxw,.sldprt,.sldasm,.slddrw,.catpart,.catproduct,.catdrawing,.cgr,.model,.exp,.ipt,.iam,.idw,.prt,.asm,.session,.x_t,.x_b,.xmt_txt,.xmt_bin,.p_b,.xmp_bin,.p_t,.xmp_txt,.sat,.sab,.asat,.asab,.jt,.xcgm,.par,.psm,.3dxml,.vda,.3dm,.pdf,.jpg,.jpeg,.jpe,.png,.gif,.webp,.bmp,.svg,.tif,.tiff,.heic,.heif,.ai,.txt,.nc,.ncd,.min,.mpf,.eia,.h,.xls,.xlsx,.csv,.doc,.docx,.ppt,.pptx">
                            <template x-if="!cvUploadFile">
                                <div class="pointer-events-none">
                                    <i class="fas fa-cloud-arrow-up text-2xl text-slate-300 mb-1"></i>
                                    <p class="text-xs text-slate-500">Click to select a file</p>
                                    <p class="text-[10px] text-slate-400 mt-0.5">3D CAD: STL, STEP, IGES, FCStd, CATPart, SolidWorks, Inventor, NX, +more</p>
                                    <p class="text-[10px] text-slate-400 mt-0.5">2D CAD: DWG, DXF, GXW &bull; Docs: PDF, Images, Office, Text</p>
                                </div>
                            </template>
                            <template x-if="cvUploadFile">
                                <div class="pointer-events-none">
                                    <i class="fas fa-file-check text-2xl text-[#859900] mb-1"></i>
                                    <p class="text-xs font-medium text-slate-700" x-text="cvUploadFile.name"></p>
                                    <p class="text-[10px] text-slate-400" x-text="formatFileSize(cvUploadFile.size)"></p>
                                </div>
                            </template>
                        </div>
                    </div>
                    <div class="grid grid-cols-2 gap-3">
                        <div>
                            <label class="text-[11px] font-semibold text-slate-600 block mb-1">Document Number</label>
                            <input type="text" x-model="cvUploadNumber" placeholder="e.g. BRG-001"
                                class="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:border-[#268BD2] focus:ring-1 focus:ring-[#268BD2] transition-colors">
                        </div>
                        <div>
                            <label class="text-[11px] font-semibold text-slate-600 block mb-1">Title</label>
                            <input type="text" x-model="cvUploadTitle" placeholder="e.g. Bearing Housing"
                                class="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:border-[#268BD2] focus:ring-1 focus:ring-[#268BD2] transition-colors">
                        </div>
                    </div>
                    <div x-show="cvUploadError" class="text-xs text-red-500 bg-red-50 rounded-lg px-3 py-2" x-text="cvUploadError"></div>
                    <button @click="cvSubmitUpload()" :disabled="cvUploading"
                        class="w-full py-2.5 bg-[#268BD2] text-white text-xs font-bold rounded-lg hover:bg-[#268BD2]/90 transition-colors disabled:opacity-50 flex items-center justify-center gap-2">
                        <i class="fas fa-spinner fa-spin text-[10px]" x-show="cvUploading"></i>
                        <span x-text="cvUploading ? 'Uploading...' : 'Upload & View'"></span>
                    </button>
                </div>
            </div>
        </div>
    </div>
</div>
