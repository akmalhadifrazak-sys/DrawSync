<!-- MODULE A: Dashboard — CAD File Browser -->
<div x-show="currentModule === 'dashboard'" class="p-6 h-full absolute inset-0 overflow-auto"
     x-init="await loadDashCadFiles(); $watch('currentModule', async val => { if(val === 'dashboard') { await loadDashCadFiles(); } })">

    <!-- Header + Search -->
    <div class="flex items-center justify-between mb-6">
        <div>
            <h2 class="text-xl font-bold text-slate-900 tracking-tight">CAD Files Dashboard</h2>
            <p class="text-[13px] text-slate-500 mt-0.5">
                <span x-text="dashCadFiles.length"></span> CAD files across all projects
            </p>
        </div>
        <div class="flex items-center gap-3">
            <!-- Search -->
            <div class="relative">
                <i class="fas fa-search absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 text-xs"></i>
                <input type="text" x-model="dashSearch" placeholder="Search files..."
                       class="w-56 pl-9 pr-3 py-2 rounded-lg border border-slate-200 text-[13px] text-slate-700 bg-white focus:outline-none focus:border-[#268BD2] focus:ring-1 focus:ring-[#268BD2]/20 transition-colors">
            </div>
            <!-- File type filter -->
            <select x-model="dashFilterExt"
                    class="px-3 py-2 rounded-lg border border-slate-200 text-[13px] text-slate-700 bg-white focus:outline-none focus:border-[#268BD2] focus:ring-1 focus:ring-[#268BD2]/20 transition-colors">
                <option value="">All Types</option>
                <template x-for="ext in dashUniqueExts()" :key="ext">
                    <option :value="ext" x-text="ext.toUpperCase()"></option>
                </template>
            </select>
        </div>
    </div>

    <!-- Loading skeleton -->
    <div x-show="dashLoading" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        <template x-for="i in 8" :key="i">
            <div class="ds-card p-0 flex flex-col overflow-hidden">
                <div class="h-40 bg-slate-200/60 animate-pulse"></div>
                <div class="p-4 space-y-2.5">
                    <div class="h-3 bg-slate-200/60 rounded animate-pulse w-1/3"></div>
                    <div class="h-4 bg-slate-200/60 rounded animate-pulse w-2/3"></div>
                    <div class="flex gap-2 pt-1">
                        <div class="h-5 w-16 bg-slate-200/60 rounded-full animate-pulse"></div>
                        <div class="h-5 w-20 bg-slate-200/60 rounded-full animate-pulse"></div>
                    </div>
                </div>
            </div>
        </template>
    </div>

    <!-- CAD File Cards Grid -->
    <div x-show="!dashLoading" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        <template x-for="file in dashFilteredCadFiles()" :key="file.id">
            <div @click="dashOpenInViewer(file)"
                 class="ds-card-interactive p-0 flex flex-col overflow-hidden cursor-pointer group">
                <!-- Thumbnail -->
                <div class="h-40 bg-slate-100 border-b border-slate-200/60 flex items-center justify-center relative overflow-hidden">
                    <img :src="dashThumbnailUrl(file.file_id)" class="w-full h-full object-contain" alt=""
                         loading="lazy" @@error="$el.style.display='none'; $el.nextElementSibling.style.display='flex'">
                    <div class="absolute inset-0 flex flex-col items-center justify-center text-slate-400" style="display:none">
                        <i class="fas text-4xl mb-2" :class="dashFileIcon(file.ext)"></i>
                        <span class="text-[10px] uppercase tracking-wider font-medium" x-text="file.ext"></span>
                    </div>
                    <!-- File type badge -->
                    <div class="absolute top-2 left-2">
                        <span class="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-[#268BD2]/90 text-white"
                              x-text="file.ext"></span>
                    </div>
                    <!-- Status badge -->
                    <div class="absolute top-2 right-2">
                        <span class="px-1.5 py-0.5 rounded text-[10px] font-medium border"
                              :style="'background:' + dashStatusColor(file.status) + '15; color:' + dashStatusColor(file.status) + '; border-color:' + dashStatusColor(file.status) + '30'"
                              x-text="file.status || 'Draft'"></span>
                    </div>
                </div>
                <!-- Info -->
                <div class="p-4 flex-1 flex flex-col">
                    <p class="font-mono text-sm text-[#268BD2] font-medium truncate" x-text="file.number"></p>
                    <p class="text-sm text-slate-800 font-medium mt-0.5 line-clamp-1" x-text="file.title"></p>
                    <div class="mt-auto pt-3 flex items-center justify-between text-xs text-slate-500">
                        <span class="flex items-center gap-1 truncate">
                            <i class="fas fa-folder text-[10px]"></i>
                            <span class="truncate" x-text="file.project_code || '—'"></span>
                        </span>
                        <span x-text="dashFormatDate(file.created_at)"></span>
                    </div>
                </div>
            </div>
        </template>
    </div>

    <!-- Empty State -->
    <template x-if="!dashLoading && dashCadFiles.length === 0">
        <div class="py-16 text-center text-slate-400">
            <i class="fas fa-cube text-4xl mb-3"></i>
            <p class="text-[13px]">No CAD files found</p>
            <p class="text-[11px] text-slate-300 mt-0.5">Upload 3D CAD files to see them here</p>
        </div>
    </template>

    <!-- No Search Results -->
    <template x-if="!dashLoading && dashCadFiles.length > 0 && dashFilteredCadFiles().length === 0">
        <div class="py-16 text-center text-slate-400">
            <i class="fas fa-search text-3xl mb-3"></i>
            <p class="text-[13px]">No files match your search</p>
        </div>
    </template>
</div>
