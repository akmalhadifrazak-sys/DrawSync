<!-- MODULE G: Project Tracker -->
<div x-show="currentModule === 'projects'" class="h-full absolute inset-0 flex overflow-hidden" style="display: none;"
     x-init="$watch('currentModule', val => { if(val === 'projects' && !projLoaded) loadProjects() })">
    <!-- Main kanban/list area -->
    <div class="flex-1 flex flex-col h-full min-w-0">
        <!-- Header -->
        <div class="px-6 py-4 border-b border-slate-200/60 bg-white flex flex-col md:flex-row md:items-center justify-between gap-3 flex-shrink-0">
            <div>
                <h2 class="text-xl font-bold text-slate-900 tracking-tight">Project Tracker</h2>
                <p class="text-[13px] text-slate-500 mt-0.5" x-text="projList.length + ' active projects'">0 active projects</p>
            </div>
            <div class="flex items-center gap-2">
                <button @click="openNewProjectModal()"
                    class="flex items-center gap-2 px-3.5 py-2 rounded-lg bg-[#268BD2] text-white text-[13px] font-medium hover:bg-[#1F7AB8] transition-colors">
                    <i class="fas fa-plus text-[11px]"></i> New Project
                </button>
                <div class="flex bg-slate-100 rounded-lg p-1">
                    <button @click="projViewMode = 'kanban'" :class="projViewMode === 'kanban' ? 'bg-white shadow-sm text-[#268BD2]' : 'text-slate-600 hover:text-slate-800'" class="px-3 py-1.5 rounded-md text-[13px] font-medium transition">Kanban</button>
                    <button @click="projViewMode = 'list'" :class="projViewMode === 'list' ? 'bg-white shadow-sm text-[#268BD2]' : 'text-slate-600 hover:text-slate-800'" class="px-3 py-1.5 rounded-md text-[13px] font-medium transition">List</button>
                </div>
            </div>
        </div>

        <!-- Loading skeleton -->
        <div x-show="projLoading" class="flex-1 overflow-auto p-6">
            <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
                <template x-for="i in 8" :key="i">
                    <div class="ds-card p-4 space-y-3">
                        <div class="flex justify-between">
                            <div class="h-3 bg-slate-200/60 rounded animate-pulse w-1/4"></div>
                            <div class="h-5 w-16 bg-slate-200/60 rounded-full animate-pulse"></div>
                        </div>
                        <div class="h-4 bg-slate-200/60 rounded animate-pulse w-2/3"></div>
                        <div class="h-3 bg-slate-200/60 rounded animate-pulse w-1/2"></div>
                        <div class="flex gap-2 pt-1">
                            <div class="h-6 w-20 bg-slate-200/60 rounded-lg animate-pulse"></div>
                            <div class="h-6 w-16 bg-slate-200/60 rounded-lg animate-pulse"></div>
                        </div>
                    </div>
                </template>
            </div>
        </div>
        <div x-show="projLoadError && !projLoading" class="p-4 mx-6 mt-4 bg-data-6-soft text-[#DC322F] rounded-md text-sm border border-[#DC322F]/20 flex-shrink-0">
            <i class="fas fa-exclamation-circle mr-2"></i><span x-text="projLoadError"></span>
        </div>

        <!-- Kanban View -->
        <div x-show="!projLoading && projViewMode === 'kanban'" class="flex-1 overflow-x-auto overflow-y-auto md:overflow-y-hidden p-4 md:p-6">
            <div class="flex flex-col md:flex-row gap-4 md:h-full md:min-w-max">
                <template x-for="stage in projAllStagesList" :key="stage">
                    <div class="w-full md:w-80 flex flex-col md:h-full bg-slate-50/50 rounded-lg border border-slate-200/60"
                         @dragover.prevent="projDragOverStage = stage"
                         @drop.prevent="projDropProject(stage)">
                        <!-- Stage header -->
                        <div class="px-4 py-3 border-b border-slate-200/60 flex items-center justify-between"
                             :class="projStageColorClass(stage)">
                            <div class="flex-1 min-w-0">
                                <template x-if="projEditingStage !== stage">
                                    <div class="flex items-center gap-2">
                                        <h3 class="font-semibold text-sm text-slate-800 truncate" x-text="stage"></h3>
                                        <button @click="startEditStage(stage)" class="text-slate-400 hover:text-[#268BD2] opacity-0 group-hover:opacity-100 transition-opacity">
                                            <i class="fas fa-pencil-alt text-xs"></i>
                                        </button>
                                    </div>
                                </template>
                                <template x-if="projEditingStage === stage">
                                    <div class="flex items-center gap-2">
                                        <input x-model="projEditingStageName" @keydown.enter="projRenameStage()" @keydown.escape="cancelEditStage()" type="text" class="ds-input flex-1 min-w-0 px-2 py-1 text-sm border border-slate-300 rounded">
                                        <button @click="projRenameStage()" class="text-[#859900] hover:text-[#859900]/80"><i class="fas fa-check text-xs"></i></button>
                                        <button @click="cancelEditStage()" class="text-[#DC322F] hover:text-[#DC322F]/80"><i class="fas fa-times text-xs"></i></button>
                                    </div>
                                </template>
                            </div>
                            <div class="flex items-center gap-2 ml-2">
                                <span class="text-xs font-semibold text-slate-600 bg-white/70 px-2 py-0.5 rounded-full" x-text="(projProjectsByStageMap[stage] || []).length"></span>
                                <button @click="projDeleteStage(stage)" class="text-slate-400 hover:text-[#DC322F]"><i class="fas fa-trash-alt text-xs"></i></button>
                            </div>
                        </div>
                        <!-- Cards -->
                        <div class="flex-1 overflow-y-auto p-3 space-y-3 max-h-[60vh] md:max-h-none">
                            <template x-for="proj in projProjectsByStageMap[stage] || []" :key="proj.id">
                                <div draggable="true"
                                     @dragstart="projDragStart($event, proj)"
                                     @dragend="projDragEnd()"
                                     @click="selectProject(proj)"
                                     class="group ds-card p-4 cursor-pointer hover:border-[#268BD2]/40 transition-all">
                                    <div class="flex items-start justify-between mb-2">
                                        <span class="font-mono text-xs text-[#268BD2] font-semibold" x-text="proj.code || '—'"></span>
                                        <span class="text-[10px] px-2 py-0.5 rounded-full border" :class="projStageBadgeClass(proj.status)" x-text="proj.status"></span>
                                    </div>
                                    <div class="flex items-start gap-3 mb-2">
                                        <template x-if="proj.image_file_id">
                                            <div class="w-12 h-12 flex-shrink-0 bg-slate-100 rounded-lg border border-slate-200 overflow-hidden">
                                                <img :src="window.DRAWSYNC_API_URL + '/dms/file/' + proj.image_file_id" class="w-full h-full object-cover" alt="">
                                            </div>
                                        </template>
                                        <template x-if="!proj.image_file_id">
                                            <div class="w-12 h-12 flex-shrink-0 bg-slate-50 rounded-lg border border-slate-200 flex items-center justify-center text-slate-300">
                                                <i class="fas fa-image text-sm"></i>
                                            </div>
                                        </template>
                                        <div class="flex-1 min-w-0">
                                            <h4 class="font-semibold text-[13px] text-slate-900 mb-1 line-clamp-2" x-text="proj.name"></h4>
                                            <p class="text-[11px] text-slate-500" x-text="proj.customer || 'No customer'"></p>
                                            <button x-show="!proj.customer_id"
                                                @click.stop="openEditProjectModal(proj); $nextTick(() => { loadCustomers(); })"
                                                class="mt-1 text-[9px] px-2 py-0.5 bg-[#268BD2]/10 text-[#268BD2] rounded-full font-medium hover:bg-[#268BD2] hover:text-white transition-colors">
                                                <i class="fas fa-user-plus mr-0.5 text-[8px]"></i>Assign Customer
                                            </button>
                                        </div>
                                    </div>
                                    <div class="flex items-center justify-between text-[11px] text-slate-500 pt-2 border-t border-slate-100">
                                        <span :class="projDeliveryUrgency(proj.delivery_date)"><i class="far fa-calendar-alt mr-1 text-[10px]"></i><span x-text="projFormatDate(proj.delivery_date) || 'No date'"></span></span>
                                        <span x-show="proj.quotation_number" class="font-mono" x-text="proj.quotation_number"></span>
                                    </div>
                                </div>
                            </template>
                        </div>
                    </div>
                </template>

                <!-- Add stage column -->
                <div class="w-72 flex flex-col h-full border-2 border-dashed border-slate-300 rounded-lg p-4 hover:border-[#268BD2]/40 transition-colors">
                    <template x-if="!projShowAddStage">
                        <button @click="projShowAddStage = true; projNewStageName = ''" class="h-full flex flex-col items-center justify-center gap-2 text-slate-500 hover:text-[#268BD2] hover:border-[#268BD2] transition rounded-md">
                            <i class="fas fa-plus text-lg"></i>
                            <span class="text-sm font-medium">Add Stage</span>
                        </button>
                    </template>
                    <template x-if="projShowAddStage">
                        <div class="flex flex-col gap-2">
                            <input x-model="projNewStageName" @keydown.enter="projAddStage()" @keydown.escape="projShowAddStage = false" type="text" placeholder="Stage name" class="ds-input px-3 py-2 border border-slate-300 rounded-md text-sm">
                            <div class="flex gap-2">
                                <button @click="projAddStage()" class="flex-1 px-3 py-1.5 bg-[#268BD2] text-white rounded-md text-sm font-medium hover:bg-[#268BD2]">Add</button>
                                <button @click="projShowAddStage = false" class="px-3 py-1.5 bg-white border border-slate-300 text-slate-700 rounded-md text-sm font-medium hover:bg-slate-50">Cancel</button>
                            </div>
                        </div>
                    </template>
                </div>
            </div>
        </div>

        <!-- List View -->
        <div x-show="!projLoading && projViewMode === 'list'" class="flex-1 overflow-auto p-6">
            <div class="ds-card overflow-hidden">
                <table class="w-full text-sm text-left">
                    <thead class="text-[10px] text-slate-500 uppercase tracking-wider bg-slate-50/50 border-b border-slate-200/60">
                        <tr>
                            <th class="px-6 py-2.5 font-semibold">Image</th>
                            <th class="px-6 py-2.5 font-semibold">Code</th>
                            <th class="px-6 py-2.5 font-semibold">Product Name</th>
                            <th class="px-6 py-2.5 font-semibold">Customer</th>
                            <th class="px-6 py-2.5 font-semibold">Status</th>
                            <th class="px-6 py-2.5 font-semibold">Delivery Date</th>
                            <th class="px-6 py-2.5 font-semibold text-right">Actions</th>
                        </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100">
                        <template x-for="proj in projSortedList" :key="proj.id">
                            <tr class="hover:bg-slate-50/70 transition-colors cursor-pointer group" @click="selectProject(proj)">
                                <td class="px-6 py-3">
                                    <template x-if="proj.image_file_id">
                                        <div class="w-10 h-10 bg-slate-100 rounded-lg border border-slate-200 overflow-hidden">
                                            <img :src="window.DRAWSYNC_API_URL + '/dms/file/' + proj.image_file_id" class="w-full h-full object-cover" alt="">
                                        </div>
                                    </template>
                                    <template x-if="!proj.image_file_id">
                                        <div class="w-10 h-10 bg-slate-50 rounded-lg border border-slate-200 flex items-center justify-center text-slate-300">
                                            <i class="fas fa-image text-xs"></i>
                                        </div>
                                    </template>
                                </td>
                                <td class="px-6 py-3 font-mono text-[#268BD2] font-medium text-[13px]" x-text="proj.code || '—'"></td>
                                <td class="px-6 py-3 text-slate-900 font-medium text-[13px]" x-text="proj.name"></td>
                                <td class="px-6 py-3 text-slate-600 text-[13px]">
                                    <span x-text="proj.customer || '—'"></span>
                                    <button x-show="!proj.customer_id"
                                        @click.stop="openEditProjectModal(proj); $nextTick(() => { loadCustomers(); })"
                                        class="ml-1 text-[10px] px-2 py-0.5 bg-[#268BD2]/10 text-[#268BD2] rounded-full font-medium hover:bg-[#268BD2] hover:text-white transition-colors">
                                        <i class="fas fa-user-plus mr-0.5 text-[8px]"></i>Assign
                                    </button>
                                </td>
                                <td class="px-6 py-3">
                                    <span class="text-[10px] px-2 py-0.5 rounded-full border" :class="projStageBadgeClass(proj.status)" x-text="proj.status"></span>
                                </td>
                                <td class="px-6 py-3 text-[13px]" :class="projDeliveryUrgency(proj.delivery_date)" x-text="projFormatDate(proj.delivery_date) || '—'"></td>
                                <td class="px-6 py-3 text-right">
                                    <button @click.stop="openEditProjectModal(proj)" class="text-slate-400 hover:text-[#268BD2] transition-colors mr-2"><i class="fas fa-pencil-alt text-xs"></i></button>
                                    <button @click.stop="deleteProject(proj.id)" class="text-slate-400 hover:text-[#DC322F] transition-colors"><i class="fas fa-trash-alt text-xs"></i></button>
                                </td>
                            </tr>
                        </template>
                    </tbody>
                </table>
            </div>
        </div>
    </div>

    <!-- Project Detail Slide-in -->
    <div x-show="projSelected" x-transition:enter="transition ease-out duration-300" x-transition:enter-start="translate-x-full" x-transition:enter-end="translate-x-0" x-transition:leave="transition ease-in duration-200" x-transition:leave-start="translate-x-0" x-transition:leave-end="translate-x-full"
         class="w-[420px] border-l border-slate-200/60 bg-white h-full flex flex-col z-10 flex-shrink-0">
        <template x-if="projSelectedDetail">
            <div class="flex flex-col h-full">
                <div class="px-6 py-4 border-b border-slate-200/60 flex items-center justify-between">
                    <h3 class="font-bold text-slate-900 truncate text-[15px]" x-text="projSelectedDetail.name"></h3>
                    <button @click="projSelected = false; projSelectedDetail = null" class="text-slate-400 hover:text-slate-600 transition-colors" aria-label="Close detail panel"><i class="fas fa-times text-lg"></i></button>
                </div>
                <div class="flex-1 overflow-auto p-6 space-y-5">
                    <template x-if="projSelectedDetail.image_file_id">
                        <div class="w-full h-48 bg-slate-50 rounded-lg border border-slate-200 overflow-hidden flex items-center justify-center">
                            <img :src="window.DRAWSYNC_API_URL + '/dms/file/' + projSelectedDetail.image_file_id" class="w-full h-full object-contain" alt="Product image">
                        </div>
                    </template>
                    <div class="grid grid-cols-2 gap-4">
                        <div>
                            <p class="text-[10px] text-slate-400 uppercase tracking-wider mb-1">Code</p>
                            <p class="font-mono text-[13px] font-semibold text-slate-900" x-text="projSelectedDetail.code || '—'"></p>
                        </div>
                        <div>
                            <p class="text-[10px] text-slate-400 uppercase tracking-wider mb-1">Quotation</p>
                            <p class="text-[13px] text-slate-900" x-text="projSelectedDetail.quotation_number || '—'"></p>
                        </div>
                        <div>
                            <p class="text-[10px] text-slate-400 uppercase tracking-wider mb-1">Customer</p>
                            <div class="flex items-center gap-2">
                                <p class="text-[13px] text-slate-900" x-text="projSelectedDetail.customer || '—'"></p>
                                <button x-show="!projSelectedDetail.customer_id"
                                    @click="openEditProjectModal(projSelectedDetail); $nextTick(() => { loadCustomers(); })"
                                    class="text-[10px] px-2 py-0.5 bg-[#268BD2] text-white rounded-full font-medium hover:bg-[#1F7AB8] transition-colors whitespace-nowrap">
                                    <i class="fas fa-user-plus mr-1 text-[8px]"></i>Assign
                                </button>
                            </div>
                            <p x-show="!projSelectedDetail.customer_id" class="text-[10px] text-amber-600 mt-0.5">No customer assigned</p>
                        </div>
                        <div>
                            <p class="text-[10px] text-slate-400 uppercase tracking-wider mb-1">Delivery Date</p>
                            <p class="text-[13px]" :class="projDeliveryUrgency(projSelectedDetail.delivery_date)" x-text="projFormatDate(projSelectedDetail.delivery_date) || '—'"></p>
                        </div>
                    </div>
                    <div>
                        <p class="text-[10px] text-slate-400 uppercase tracking-wider mb-1.5">Current Stage</p>
                        <span class="text-[10px] px-2 py-0.5 rounded-full border" :class="projStageBadgeClass(projSelectedDetail.status)" x-text="projSelectedDetail.status"></span>
                    </div>
                    <div>
                        <p class="text-[10px] text-slate-400 uppercase tracking-wider mb-1.5">Move to Stage</p>
                        <div class="flex flex-wrap gap-2">
                            <template x-for="stage in projAllStagesList" :key="stage">
                                <button @click="projChangeStage(projSelectedDetail.id, stage)"
                                        :disabled="stage === projSelectedDetail.status"
                                        :class="stage === projSelectedDetail.status ? 'bg-slate-100 text-slate-400 cursor-not-allowed' : 'bg-white border border-slate-300 text-slate-700 hover:bg-slate-50 hover:border-[#268BD2] hover:text-[#268BD2]'"
                                        class="px-3 py-1.5 rounded-lg text-xs font-medium transition"
                                        x-text="stage"></button>
                            </template>
                        </div>
                    </div>
                    <div x-show="projSelectedDetail.description">
                        <p class="text-[10px] text-slate-400 uppercase tracking-wider mb-1">Description</p>
                        <p class="text-[13px] text-slate-700 leading-relaxed" x-text="projSelectedDetail.description"></p>
                    </div>
                </div>
                <div class="px-6 py-4 border-t border-slate-200/60 flex gap-2">
                    <button @click="openEditProjectModal(projSelectedDetail)" class="flex-1 px-4 py-2 bg-white border border-slate-300 text-slate-700 rounded-lg text-[13px] font-medium hover:bg-slate-50 transition-colors"><i class="fas fa-pencil-alt mr-2 text-xs"></i>Edit</button>
                    <button @click="deleteProject(projSelectedDetail.id)" class="px-4 py-2 bg-data-6-soft border border-[#DC322F]/20 text-[#DC322F] rounded-lg text-[13px] font-medium hover:bg-data-6-soft transition-colors"><i class="fas fa-trash-alt text-xs"></i></button>
                </div>
            </div>
        </template>
    </div>
