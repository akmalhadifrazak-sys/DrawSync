<header class="h-16 glass border-b border-[#586E75]/15 flex items-center justify-between px-4 md:px-6 z-10 flex-shrink-0">
    <!-- Mobile menu toggle -->
    <button @click="sidebarOpen = !sidebarOpen" class="md:hidden p-2 text-[#657B83] hover:text-[#268BD2] rounded-lg transition-colors mr-2" aria-label="Toggle sidebar">
        <i class="fas fa-bars text-lg"></i>
    </button>
    <!-- Search -->
    <div class="flex-1 max-w-xl relative">
        <div class="relative group">
            <i class="fas fa-search absolute left-3.5 top-1/2 transform -translate-y-1/2 text-[#657B83] group-focus-within:text-[#268BD2] transition-colors text-sm"></i>
            <input type="text" x-model="globalSearchQuery"
                   @input.debounce.300ms="performGlobalSearch()"
                   @focus="globalSearchResults.length > 0 ? showGlobalSearchDropdown = true : null"
                   @click.away="showGlobalSearchDropdown = false"
                   placeholder="Search drawings, parts, projects..."
                   class="ds-input w-full bg-[#EEE8D5]/80 border border-transparent rounded-lg pl-10 pr-4 py-2 text-[13px] placeholder:text-[#657B83] transition-all">
        </div>
        <!-- Search Results Dropdown -->
        <div x-show="showGlobalSearchDropdown && globalSearchQuery" x-transition.opacity
             class="absolute top-full left-0 right-0 mt-2 bg-[#FDF6E3] rounded-xl shadow-xl border border-[#586E75]/20 max-h-96 overflow-y-auto z-50" style="display: none;">
            <template x-if="globalSearchLoading">
                <div class="p-4 text-center text-[#657B83] text-sm">
                    <i class="fas fa-spinner fa-spin mr-1"></i> Searching...
                </div>
            </template>
            <template x-if="!globalSearchLoading && globalSearchResults.length === 0">
                <div class="p-4 text-center text-[#657B83] text-sm">No results found.</div>
            </template>
            <template x-for="doc in globalSearchResults" :key="doc.id">
                <div @click="selectSearchResult(doc)"
                     class="px-4 py-3 cursor-pointer hover:bg-[#EEE8D5]/60 transition-colors border-b border-[#586E75]/[0.08] flex items-center gap-3">
                    <i class="fas fa-file-lines text-[#657B83]"></i>
                    <div class="flex-1 min-w-0">
                        <p class="font-mono text-sm font-semibold text-[#586E75] truncate" x-text="doc.number"></p>
                        <p class="text-xs text-[#657B83] truncate" x-text="doc.title"></p>
                    </div>
                    <span class="text-[10px] font-bold px-2 py-0.5 rounded-md uppercase tracking-wider"
                        :class="doc.status === 'Released' ? 'bg-data-5-soft text-[#859900]' : 'bg-[#EEE8D5] text-[#657B83]'"
                        x-text="doc.status"></span>
                </div>
            </template>
        </div>
    </div>

    <!-- Right Actions -->
    <div class="flex items-center gap-2 md:gap-3 pl-2 md:pl-4">
        <!-- Status (hidden on small screens) -->
        <div class="hidden lg:flex items-center gap-2 px-3 py-1.5 rounded-md bg-data-5-soft border border-[#859900]/20 text-xs font-medium text-[#859900]">
            <span class="w-1.5 h-1.5 rounded-full bg-[#859900]" style="box-shadow: 0 0 8px rgba(133,153,0,0.5);"></span>
            Engine Online
        </div>

        <!-- Notifications -->
        <button class="relative p-2 text-[#657B83] hover:text-[#657B83] hover:bg-[#EEE8D5] rounded-lg transition-colors" aria-label="Notifications">
            <i class="far fa-bell text-lg"></i>
            <span class="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-[#DC322F] border border-[#FDF6E3]"></span>
        </button>
    </div>
</header>
