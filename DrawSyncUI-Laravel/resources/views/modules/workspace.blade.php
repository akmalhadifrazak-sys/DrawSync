<!-- MODULE H: Workspace (Customer -> Project -> Part -> Drawings -> Assembly) -->
<div x-show="currentModule === 'customers'" class="p-6 h-full absolute inset-0 flex flex-col" style="display: none;"
     x-init="$watch('currentModule', val => { if(val === 'customers' && !custLoaded) loadCustomers() })">

    <!-- Customer search -->
    <div class="mb-4 relative max-w-md" x-show="!custSelected && !partProject">
        <i class="fas fa-search absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400 text-sm"></i>
        <input type="text" x-model="custSearch" placeholder="Search customers..."
            class="ds-input w-full pl-10 pr-4 py-2 bg-slate-100/80 border border-transparent rounded-lg text-[13px] placeholder:text-slate-400">
    </div>

    <!-- Customer Detail View (when a customer is selected) -->
    <template x-if="custSelected">
        <div class="flex-1 overflow-auto">
            <div class="mb-4 flex items-center gap-2">
                <button @click="custSelected = null; custSelectedProjects = []" class="text-[13px] text-slate-500 hover:text-[#268BD2] flex items-center gap-1.5 transition-colors">
                    <i class="fas fa-arrow-left text-xs"></i> Back to Customers
                </button>
                <span class="text-slate-300 text-xs">/</span>
                <h3 class="text-[15px] font-bold text-slate-800" x-text="custSelected.name"></h3>
            </div>
            <!-- Customer Info Card -->
            <div class="ds-card p-4 mb-5">
                <div class="flex items-start gap-3">
                    <div class="w-10 h-10 rounded-lg bg-data-3-soft flex items-center justify-center flex-shrink-0">
                        <i class="fas fa-map-marker-alt text-[#6C71C4] text-sm"></i>
                    </div>
                    <div class="min-w-0">
                        <p class="text-[10px] text-slate-400 uppercase tracking-wider font-medium">Address</p>
                        <p class="text-[13px] text-slate-800 mt-0.5" x-text="custSelected.address || '—'"></p>
                    </div>
                </div>
            </div>
            <!-- Projects for this Customer -->
            <div class="flex justify-between items-center mb-3">
                <h4 class="font-semibold text-slate-700 text-[13px] flex items-center gap-2">
                    <i class="fas fa-project-diagram text-slate-400 text-xs"></i>
                    Projects (<span x-text="custSelectedProjects.length"></span>)
                </h4>
                <button @click="registerProductFromCustomer(custSelected)"
                    class="flex items-center gap-1.5 px-3 py-1.5 bg-[#859900] text-white rounded-lg text-xs font-medium hover:bg-[#6B7600] transition-colors">
                    <i class="fas fa-plus text-[10px]"></i> Register Project
                </button>
            </div>
            <div class="ds-card overflow-hidden">
                <table class="w-full text-sm text-left">
                    <thead class="text-xs text-slate-500 uppercase bg-slate-50/50 border-b border-slate-200/60">
                        <tr>
                            <th class="px-5 py-3 font-semibold">Code</th>
                            <th class="px-5 py-3 font-semibold">Project</th>
                            <th class="px-5 py-3 font-semibold">Type</th>
                            <th class="px-5 py-3 font-semibold">Actions</th>
                        </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100">
                        <template x-for="proj in custSelectedProjects" :key="proj.id">
                            <tr class="hover:bg-slate-50 transition-colors">
                                <td class="px-5 py-3 font-mono text-[#268BD2] font-medium cursor-pointer" @click="openProjectParts(proj)" x-text="proj.code"></td>
                                <td class="px-5 py-3 text-slate-700 cursor-pointer" @click="openProjectParts(proj)" x-text="proj.name"></td>
                                <td class="px-5 py-3">
                                    <div class="flex flex-wrap gap-1.5 text-[10px] font-medium">
                                        <span x-show="((proj.engineering_categories || {}).machine || 0) > 0"
                                              class="px-1.5 py-0.5 rounded bg-[#268BD2]/10 text-[#268BD2] flex items-center gap-1">
                                            <i class="fas fa-cog text-[8px]"></i>Machine <span x-text="(proj.engineering_categories || {}).machine || 0"></span>
                                        </span>
                                        <span x-show="((proj.engineering_categories || {}).tooling || 0) > 0"
                                              class="px-1.5 py-0.5 rounded bg-[#B58900]/10 text-[#B58900] flex items-center gap-1">
                                            <i class="fas fa-wrench text-[8px]"></i>Tooling <span x-text="(proj.engineering_categories || {}).tooling || 0"></span>
                                        </span>
                                        <span x-show="((proj.engineering_categories || {}).electrical || 0) > 0"
                                              class="px-1.5 py-0.5 rounded bg-[#CB4B16]/10 text-[#CB4B16] flex items-center gap-1">
                                            <i class="fas fa-bolt text-[8px]"></i>Electrical <span x-text="(proj.engineering_categories || {}).electrical || 0"></span>
                                        </span>
                                        <span x-show="((proj.engineering_categories || {}).machine || 0) === 0 && ((proj.engineering_categories || {}).tooling || 0) === 0 && ((proj.engineering_categories || {}).electrical || 0) === 0"
                                              class="text-slate-400 text-[10px]">—</span>
                                    </div>
                                </td>
                                <td class="px-5 py-3">
                                    <button @click.stop="openEditProjectModal(proj)" class="text-slate-400 hover:text-[#268BD2] mr-2" title="Edit Project">
                                        <i class="fas fa-pencil-alt"></i>
                                    </button>
                                    <button @click="openProjectParts(proj)" class="text-[#268BD2] hover:text-[#268BD2]/80 text-xs font-medium" title="Open project documents">
                                        <i class="fas fa-folder-tree"></i>
                                    </button>
                                </td>
                            </tr>
                        </template>
                        <template x-if="custSelectedProjects.length === 0">
                            <tr><td colspan="4" class="px-5 py-8 text-center text-slate-400">No projects yet for this customer</td></tr>
                        </template>
                    </tbody>
                </table>
            </div>
        </div>
    </template>

    <!-- Project Documents View (Level 2) -->
    <template x-if="!custSelected && partProject && designCategoryView && !partDetailView">
        <div class="flex-1 overflow-auto">
            <div class="mb-4 flex items-center gap-2">
                <button @click="custSelected = partCustomer; partProject = null; designCategoryView = false; engineeringTab = 'machine'; designCategoryTab = 'drawing'; designCategoryParts = {}; designCategoryDocs = {}; projectAllDocs = [];" class="text-[13px] text-slate-500 hover:text-[#268BD2] flex items-center gap-1.5 transition-colors">
                    <i class="fas fa-arrow-left text-xs"></i> Back
                </button>
                <span class="text-slate-300 text-xs">/</span>
                <h3 class="text-[15px] font-bold text-slate-800">Project Documents — <span x-text="partProject.name"></span> (<span x-text="partProject.code"></span>)</h3>
            </div>

            <!-- Row 1: Engineering Type Tabs -->
            <div class="flex border-b border-slate-200/60 mb-2 overflow-x-auto">
                <button @click="engineeringTab = 'machine'"
                    class="px-5 py-3 text-[13px] font-medium transition-all whitespace-nowrap"
                    :class="engineeringTab === 'machine' ? 'text-[#268BD2] border-b-2 border-[#268BD2]' : 'text-slate-500 hover:text-slate-700 border-b-2 border-transparent'">
                    <i class="fas fa-cog mr-2 text-xs"></i>Machine
                </button>
                <button @click="engineeringTab = 'tooling'"
                    class="px-5 py-3 text-[13px] font-medium transition-all whitespace-nowrap"
                    :class="engineeringTab === 'tooling' ? 'text-[#268BD2] border-b-2 border-[#268BD2]' : 'text-slate-500 hover:text-slate-700 border-b-2 border-transparent'">
                    <i class="fas fa-wrench mr-2 text-xs"></i>Tooling / Jig / Die
                </button>
                <button @click="engineeringTab = 'electrical'"
                    class="px-5 py-3 text-[13px] font-medium transition-all whitespace-nowrap"
                    :class="engineeringTab === 'electrical' ? 'text-[#268BD2] border-b-2 border-[#268BD2]' : 'text-slate-500 hover:text-slate-700 border-b-2 border-transparent'">
                    <i class="fas fa-bolt mr-2 text-xs"></i>Electrical
                </button>
            </div>

            <div x-show="designCategoryLoading" class="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <div class="lg:col-span-1">
                    <div class="ds-card p-5 space-y-3 animate-pulse">
                        <div class="h-5 bg-slate-200/60 rounded w-2/3"></div>
                        <div class="h-9 bg-slate-200/60 rounded"></div>
                        <div class="h-9 bg-slate-200/60 rounded"></div>
                        <div class="h-9 bg-slate-200/60 rounded"></div>
                        <div class="h-9 bg-[#268BD2]/30 rounded"></div>
                    </div>
                </div>
                <div class="lg:col-span-2">
                    <div class="ds-card p-5 space-y-3 animate-pulse">
                        <div class="h-5 bg-slate-200/60 rounded w-1/3"></div>
                        <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
                            <template x-for="i in 6" :key="i">
                                <div class="h-36 bg-slate-200/60 rounded-lg"></div>
                            </template>
                        </div>
                    </div>
                </div>
            </div>

            <div x-show="!designCategoryLoading" class="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <!-- Upload Panel -->
                <div class="lg:col-span-1">
                    <div class="ds-card p-5">
                        <h4 class="font-semibold text-slate-800 mb-4 flex items-center gap-2">
                            <i class="fas fa-upload text-[#268BD2]"></i>
                            <span>Upload Project Document</span>
                        </h4>
                        <div class="space-y-3">
                            <div>
                                <label class="block text-xs font-medium text-slate-600 mb-1">Part Name</label>
                                <input type="text" x-model="designCategoryUploadForm.title"
                                    class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm"
                                    placeholder="e.g. Lower Brace Sub Assy">
                            </div>
                            <div>
                                <label class="block text-xs font-medium text-slate-600 mb-1">Document category</label>
                                <select x-model="designCategoryUploadForm.category" class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm">
                                    <option value="drawing">Drawing</option>
                                    <option value="assembly">Assembly drawing</option>
                                    <option value="cad">CAD</option>
                                </select>
                            </div>
                            <div>
                                <label class="block text-xs font-medium text-slate-600 mb-1">File</label>
                                <input x-ref="dcFileInput" type="file" @change="designCategoryUploadForm.file = $event.target.files[0]"
                                    accept=".stl,.step,.stp,.stpz,.fcstd,.iges,.igs,.obj,.ply,.3mf,.amf,.dae,.brep,.dwg,.dxf,.gxw,.sldprt,.sldasm,.slddrw,.catpart,.catproduct,.catdrawing,.cgr,.model,.exp,.ipt,.iam,.idw,.prt,.asm,.session,.x_t,.x_b,.xmt_txt,.xmt_bin,.p_b,.xmp_bin,.p_t,.xmp_txt,.sat,.sab,.asat,.asab,.jt,.xcgm,.par,.psm,.3dxml,.vda,.3dm,.pdf,.jpg,.jpeg,.jpe,.png,.gif,.webp,.bmp,.svg,.tif,.tiff,.heic,.heif,.ai,.txt,.nc,.ncd,.min,.mpf,.eia,.h,.xls,.xlsx,.csv,.doc,.docx,.ppt,.pptx"
                                    class="w-full text-xs text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border-0 file:bg-slate-100 file:text-slate-700 hover:file:bg-slate-200">
                            </div>
                            <p x-show="designCategoryUploadError" class="text-[#DC322F] text-xs" x-text="designCategoryUploadError"></p>
                            <button @click="uploadDesignCategoryDrawing()" :disabled="designCategoryUploading"
                                class="w-full px-4 py-2 bg-[#268BD2] text-white rounded-md text-sm font-medium hover:bg-[#268BD2] disabled:opacity-50 flex items-center justify-center gap-2 transition-colors">
                                <i class="fas fa-cloud-upload-alt"></i>
                                <span x-text="designCategoryUploading ? 'Uploading...' : 'Upload Document'"></span>
                            </button>
                        </div>
                    </div>
                </div>

                <!-- Drawings List / Grid -->
                <div class="lg:col-span-2">
                    <div class="ds-card overflow-hidden">
                        <div class="px-5 py-3 border-b border-slate-200/60 bg-slate-50/50 flex items-center justify-between">
                            <div class="flex items-center gap-1">
                                <button @click="designCategoryTab = 'drawing'"
                                        :class="designCategoryTab === 'drawing' ? 'bg-white text-[#268BD2] shadow-sm' : 'text-slate-500 hover:text-slate-700'"
                                        class="px-3 py-1.5 rounded-md text-xs font-medium transition-all flex items-center gap-1.5"
                                        title="Drawing" aria-label="Drawing">
                                    <i class="fas fa-file-alt"></i>
                                    <span>Drawing</span>
                                    <span class="text-[10px] opacity-70" x-text="'(' + ((designCategoryDocs[engineeringTab] && designCategoryDocs[engineeringTab].drawing || []).length) + ')'"></span>
                                </button>
                                <button @click="designCategoryTab = 'assembly'"
                                        :class="designCategoryTab === 'assembly' ? 'bg-white text-[#268BD2] shadow-sm' : 'text-slate-500 hover:text-slate-700'"
                                        class="px-3 py-1.5 rounded-md text-xs font-medium transition-all flex items-center gap-1.5"
                                        title="Assembly drawing" aria-label="Assembly drawing">
                                    <i class="fas fa-layer-group"></i>
                                    <span>Assembly</span>
                                    <span class="text-[10px] opacity-70" x-text="'(' + ((designCategoryDocs[engineeringTab] && designCategoryDocs[engineeringTab].assembly || []).length) + ')'"></span>
                                </button>
                                <button @click="designCategoryTab = 'cad'"
                                        :class="designCategoryTab === 'cad' ? 'bg-white text-[#268BD2] shadow-sm' : 'text-slate-500 hover:text-slate-700'"
                                        class="px-3 py-1.5 rounded-md text-xs font-medium transition-all flex items-center gap-1.5"
                                        title="CAD" aria-label="CAD">
                                    <i class="fas fa-cube"></i>
                                    <span>CAD</span>
                                    <span class="text-[10px] opacity-70" x-text="'(' + ((designCategoryDocs[engineeringTab] && designCategoryDocs[engineeringTab].cad || []).length) + ')'"></span>
                                </button>
                            </div>
                            <div class="flex items-center gap-3">
                                <!-- Document search -->
                                <div class="relative">
                                    <i class="fas fa-search absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400 text-[10px]"></i>
                                    <input type="text" x-model="docSearch" placeholder="Filter docs..."
                                        class="ds-input pl-7 pr-3 py-1.5 bg-slate-100/80 border border-transparent rounded-md text-xs w-36 placeholder:text-slate-400">
                                </div>
                                <span class="text-xs text-slate-500" x-text="currentTabDocs().length + ' file(s)'"></span>
                                <div class="flex items-center bg-slate-100 rounded-lg p-0.5" role="group" aria-label="View mode">
                                    <button @click="workspaceViewMode = 'grid'"
                                            :class="workspaceViewMode === 'grid' ? 'bg-white text-[#268BD2] shadow-sm' : 'text-slate-500 hover:text-slate-700'"
                                            class="px-2.5 py-1.5 rounded-md text-xs font-medium transition-all flex items-center gap-1.5"
                                            title="Grid view" aria-label="Grid view">
                                        <i class="fas fa-th-large"></i>
                                    </button>
                                    <button @click="workspaceViewMode = 'list'"
                                            :class="workspaceViewMode === 'list' ? 'bg-white text-[#268BD2] shadow-sm' : 'text-slate-500 hover:text-slate-700'"
                                            class="px-2.5 py-1.5 rounded-md text-xs font-medium transition-all flex items-center gap-1.5"
                                            title="List view" aria-label="List view">
                                        <i class="fas fa-list"></i>
                                    </button>
                                </div>
                            </div>
                        </div>

                        <!-- Grid View -->
                        <div x-show="workspaceViewMode === 'grid'" class="p-5">
                            <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
                                <template x-for="doc in currentTabDocs()" :key="doc.id">
                                    <div class="ds-card-interactive p-0 flex flex-col overflow-hidden group cursor-pointer">
                                        <!-- Thumbnail -->
                                        <div class="h-36 bg-slate-100 border-b border-slate-200/60 flex items-center justify-center relative overflow-hidden">
                                            <template x-if="doc.latest_file_id && isThumbnailFile(doc.latest_ext) && !doc._thumbFailed">
                                                <img :src="fileThumbnailUrl(doc.latest_file_id, doc.latest_ext)" class="w-full h-full object-cover" alt="" loading="lazy" x-on:error="onThumbError(doc)">
                                            </template>
                                            <template x-if="!doc.latest_file_id || !isThumbnailFile(doc.latest_ext) || doc._thumbFailed">
                                                <div class="flex flex-col items-center justify-center text-slate-400">
                                                    <i class="fas text-3xl mb-2" :class="fileIconFor(doc.latest_ext)"></i>
                                                    <span class="text-[10px] uppercase tracking-wider font-medium" x-text="(doc.latest_ext || '—').toUpperCase()"></span>
                                                </div>
                                            </template>
                                            <div class="absolute top-2 right-2">
                                                <span class="px-1.5 py-0.5 rounded text-[10px] font-medium" :class="doc.status === 'Released' ? 'bg-data-5-soft text-[#859900] border border-[#859900]/20' : 'bg-slate-100 text-slate-600 border border-slate-200'" x-text="doc.status"></span>
                                            </div>
                                        </div>
                                        <!-- Info -->
                                        <div class="p-4 flex-1 flex flex-col">
                                            <p class="font-mono text-sm text-[#268BD2] font-medium truncate" x-text="doc.number"></p>
                                            <p class="text-xs text-slate-600 mt-0.5 line-clamp-2" x-text="doc.title"></p>
                                            <div class="mt-2 flex items-center gap-2">
                                                <template x-if="doc.part_number">
                                                    <button @click.stop="openPartDetail(doc)" class="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-medium bg-[#6C71C4]/10 text-[#6C71C4] hover:bg-[#6C71C4]/20 transition-colors" :title="doc.part_name || ''">
                                                        <i class="fas fa-cog text-[8px]"></i>
                                                        <span x-text="doc.part_number"></span>
                                                    </button>
                                                </template>
                                            </div>
                                            <div class="mt-auto pt-3 flex items-center justify-between text-xs text-slate-500">
                                                <span>Rev <span x-text="doc.latest_rev || 'A'"></span></span>
                                                <div class="flex items-center gap-2">
                                                    <a x-show="doc.latest_file_id" @click.stop :href="fileDownloadUrl(doc.latest_file_id)" class="p-1.5 text-slate-400 hover:text-[#268BD2] transition-colors rounded hover:bg-slate-100" title="Download" aria-label="Download drawing">
                                                        <i class="fas fa-download"></i>
                                                    </a>
                                                    <button @click.stop="openPartDetail(doc)" class="p-1.5 text-slate-400 hover:text-[#268BD2] transition-colors rounded hover:bg-slate-100" title="View detail" aria-label="View detail">
                                                        <i class="fas fa-eye"></i>
                                                    </button>
                                                    <button @click.stop="editDocumentTitle(doc)" class="p-1.5 text-slate-400 hover:text-[#268BD2] transition-colors rounded hover:bg-slate-100" title="Edit Part Name" aria-label="Edit Part Name">
                                                        <i class="fas fa-pencil-alt"></i>
                                                    </button>
                                                    <button @click.stop="deleteDocument(doc)" class="p-1.5 text-slate-400 hover:text-[#DC322F] transition-colors rounded hover:bg-red-50" title="Delete" aria-label="Delete document">
                                                        <i class="fas fa-trash"></i>
                                                    </button>
                                                </div>
                                            </div>
                                        </div>
                                    </div>
                                </template>
                            </div>
                            <template x-if="currentTabDocs().length === 0">
                                <div class="py-12 text-center text-slate-400">
                                    <i class="fas fa-file-alt text-4xl mb-3"></i>
                                    <p>No documents uploaded for this category yet</p>
                                </div>
                            </template>
                        </div>

                        <!-- List View -->
                        <div x-show="workspaceViewMode === 'list'" class="divide-y divide-slate-100">
                            <template x-for="doc in currentTabDocs()" :key="doc.id">
                                <div class="px-5 py-4 hover:bg-slate-50 transition-colors flex items-center justify-between cursor-pointer group">
                                    <div class="flex items-center gap-3 min-w-0">
                                        <div class="w-10 h-10 rounded bg-slate-100 flex items-center justify-center text-slate-400 flex-shrink-0 border border-slate-200">
                                            <i class="fas" :class="fileIconFor(doc.latest_ext)"></i>
                                        </div>
                                        <div class="min-w-0">
                                            <p class="font-mono text-sm text-[#268BD2] font-medium group-hover:text-[#1F7AB8] transition-colors" x-text="doc.number"></p>
                                            <p class="text-xs text-slate-600 mt-0.5" x-text="doc.title"></p>
                                            <div class="flex items-center gap-2 text-xs text-slate-400 mt-1">
                                                <span>Rev <span x-text="doc.latest_rev || 'A'"></span></span>
                                                <span>·</span>
                                                <span class="px-1.5 py-0.5 rounded text-[10px] font-medium" :class="doc.status === 'Released' ? 'bg-data-5-soft text-[#859900]' : 'bg-slate-100 text-slate-600'" x-text="doc.status"></span>
                                                <template x-if="doc.part_number">
                                                    <button @click.stop="openPartDetail(doc)" class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-medium bg-[#6C71C4]/10 text-[#6C71C4] hover:bg-[#6C71C4]/20 transition-colors" :title="doc.part_name || ''">
                                                        <i class="fas fa-cog text-[8px]"></i>
                                                        <span x-text="doc.part_number"></span>
                                                    </button>
                                                </template>
                                            </div>
                                        </div>
                                    </div>
                                    <div class="flex items-center gap-2 flex-shrink-0">
                                        <a x-show="doc.latest_file_id" @click.stop :href="fileDownloadUrl(doc.latest_file_id)" class="p-2 text-slate-500 hover:text-[#268BD2] transition-colors" title="Download" aria-label="Download drawing">
                                            <i class="fas fa-download"></i>
                                        </a>
                                        <button @click.stop="openPartDetail(doc)" class="p-2 text-slate-500 hover:text-[#268BD2] transition-colors" title="View detail" aria-label="View detail">
                                            <i class="fas fa-eye"></i>
                                        </button>
                                        <button @click.stop="editDocumentTitle(doc)" class="p-2 text-slate-500 hover:text-[#268BD2] transition-colors" title="Edit Part Name" aria-label="Edit Part Name">
                                            <i class="fas fa-pencil-alt"></i>
                                        </button>
                                        <button @click.stop="deleteDocument(doc)" class="p-2 text-slate-500 hover:text-[#DC322F] transition-colors" title="Delete" aria-label="Delete document">
                                            <i class="fas fa-trash"></i>
                                        </button>
                                    </div>
                                </div>
                            </template>
                            <template x-if="currentTabDocs().length === 0">
                                <div class="px-5 py-12 text-center text-slate-400">
                                    <i class="fas fa-file-alt text-4xl mb-3"></i>
                                    <p>No documents uploaded for this category yet</p>
                                </div>
                            </template>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </template>

    <!-- Part Detail View (Level 3 — documents grouped by drawing_type) -->
    <template x-if="!custSelected && partDetailView && partDetailData">
        <div class="flex-1 overflow-auto">
            <div class="mb-4 flex items-center gap-2">
                <button @click="partDetailView = false; partDetailData = null; partDetailDocs = []; partDetailGrouped = {};" class="text-[13px] text-slate-500 hover:text-[#268BD2] flex items-center gap-1.5 transition-colors">
                    <i class="fas fa-arrow-left text-xs"></i> Back to Categories
                </button>
                <span class="text-slate-300 text-xs">/</span>
                <h3 class="text-[15px] font-bold text-slate-800">Part Detail</h3>
            </div>

            <!-- Part Metadata Header (hidden in viewer-only mode) -->
            <div class="ds-card p-5 mb-5 hidden">
                <div class="flex items-start justify-between">
                    <div class="flex items-start gap-4">
                        <div class="w-12 h-12 rounded-lg bg-[#6C71C4]/10 flex items-center justify-center flex-shrink-0 border border-[#6C71C4]/20">
                            <i class="fas fa-cog text-[#6C71C4]"></i>
                        </div>
                        <div>
                            <p class="font-mono text-sm text-[#268BD2] font-medium" x-text="partDetailData.part_number"></p>
                            <p class="text-base text-slate-800 font-semibold mt-0.5" x-text="partDetailData.part_name"></p>
                            <div class="flex items-center gap-3 mt-2 text-xs text-slate-500">
                                <span class="flex items-center gap-1"><i class="fas fa-file-alt text-[10px]"></i> <span x-text="Object.values(partDetailGrouped).flat().length"></span> documents</span>
                                <span x-show="partDetailData.material" class="flex items-center gap-1"><i class="fas fa-cube text-[10px]"></i> <span x-text="partDetailData.material"></span></span>
                                <span x-show="partDetailData.quantity" class="flex items-center gap-1"><i class="fas fa-hashtag text-[10px]"></i> <span x-text="partDetailData.quantity"></span> qty</span>
                                <span x-show="partDetailData.status" class="flex items-center gap-1"><i class="fas fa-info-circle text-[10px]"></i> <span x-text="partDetailData.status"></span></span>
                            </div>
                        </div>
                    </div>
                    <button @click="uploadForPart(partDetailData)" class="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-[#268BD2] text-white text-[13px] font-medium hover:bg-[#1F7AB8] transition-colors">
                        <i class="fas fa-upload text-[11px]"></i>
                        Upload for this Part
                    </button>
                </div>
            </div>

            <h4 class="font-semibold text-slate-700 text-[13px] mb-4 flex items-center gap-2">
                <i class="fas fa-folder-open text-slate-400 text-xs"></i>
                Drawings & Documents
            </h4>

            <template x-if="partPreviewDoc">
                <div class="ds-card overflow-hidden mb-6">
                    <div class="px-4 py-3 border-b border-slate-200 flex items-center justify-between gap-3">
                        <div class="min-w-0">
                            <p class="font-mono text-xs text-[#268BD2] truncate" x-text="partPreviewDoc.number"></p>
                            <p class="text-sm font-semibold text-slate-700 truncate" x-text="partPreviewDoc.title"></p>
                        </div>
                        <div class="flex items-center gap-2 flex-shrink-0">
                            <a :href="fileDownloadUrl(partPreviewDoc.latest_file_id)" class="px-3 py-1.5 rounded-md bg-slate-100 text-slate-600 text-xs font-medium hover:bg-slate-200" title="Download document">
                                <i class="fas fa-download mr-1"></i>Download
                            </a>
                        </div>
                    </div>
                    <div class="min-h-[420px] bg-slate-100 flex items-center justify-center p-4 relative">
                        <template x-if="isImageFile(partPreviewDoc.latest_ext)">
                            <img :src="filePreviewUrl(partPreviewDoc.latest_file_id)" class="max-w-full max-h-[620px] object-contain shadow-sm bg-white" alt="Document preview">
                        </template>
                        <template x-if="(partPreviewDoc.latest_ext || '').toLowerCase() === '.pdf' || isOfficeFile(partPreviewDoc.latest_ext)">
                            <iframe :src="filePreviewUrl(partPreviewDoc.latest_file_id)" class="w-full h-[620px] bg-white border border-slate-200" title="Document preview"></iframe>
                        </template>
                        <template x-if="is2dCadFile(partPreviewDoc.latest_ext)">
                            <iframe :src="preview2dUrl(partPreviewDoc.latest_file_id)" class="w-full h-[620px] bg-white border border-slate-200 rounded-lg" title="2D CAD preview"></iframe>
                        </template>
                        <template x-if="isCadFile(partPreviewDoc.latest_ext) && !is2dCadFile(partPreviewDoc.latest_ext)">
                            <div class="w-full h-[620px] flex flex-col items-center justify-center bg-slate-50 border border-slate-200 rounded-lg">
                                <i class="fas fa-cube text-5xl text-[#268BD2] mb-4"></i>
                                <p class="text-sm font-medium text-slate-700">CAD file detected</p>
                                <p class="text-xs text-slate-500 mt-1">Opening in CAD Viewer...</p>
                                <div class="mt-4 flex items-center gap-2 text-slate-400">
                                    <i class="fas fa-spinner fa-spin text-xs"></i>
                                    <span class="text-xs">Loading 3D viewer</span>
                                </div>
                            </div>
                        </template>
                        <template x-if="isTextFile(partPreviewDoc.latest_ext)">
                            <iframe :src="filePreviewUrl(partPreviewDoc.latest_file_id)" class="w-full h-[620px] bg-white border border-slate-200 font-mono" title="Text file preview"></iframe>
                        </template>
                        <template x-if="!isImageFile(partPreviewDoc.latest_ext) && (partPreviewDoc.latest_ext || '').toLowerCase() !== '.pdf' && !isOfficeFile(partPreviewDoc.latest_ext) && !isCadFile(partPreviewDoc.latest_ext) && !isTextFile(partPreviewDoc.latest_ext)">
                            <div class="text-center text-slate-400 py-16">
                                <i class="fas text-5xl mb-3" :class="fileIconFor(partPreviewDoc.latest_ext)"></i>
                                <p class="text-sm">Preview is not available for this file type.</p>
                                <p class="text-xs mt-1">Use Download to save the document.</p>
                            </div>
                        </template>
                    </div>
                </div>
            </template>

            <!-- Documents grouped by drawing_type (hidden in viewer page) -->
            <template x-for="(docs, dtype) in partDetailGrouped" :key="dtype">
                <div class="mb-5 hidden">
                    <h5 class="text-sm font-semibold text-slate-600 uppercase tracking-wide mb-2 flex items-center gap-2">
                        <i class="fas" :class="parseDocDiscipline(dtype) === 'machine' ? 'fa-cog text-[#268BD2]' : parseDocDiscipline(dtype) === 'tooling' ? 'fa-wrench text-[#6C71C4]' : parseDocDiscipline(dtype) === 'electrical' ? 'fa-bolt text-[#CB4B16]' : 'fa-layer-group text-slate-400'"></i>
                        <span x-text="dtype"></span>
                        <span class="text-xs font-normal text-slate-400" x-text="'(' + docs.length + ')'"></span>
                    </h5>
                    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
                        <template x-for="doc in docs" :key="doc.id">
                            <div @click="selectDocumentPreview(doc)" class="ds-card-interactive p-0 cursor-pointer flex flex-col overflow-hidden group">
                                <!-- Thumbnail -->
                                <div class="h-32 bg-slate-100 border-b border-slate-200/60 flex items-center justify-center relative overflow-hidden">
                                    <template x-if="doc.latest_file_id && isThumbnailFile(doc.latest_ext) && !doc._thumbFailed">
                                        <img :src="fileThumbnailUrl(doc.latest_file_id, doc.latest_ext)" class="w-full h-full object-cover" alt="" loading="lazy" x-on:error="onThumbError(doc)">
                                    </template>
                                    <template x-if="!doc.latest_file_id || !isThumbnailFile(doc.latest_ext) || doc._thumbFailed">
                                        <div class="flex flex-col items-center justify-center text-slate-400">
                                            <i class="fas text-3xl mb-2" :class="fileIconFor(doc.latest_ext)"></i>
                                            <span class="text-[10px] uppercase tracking-wider font-medium" x-text="(doc.latest_ext || '—').toUpperCase()"></span>
                                        </div>
                                    </template>
                                    <div class="absolute top-2 right-2">
                                        <span class="px-1.5 py-0.5 rounded text-[10px] font-medium" :class="doc.status === 'Released' ? 'bg-data-5-soft text-[#859900] border border-[#859900]/20' : 'bg-slate-100 text-slate-600 border border-slate-200'" x-text="doc.status"></span>
                                    </div>
                                </div>
                                <!-- Info -->
                                <div class="p-4 flex-1 flex flex-col">
                                    <div class="flex items-start justify-between gap-2">
                                        <div class="min-w-0">
                                            <p class="font-mono text-sm text-[#268BD2] font-medium truncate" x-text="doc.number"></p>
                                            <p class="text-xs text-slate-600 mt-0.5 line-clamp-2" x-text="doc.title"></p>
                                        </div>
                                    </div>
                                    <div class="mt-auto pt-3 flex items-center justify-between text-xs text-slate-500">
                                        <span>Rev <span x-text="doc.latest_rev || 'A'"></span> · <span x-text="doc.rev_count"></span> rev(s)</span>
                                        <div class="flex items-center gap-2">
                                            <a x-show="doc.latest_file_id" @click.stop :href="fileDownloadUrl(doc.latest_file_id)" class="p-1.5 text-slate-400 hover:text-[#268BD2] transition-colors rounded hover:bg-slate-100" title="Download" aria-label="Download drawing">
                                                <i class="fas fa-download"></i>
                                            </a>
                                            <button @click.stop="openDrawingDrawer(doc)" class="p-1.5 text-slate-400 hover:text-[#CB4B16] transition-colors rounded hover:bg-slate-100" title="Related files" aria-label="Related files">
                                                <i class="fas fa-paperclip"></i>
                                            </button>
                                            <button @click.stop="deleteDocument(doc)" class="p-1.5 text-slate-400 hover:text-[#DC322F] transition-colors rounded hover:bg-red-50" title="Delete" aria-label="Delete document">
                                                <i class="fas fa-trash"></i>
                                            </button>
                                            <span class="text-xs px-1.5 py-0.5 rounded bg-slate-100 text-slate-500" x-text="doc.latest_ext || '—'"></span>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </template>
                    </div>
                </div>
            </template>
            <template x-if="Object.keys(partDetailGrouped).length === 0">
                <div class="text-center py-12 text-slate-400">
                    <i class="fas fa-file-alt text-4xl mb-3"></i>
                    <p>No drawings uploaded yet for this part</p>
                </div>
            </template>
        </div>
    </template>

    <!-- Customer List Table (default view) -->
    <template x-if="!custSelected && !partProject">
        <div class="flex-1 overflow-auto">
            <div class="flex justify-end items-center mb-4">
                <button @click="custEditId = null; custForm = {name:'', address:''}; custFormError=''; showCustModal = true"
                    class="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-[#268BD2] text-white text-[13px] font-medium hover:bg-[#1F7AB8] transition-colors">
                    <i class="fas fa-plus text-[11px]"></i> New Customer
                </button>
            </div>
            <div class="ds-card overflow-hidden">
                <table class="w-full text-sm text-left">
                    <thead class="text-[10px] text-slate-500 uppercase tracking-wider bg-slate-50/50 border-b border-slate-200/60">
                        <tr>
                            <th class="px-5 py-2.5 font-semibold">Customer Name</th>
                            <th class="px-5 py-2.5 font-semibold">Address</th>
                            <th class="px-5 py-2.5 font-semibold">Projects</th>
                            <th class="px-5 py-2.5 font-semibold">Actions</th>
                        </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100">
                        <template x-for="c in custList.filter(cx => !custSearch || cx.name.toLowerCase().includes(custSearch.toLowerCase()))" :key="c.id">
                            <tr class="hover:bg-slate-50/70 transition-colors group">
                                <td class="px-5 py-3 cursor-pointer" @click="selectCustomer(c)">
                                    <div class="flex items-center gap-3">
                                        <div class="w-9 h-9 rounded-lg bg-gradient-to-br from-data-1-soft to-data-3-soft flex items-center justify-center flex-shrink-0">
                                            <i class="fas fa-building text-[#268BD2] text-sm"></i>
                                        </div>
                                        <span class="font-medium text-[13px] text-slate-800 group-hover:text-[#268BD2] transition-colors" x-text="c.name"></span>
                                    </div>
                                </td>
                                <td class="px-5 py-3 text-slate-600 text-[13px] max-w-[200px] truncate" x-text="c.address || '—'"></td>
                                <td class="px-5 py-3">
                                    <span class="inline-flex items-center justify-center w-7 h-7 rounded-full bg-data-1-soft text-[#268BD2] text-xs font-bold tabular-nums" x-text="c.project_count"></span>
                                </td>
                                <td class="px-5 py-3 flex gap-2">
                                    <button @click="custEditId=c.id; custForm={name:c.name, address:c.address}; custFormError=''; showCustModal=true" class="text-slate-400 hover:text-[#CB4B16] transition-colors" title="Edit"><i class="fas fa-edit text-xs"></i></button>
                                    <button @click="deleteCustomer(c.id)" class="text-slate-400 hover:text-[#DC322F] transition-colors" title="Delete"><i class="fas fa-trash text-xs"></i></button>
                                </td>
                            </tr>
                        </template>
                        <template x-if="custList.length === 0 && !custLoading">
                            <tr><td colspan="4" class="px-5 py-12 text-center text-slate-400">
                                <i class="fas fa-building text-2xl mb-2 block opacity-40"></i>
                                <p class="text-[13px]">No customers yet</p>
                                <p class="text-[11px] text-slate-300 mt-0.5">Click "New Customer" to add one</p>
                            </td></tr>
                        </template>
                    </tbody>
                </table>
            </div>
        </div>
    </template>

    <!-- Customer Modal (Create / Edit) -->
    <div x-show="showCustModal" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm" style="display:none;" @click.self="showCustModal=false">
        <div class="bg-white rounded-xl shadow-2xl w-full max-w-lg p-6 border border-slate-200/60">
            <h3 class="text-lg font-bold text-slate-900 mb-5" x-text="custEditId ? 'Edit Customer' : 'New Customer'"></h3>
            <div class="space-y-3">
                <div><label class="block text-xs font-medium text-slate-600 mb-1">Company Name *</label><input type="text" x-model="custForm.name" class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm"></div>
                <div><label class="block text-xs font-medium text-slate-600 mb-1">Address</label><textarea x-model="custForm.address" rows="2" class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm"></textarea></div>
            </div>
            <p x-show="custFormError" class="text-[#DC322F] text-xs mt-2" x-text="custFormError"></p>
            <div class="mt-5 flex justify-end gap-3">
                <button @click="showCustModal=false" class="px-4 py-2 text-sm text-slate-600 hover:text-slate-800 transition-colors">Cancel</button>
                <button @click="saveCustomer()" :disabled="custFormSaving" class="px-5 py-2 bg-[#268BD2] text-white rounded-md text-sm font-medium hover:bg-[#268BD2] disabled:opacity-50 transition-colors">
                    <span x-text="custFormSaving ? 'Saving...' : (custEditId ? 'Update' : 'Create')"></span>
                </button>
            </div>
        </div>
    </div>

    <!-- Part Modal (Create / Edit) -->
    <div x-show="showPartModal" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm" style="display:none;" @click.self="showPartModal=false">
        <div class="bg-white rounded-xl shadow-2xl w-full max-w-lg p-6 border border-slate-200/60">
            <h3 class="text-lg font-bold text-slate-900 mb-5" x-text="partEditId ? 'Edit Part' : 'Register New Part'"></h3>
            <div class="space-y-3">
                <div class="grid grid-cols-2 gap-3">
                    <div><label class="block text-xs font-medium text-slate-600 mb-1">Part Number *</label><input type="text" x-model="partForm.part_number" :disabled="!!partEditId" class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm disabled:bg-slate-100"></div>
                    <div><label class="block text-xs font-medium text-slate-600 mb-1">Part Name *</label><input type="text" x-model="partForm.part_name" class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm"></div>
                </div>
                <div><label class="block text-xs font-medium text-slate-600 mb-1">Notes</label><textarea x-model="partForm.notes" rows="2" class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm"></textarea></div>
            </div>
            <p x-show="partFormError" class="text-[#DC322F] text-xs mt-2" x-text="partFormError"></p>
            <div class="mt-5 flex justify-end gap-3">
                <button @click="showPartModal=false" class="px-4 py-2 text-sm text-slate-600 hover:text-slate-800 transition-colors">Cancel</button>
                <button @click="savePart()" :disabled="partFormSaving" class="px-5 py-2 bg-[#268BD2] text-white rounded-md text-sm font-medium hover:bg-[#268BD2] disabled:opacity-50 transition-colors">
                    <span x-text="partFormSaving ? 'Saving...' : (partEditId ? 'Update' : 'Create')"></span>
                </button>
            </div>
        </div>
    </div>

    <!-- Drawing Detail Drawer with Related Files -->
    <div x-show="showDrawingDrawer" class="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-sm" style="display:none;" @click.self="showDrawingDrawer=false">
        <div class="bg-white w-full max-w-2xl h-full overflow-auto shadow-2xl flex flex-col">
            <div class="flex items-center justify-between px-6 py-4 border-b border-slate-200/60 sticky top-0 bg-white z-10">
                <div class="flex items-center gap-3">
                    <button @click="showDrawingDrawer=false" class="text-slate-400 hover:text-slate-700"><i class="fas fa-arrow-left"></i></button>
                    <div>
                        <h3 class="text-[15px] font-bold text-slate-900" x-text="drawerDoc?.number || 'Drawing'"></h3>
                        <p class="text-xs text-slate-500" x-text="drawerDoc?.title || ''"></p>
                    </div>
                </div>
                <div class="flex items-center gap-2">
                    <template x-if="drawerDoc && drawerDoc.latest_file_id">
                        <a :href="fileDownloadUrl(drawerDoc.latest_file_id)" class="px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 text-xs font-medium hover:bg-slate-200 flex items-center gap-1.5">
                            <i class="fas fa-download text-[10px]"></i> Download
                        </a>
                    </template>
                </div>
            </div>
            <div class="flex-1 overflow-auto px-6 py-5" x-show="drawerDoc">
                <div class="ds-card p-4 mb-5 grid grid-cols-2 md:grid-cols-4 gap-4">
                    <div><p class="text-[10px] text-slate-400 uppercase font-medium">Status</p><p class="text-[13px] mt-0.5"><span class="px-2 py-0.5 rounded text-[11px]" :class="drawerDoc?.status==='Released'?'bg-data-5-soft text-[#859900]':'bg-slate-100 text-slate-600'" x-text="drawerDoc?.status||'—'"></span></p></div>
                    <div><p class="text-[10px] text-slate-400 uppercase font-medium">Revision</p><p class="text-[13px] text-slate-800 mt-0.5" x-text="drawerDoc?.latest_rev||'A'"></p></div>
                    <div><p class="text-[10px] text-slate-400 uppercase font-medium">File Type</p><p class="text-[13px] text-slate-800 mt-0.5 uppercase" x-text="(drawerDoc?.latest_ext||'—').toUpperCase()"></p></div>
                    <div><p class="text-[10px] text-slate-400 uppercase font-medium">Revisions</p><p class="text-[13px] text-slate-800 mt-0.5" x-text="drawerDoc?.rev_count||0"></p></div>
                </div>
                <div class="mb-4 flex items-center justify-between">
                    <h4 class="font-semibold text-slate-700 text-[13px] flex items-center gap-2"><i class="fas fa-paperclip text-slate-400 text-xs"></i> Related Files (<span x-text="drawerAttachments.length"></span>)</h4>
                    <button @click="showAttachmentUpload=true" class="flex items-center gap-1.5 px-3 py-1.5 bg-[#268BD2] text-white rounded-lg text-xs font-medium hover:bg-[#1F7AB8]"><i class="fas fa-plus text-[10px]"></i> Add File</button>
                </div>
                <div x-show="showAttachmentUpload" class="ds-card p-4 mb-4" style="display:none;">
                    <div class="space-y-3">
                        <div><label class="block text-xs font-medium text-slate-600 mb-1">Category</label><select x-model="attachmentForm.category" class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm"><option value="quotation">Quotation</option><option value="inspection_report">Inspection Report</option><option value="work_instruction">Work Instruction</option><option value="photo">Photo</option><option value="video">Video</option><option value="cad_reference">CAD Reference</option><option value="other">Other</option></select></div>
                        <div><label class="block text-xs font-medium text-slate-600 mb-1">Description</label><input type="text" x-model="attachmentForm.description" placeholder="Brief description..." class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm"></div>
                        <div><label class="block text-xs font-medium text-slate-600 mb-1">File *</label><input type="file" @change="attachmentForm.file=$event.target.files[0]" class="block w-full text-sm text-slate-500 file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border-0 file:text-xs file:font-medium file:bg-[#268BD2] file:text-white hover:file:bg-[#1F7AB8]"></div>
                        <div class="flex justify-end gap-2"><button @click="showAttachmentUpload=false;attachmentForm={category:'other',description:'',file:null}" class="px-3 py-1.5 text-xs text-slate-600">Cancel</button><button @click="uploadAttachment()" :disabled="!attachmentForm.file||attachmentUploading" class="px-4 py-1.5 bg-[#268BD2] text-white rounded-md text-xs font-medium disabled:opacity-50"><span x-text="attachmentUploading?'Uploading...':'Upload'"></span></button></div>
                    </div>
                </div>
                <div class="space-y-2">
                    <template x-for="att in drawerAttachments" :key="att.id">
                        <div class="ds-card p-3 flex items-center gap-3 group">
                            <div class="w-10 h-10 rounded-lg bg-slate-100 flex items-center justify-center flex-shrink-0 border border-slate-200"><i class="fas text-slate-500" :class="fileIconFor(att.ext)"></i></div>
                            <div class="flex-1 min-w-0">
                                <span class="text-[10px] font-medium px-1.5 py-0.5 rounded bg-slate-100 text-slate-500" x-text="att.category.replace(/_/g,' ')"></span>
                                <p class="text-[13px] text-slate-700 mt-0.5 truncate" x-text="att.description||att.filename"></p>
                                <p class="text-[10px] text-slate-400" x-text="formatFileSize(att.size)"></p>
                            </div>
                            <div class="flex items-center gap-1 flex-shrink-0">
                                <a :href="fileDownloadUrl(att.file_blob_id)" class="p-2 text-slate-400 hover:text-[#268BD2] rounded hover:bg-slate-100"><i class="fas fa-download text-xs"></i></a>
                                <button @click="deleteAttachment(att)" class="p-2 text-slate-400 hover:text-[#DC322F] rounded hover:bg-red-50"><i class="fas fa-trash text-xs"></i></button>
                            </div>
                        </div>
                    </template>
                    <template x-if="drawerAttachments.length===0&&!showAttachmentUpload">
                        <div class="py-8 text-center text-slate-400"><i class="fas fa-paperclip text-3xl mb-2 block opacity-40"></i><p class="text-[13px]">No related files yet</p><p class="text-[11px] text-slate-300 mt-0.5">Click "Add File" to attach quotes, reports, photos, etc.</p></div>
                    </template>
                </div>
            </div>
        </div>
    </div>

</div>