</div>

<!-- Project Modal (moved outside main module div to be accessible globally) -->
<div x-show="showProjectModal" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm" x-cloak @click.self="showProjectModal = false">
        <div class="bg-white rounded-xl shadow-2xl w-full max-w-3xl max-h-[92vh] overflow-hidden flex flex-col border border-slate-200/60">
            <div class="px-6 py-4 border-b border-slate-200/60 flex items-center justify-between">
                <h3 class="font-bold text-slate-900" x-text="projEditId ? 'Edit Product / Project' : 'Register Product'"></h3>
                <button @click="showProjectModal = false" class="text-slate-400 hover:text-slate-600 transition-colors" aria-label="Close modal"><i class="fas fa-times text-lg"></i></button>
            </div>
            <div class="p-6 overflow-y-auto space-y-5">
                <div x-show="projFormError" class="p-3 bg-data-6-soft text-[#DC322F] rounded-md text-sm border border-[#DC322F]/20" x-text="projFormError"></div>

                <div class="grid grid-cols-2 gap-4">
                    <div>
                        <label class="block text-xs font-medium text-slate-600 mb-1">Project Code</label>
                        <input x-model="projForm.code" type="text" class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm focus:outline-none" placeholder="PRJ-001">
                    </div>
                    <div>
                        <label class="block text-xs font-medium text-slate-600 mb-1">Customer</label>
                        <!-- Customer selector with inline "add new" option -->
                        <div class="flex gap-2">
                            <select x-model="projForm.customer_id" @change="projForm.customer = (custList.find(c => c.id == projForm.customer_id) || {}).name || ''"
                                class="ds-input flex-1 px-3 py-2 border border-slate-300 rounded-md text-sm focus:outline-none cursor-pointer">
                                <option :value="null">— No customer assigned —</option>
                                <template x-for="c in custList" :key="c.id">
                                    <option :value="c.id" x-text="c.name"></option>
                                </template>
                            </select>
                            <button type="button" @click="projShowNewCustomer = !projShowNewCustomer"
                                class="px-3 py-2 bg-[#268BD2]/10 text-[#268BD2] border border-[#268BD2]/20 rounded-md text-sm font-medium hover:bg-[#268BD2] hover:text-white transition-colors whitespace-nowrap"
                                title="Add a new customer">
                                <i class="fas fa-plus text-xs"></i>
                            </button>
                        </div>
                        <!-- Inline new customer form -->
                        <div x-show="projShowNewCustomer" x-transition class="mt-2 p-3 bg-slate-50 rounded-lg border border-slate-200 space-y-2">
                            <div class="flex items-center gap-2">
                                <i class="fas fa-building text-[#268BD2] text-xs"></i>
                                <span class="text-xs font-semibold text-slate-700">New Customer</span>
                            </div>
                            <input type="text" x-model="projNewCustomerName" placeholder="Company name *"
                                class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm focus:outline-none"
                                @keydown.enter="projCreateCustomer()">
                            <input type="text" x-model="projNewCustomerAddress" placeholder="Address (optional)"
                                class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm focus:outline-none">
                            <div class="flex gap-2">
                                <button type="button" @click="projCreateCustomer()"
                                    class="flex-1 px-3 py-1.5 bg-[#268BD2] text-white rounded-md text-xs font-medium hover:bg-[#1F7AB8] transition-colors">
                                    <i class="fas fa-check mr-1 text-[10px]"></i>Create &amp; Assign
                                </button>
                                <button type="button" @click="projShowNewCustomer = false; projNewCustomerName = ''; projNewCustomerAddress = ''"
                                    class="px-3 py-1.5 bg-white border border-slate-300 text-slate-600 rounded-md text-xs font-medium hover:bg-slate-50 transition-colors">
                                    Cancel
                                </button>
                            </div>
                        </div>
                        <p x-show="!projForm.customer_id && !projShowNewCustomer" class="text-[10px] text-amber-600 mt-1"><i class="fas fa-exclamation-triangle mr-1"></i>No customer assigned — select one or click + to add new</p>
                    </div>
                </div>
                <div>
                    <label class="block text-xs font-medium text-slate-600 mb-1">Product Name</label>
                    <input x-model="projForm.name" type="text" class="ds-input w-full px-3 py-2 border border-slate-300 rounded-md text-sm focus:outline-none" placeholder="Product name">
                </div>

                <div>
                    <label class="block text-xs font-medium text-slate-600 mb-2">Thumbnail</label>
                    <div class="border-2 border-dashed border-slate-300 rounded-md p-6 text-center hover:bg-slate-50 transition-colors relative">
                        <input type="file" accept="image/*" @change="const f = $event.target.files[0]; if (f) { projImageFile = f; projImagePreview = URL.createObjectURL(f); }" class="absolute inset-0 w-full h-full opacity-0 cursor-pointer">
                        <template x-if="!projImagePreview && !projForm.image_file_id">
                            <div>
                                <i class="fas fa-image text-3xl text-slate-400 mb-2"></i>
                                <p class="text-sm text-slate-600">Click or drag a product image here</p>
                                <p class="text-xs text-slate-400 mt-1">PNG, JPG, WEBP, SVG, GIF</p>
                            </div>
                        </template>
                        <template x-if="projImagePreview || projForm.image_file_id">
                            <div class="flex items-center justify-center gap-3">
                                <img :src="projImagePreview || window.DRAWSYNC_API_URL + '/dms/file/' + projForm.image_file_id" class="h-24 w-24 object-contain border border-slate-200 rounded bg-white">
                                <div class="text-left">
                                    <p class="text-sm font-medium text-slate-700" x-text="projImageFile ? projImageFile.name : 'Existing thumbnail'">Existing thumbnail</p>
                                    <p class="text-xs text-slate-500 mt-1">Click to replace</p>
                                </div>
                            </div>
                        </template>
                    </div>
                </div>

            </div>
            <div class="px-6 py-4 border-t border-slate-200/60 flex justify-end gap-2">
                <button @click="showProjectModal = false" class="px-4 py-2 bg-white border border-slate-300 text-slate-700 rounded-md text-sm font-medium hover:bg-slate-50 transition-colors">Cancel</button>
                <button @click="saveProject()" :disabled="projFormSaving" class="px-4 py-2 bg-[#268BD2] text-white rounded-md text-sm font-medium hover:bg-[#268BD2] disabled:opacity-60 flex items-center gap-2 transition-colors">
                    <i class="fas fa-circle-notch fa-spin" x-show="projFormSaving"></i>
                    <span x-text="projFormSaving ? 'Saving...' : 'Save Project'"></span>
                </button>
            </div>
        </div>
    </div>
