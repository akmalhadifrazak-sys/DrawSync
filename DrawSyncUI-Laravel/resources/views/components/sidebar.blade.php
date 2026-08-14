<aside class="flex flex-col flex-shrink-0 text-[#073642] z-30 transition-all duration-300 overflow-hidden
       md:relative md:translate-x-0
       fixed inset-y-0 left-0"
        :class="sidebarOpen ? 'w-56 translate-x-0' : 'w-16 -translate-x-full md:translate-x-0'"
        style="background: linear-gradient(180deg, #EEE8D5 0%, #FDF6E3 60%, #EEE8D5 100%);">
    <!-- Logo Area -->
    <div @click="sidebarOpen = !sidebarOpen"
         class="h-16 flex items-center border-b border-[#586E75]/[0.10] cursor-pointer hover:bg-[#FDF6E3]/[0.50] transition-colors"
         :class="sidebarOpen ? 'pl-5 pr-4 justify-between' : 'px-0 justify-center'"
         :title="sidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'">
        <div class="flex items-center overflow-hidden whitespace-nowrap">
            <div class="flex items-center justify-center w-9 h-9 rounded-lg flex-shrink-0 transition-all"
                 style="background: linear-gradient(135deg, rgba(38,139,210,0.15), rgba(108,113,196,0.12)); border: 1px solid rgba(38,139,210,0.25);">
                <i class="fas fa-cube text-[#268BD2] text-base" :class="sidebarOpen ? 'mr-0' : ''"></i>
            </div>
            <div x-show="sidebarOpen" class="ml-2.5 flex flex-col">
                <h1 class="text-[#073642] font-bold text-[15px] tracking-tight leading-none">DrawSync</h1>
                <span class="text-[9px] text-[#586E75] uppercase tracking-[0.15em] mt-0.5">Engineering Portal</span>
            </div>
        </div>
        <i x-show="sidebarOpen" class="fas fa-chevron-left text-[#586E75] text-[10px] hover:text-[#073642] transition-colors"></i>
    </div>

    <!-- Navigation Links -->
    <nav class="flex-1 py-3 overflow-y-auto px-2.5">
        <!-- Section: Workspace -->
        <div x-show="sidebarOpen" class="text-[9px] font-bold uppercase tracking-[0.15em] text-[#586E75] px-2 pt-3 pb-1.5">Workspace</div>
        <template x-for="item in navItems.slice(0, 3)" :key="item.id">
            <button @click="navigateTo(item.id)"
                    class="nav-item w-full flex items-center py-2.5 rounded-lg text-[13px] font-medium"
                    :class="currentModule === item.id ? 'active' : ''"
                    :title="item.name">
                <i :class="[item.icon, 'w-5', 'text-center', sidebarOpen ? 'mr-3' : 'mx-auto', currentModule === item.id ? 'text-[#268BD2]' : 'text-[#586E75]']"></i>
                <span x-show="sidebarOpen" x-text="item.name"></span>
            </button>
        </template>

        <!-- Section: Tools -->
        <div x-show="sidebarOpen" class="text-[9px] font-bold uppercase tracking-[0.15em] text-[#586E75] px-2 pt-5 pb-1.5">Tools</div>

        <!-- CAD Forge -->
        <button @click="navigateTo('cadforge')"
                class="nav-item w-full flex items-center py-2.5 rounded-lg text-[13px] font-medium"
                :class="currentModule === 'cadforge' ? 'active' : ''"
                title="CAD Forge (AI)">
            <i :class="['fas fa-robot', 'w-5', 'text-center', sidebarOpen ? 'mr-3' : 'mx-auto', currentModule === 'cadforge' ? 'text-[#268BD2]' : 'text-[#586E75]']"></i>
            <span x-show="sidebarOpen">CAD Forge (AI)</span>
        </button>

        <!-- CAD Viewer -->
        <button @click="navigateTo('cadviewer')"
                class="nav-item w-full flex items-center py-2.5 rounded-lg text-[13px] font-medium"
                :class="currentModule === 'cadviewer' ? 'active' : ''"
                title="CAD Viewer">
            <i :class="['fas fa-cubes', 'w-5', 'text-center', sidebarOpen ? 'mr-3' : 'mx-auto', currentModule === 'cadviewer' ? 'text-[#268BD2]' : 'text-[#586E75]']"></i>
            <span x-show="sidebarOpen">CAD Viewer</span>
        </button>
    </nav>

    <!-- Sidebar Footer -->
    <div class="px-3 py-3 border-t border-[#586E75]/[0.10]">
        <div class="flex items-center" :class="sidebarOpen ? 'gap-3' : 'justify-center'">
            <div class="w-9 h-9 rounded-full flex items-center justify-center text-[#FDF6E3] font-bold text-xs flex-shrink-0 transition-transform hover:scale-105"
                 style="background: linear-gradient(135deg, #268BD2, #1F7AB8); box-shadow: 0 2px 12px -2px rgba(38,139,210,0.35);">
                AK
            </div>
            <div x-show="sidebarOpen" class="flex flex-col text-left overflow-hidden">
                <span class="text-[13px] font-semibold text-[#073642] leading-tight">Akmal</span>
                <span class="text-[10px] text-[#586E75] uppercase tracking-wider">Lead Engineer</span>
            </div>
        </div>
    </div>
</aside>
