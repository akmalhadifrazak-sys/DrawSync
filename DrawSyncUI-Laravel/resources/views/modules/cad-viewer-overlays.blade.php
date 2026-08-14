<!-- CAD Viewer Overlays — shown only when a file is loaded -->
<template x-if="cvStlUrl">
<div class="absolute inset-0 pointer-events-none z-20">

    {{-- ═══════════════════════════════════════════════════════
         LEFT: Vertical icon toolbar + Model Tree panel
    ═══════════════════════════════════════════════════════ --}}

    <!-- Vertical icon toolbar (far left) -->
    <div class="absolute top-3 left-3 flex flex-col gap-1.5 pointer-events-auto">

        <!-- Model Tree -->
        <button @click="cvPanelModelTree = !cvPanelModelTree; cvPanelView=false; cvPanelMeasure=false; cvPanelClip=false; cvPanelExplode=false"
            title="Model Tree"
            class="w-9 h-9 rounded-xl flex items-center justify-center shadow-md border transition-colors"
            :class="cvPanelModelTree ? 'bg-[#268BD2] text-white border-[#268BD2]' : 'bg-white/95 text-slate-600 border-slate-200 hover:border-[#268BD2] hover:text-[#268BD2]'">
            <i class="fas fa-sitemap text-sm"></i>
        </button>

        <!-- View Menu -->
        <button @click="cvPanelView = !cvPanelView; cvPanelModelTree=false; cvPanelMeasure=false; cvPanelClip=false; cvPanelExplode=false"
            title="View"
            class="w-9 h-9 rounded-xl flex items-center justify-center shadow-md border transition-colors"
            :class="cvPanelView ? 'bg-[#268BD2] text-white border-[#268BD2]' : 'bg-white/95 text-slate-600 border-slate-200 hover:border-[#268BD2] hover:text-[#268BD2]'">
            <i class="fas fa-eye text-sm"></i>
        </button>

        <!-- Measure -->
        <button @click="cvPanelMeasure = !cvPanelMeasure; cvPanelModelTree=false; cvPanelView=false; cvPanelClip=false; cvPanelExplode=false"
            title="Measure"
            class="w-9 h-9 rounded-xl flex items-center justify-center shadow-md border transition-colors"
            :class="cvPanelMeasure ? 'bg-[#268BD2] text-white border-[#268BD2]' : 'bg-white/95 text-slate-600 border-slate-200 hover:border-[#268BD2] hover:text-[#268BD2]'">
            <i class="fas fa-ruler-combined text-sm"></i>
        </button>

        <!-- Cutting Plane -->
        <button @click="cvPanelClip = !cvPanelClip; cvPanelModelTree=false; cvPanelView=false; cvPanelMeasure=false; cvPanelExplode=false"
            title="Cutting Plane"
            class="w-9 h-9 rounded-xl flex items-center justify-center shadow-md border transition-colors"
            :class="cvPanelClip ? 'bg-[#268BD2] text-white border-[#268BD2]' : 'bg-white/95 text-slate-600 border-slate-200 hover:border-[#268BD2] hover:text-[#268BD2]'">
            <i class="fas fa-cut text-sm"></i>
        </button>

        <!-- Exploded View -->
        <button @click="cvPanelExplode = !cvPanelExplode; cvPanelModelTree=false; cvPanelView=false; cvPanelMeasure=false; cvPanelClip=false"
            title="Exploded View"
            class="w-9 h-9 rounded-xl flex items-center justify-center shadow-md border transition-colors"
            :class="cvPanelExplode ? 'bg-[#268BD2] text-white border-[#268BD2]' : 'bg-white/95 text-slate-600 border-slate-200 hover:border-[#268BD2] hover:text-[#268BD2]'">
            <i class="fas fa-expand-arrows-alt text-sm"></i>
        </button>
    </div>

    <!-- ── Model Tree Panel ── -->
    <div x-show="cvPanelModelTree" x-transition:enter="transition ease-out duration-150" x-transition:enter-start="opacity-0 -translate-x-2" x-transition:enter-end="opacity-100 translate-x-0"
        class="absolute top-3 left-14 w-[240px] bg-white/95 backdrop-blur rounded-xl shadow-lg border border-slate-200 pointer-events-auto overflow-hidden">
        <div class="px-3 py-2.5 border-b border-slate-100">
            <div class="flex items-center justify-between">
                <span class="text-[11px] font-bold text-slate-700 flex items-center gap-1.5">
                    <i class="fas fa-sitemap text-[#268BD2] text-[10px]"></i> Model Tree
                </span>
                <div class="flex gap-1">
                    <button @click="viewerToggleAllParts(true)" title="Show all" class="text-[9px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 hover:bg-[#268BD2] hover:text-white transition-colors">All</button>
                    <button @click="viewerToggleAllParts(false)" title="Hide all" class="text-[9px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 hover:bg-slate-400 hover:text-white transition-colors">None</button>
                </div>
            </div>
            <div x-show="viewerAssemblyParts.length > 1" class="relative mt-2">
                <i class="fas fa-search absolute left-2 top-1/2 -translate-y-1/2 text-slate-400 text-[10px]"></i>
                <input type="search" x-model="viewerAssemblySearch" placeholder="Find a part..."
                    class="w-full pl-6 pr-2 py-1.5 bg-slate-50 border border-slate-200 rounded-md text-[10px] text-slate-700 placeholder:text-slate-400 focus:outline-none focus:border-[#268BD2]">
            </div>
        </div>
        <div class="max-h-[320px] overflow-y-auto py-1">
            <template x-if="viewerAssemblyParts.length === 0">
                <p class="text-[11px] text-slate-400 text-center py-4">No parts detected</p>
            </template>
            <template x-if="viewerAssemblyParts.length > 0 && filteredViewerAssemblyParts().length === 0">
                <p class="text-[11px] text-slate-400 text-center py-4">No matching parts</p>
            </template>
            <template x-for="part in filteredViewerAssemblyParts()" :key="part.index">
                <div class="flex items-center gap-1 px-3 py-1.5 hover:bg-slate-50 transition-colors"
                    :class="viewerSelectedPartIndex === part.index ? 'bg-[#268BD2]/10' : ''">
                    <button @click="viewerZoomToPart(part.index)" class="flex items-center gap-2 min-w-0 flex-1 text-left" title="Zoom to part">
                        <span class="w-2 h-2 rounded-full flex-shrink-0" :style="`background:hsl(${(part.index*137.5)%360},55%,55%)`"></span>
                        <span class="text-[11px] text-slate-700 truncate" x-text="part.name"></span>
                    </button>
                    <button @click="viewerIsolatePart(part.index)" class="w-5 h-5 flex items-center justify-center rounded text-slate-400 hover:text-[#6C71C4] transition-colors flex-shrink-0" title="Isolate part">
                        <i class="fas fa-bullseye text-[10px]"></i>
                    </button>
                    <button @click="viewerTogglePart(part.index)"
                        class="w-5 h-5 flex items-center justify-center rounded transition-colors flex-shrink-0"
                        :class="part.visible !== false ? 'text-[#268BD2] hover:text-slate-400' : 'text-slate-300 hover:text-[#268BD2]'"
                        :title="part.visible !== false ? 'Hide' : 'Show'">
                        <i class="fas text-[10px]" :class="part.visible !== false ? 'fa-eye' : 'fa-eye-slash'"></i>
                    </button>
                </div>
            </template>
        </div>
    </div>

    <!-- ── View Menu Panel ── -->
    <div x-show="cvPanelView" x-transition:enter="transition ease-out duration-150" x-transition:enter-start="opacity-0 -translate-x-2" x-transition:enter-end="opacity-100 translate-x-0"
        class="absolute top-3 left-14 w-[220px] bg-white/95 backdrop-blur rounded-xl shadow-lg border border-slate-200 pointer-events-auto overflow-hidden">
        <div class="px-3 py-2.5 border-b border-slate-100">
            <span class="text-[11px] font-bold text-slate-700 flex items-center gap-1.5">
                <i class="fas fa-eye text-[#268BD2] text-[10px]"></i> View
            </span>
        </div>
        <div class="p-2 space-y-1">
            <!-- Standard views grid -->
            <div class="grid grid-cols-4 gap-1 mb-2">
                <button @click="viewerSetView('iso')" title="Isometric" class="h-8 rounded-lg text-[9px] font-bold flex items-center justify-center transition-colors" :class="viewerCurrentFace==='iso'?'bg-[#268BD2] text-white':'bg-slate-100 text-slate-600 hover:bg-[#268BD2]/10 hover:text-[#268BD2]'"><i class="fas fa-cube text-xs"></i></button>
                <button @click="viewerSetView('front')" title="Front" class="h-8 rounded-lg text-[9px] font-bold transition-colors" :class="viewerCurrentFace==='front'?'bg-[#268BD2] text-white':'bg-slate-100 text-slate-600 hover:bg-[#268BD2]/10 hover:text-[#268BD2]'">F</button>
                <button @click="viewerSetView('back')" title="Back" class="h-8 rounded-lg text-[9px] font-bold transition-colors" :class="viewerCurrentFace==='back'?'bg-[#268BD2] text-white':'bg-slate-100 text-slate-600 hover:bg-[#268BD2]/10 hover:text-[#268BD2]'">B</button>
                <button @click="viewerSetView('top')" title="Top" class="h-8 rounded-lg text-[9px] font-bold transition-colors" :class="viewerCurrentFace==='top'?'bg-[#268BD2] text-white':'bg-slate-100 text-slate-600 hover:bg-[#268BD2]/10 hover:text-[#268BD2]'">T</button>
                <button @click="viewerSetView('bottom')" title="Bottom" class="h-8 rounded-lg text-[9px] font-bold transition-colors" :class="viewerCurrentFace==='bottom'?'bg-[#268BD2] text-white':'bg-slate-100 text-slate-600 hover:bg-[#268BD2]/10 hover:text-[#268BD2]'">Bt</button>
                <button @click="viewerSetView('left')" title="Left" class="h-8 rounded-lg text-[9px] font-bold transition-colors" :class="viewerCurrentFace==='left'?'bg-[#268BD2] text-white':'bg-slate-100 text-slate-600 hover:bg-[#268BD2]/10 hover:text-[#268BD2]'">L</button>
                <button @click="viewerSetView('right')" title="Right" class="h-8 rounded-lg text-[9px] font-bold transition-colors" :class="viewerCurrentFace==='right'?'bg-[#268BD2] text-white':'bg-slate-100 text-slate-600 hover:bg-[#268BD2]/10 hover:text-[#268BD2]'">R</button>
            </div>
            <div class="border-t border-slate-100 pt-2 space-y-1.5">
                <!-- Projection toggle -->
                <button @click="viewerToggleOrtho()"
                    class="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg text-[11px] transition-colors hover:bg-slate-50">
                    <span class="text-slate-600 flex items-center gap-2"><i class="fas fa-video text-[#268BD2] text-[10px]"></i> Projection</span>
                    <span class="text-[10px] font-bold px-2 py-0.5 rounded-full" :class="viewerOrtho?'bg-[#268BD2]/10 text-[#268BD2]':'bg-amber-100 text-amber-700'" x-text="viewerOrtho?'Ortho':'Persp'"></span>
                </button>
                <!-- Axes -->
                <button @click="viewerToggleAxes()"
                    class="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg text-[11px] transition-colors hover:bg-slate-50">
                    <span class="text-slate-600 flex items-center gap-2"><i class="fas fa-arrows-alt text-[#268BD2] text-[10px]"></i> Axes</span>
                    <span class="text-[10px] font-bold px-2 py-0.5 rounded-full" :class="viewerAxesVisible?'bg-[#268BD2]/10 text-[#268BD2]':'bg-slate-100 text-slate-400'" x-text="viewerAxesVisible?'On':'Off'"></span>
                </button>
            </div>
        </div>
    </div>

    <!-- ── Measure Panel ── -->
    <div x-show="cvPanelMeasure" x-transition:enter="transition ease-out duration-150" x-transition:enter-start="opacity-0 -translate-x-2" x-transition:enter-end="opacity-100 translate-x-0"
        class="absolute top-3 left-14 w-[240px] bg-white/95 backdrop-blur rounded-xl shadow-lg border border-slate-200 pointer-events-auto overflow-hidden">
        <div class="px-3 py-2.5 border-b border-slate-100 flex items-center justify-between">
            <span class="text-[11px] font-bold text-slate-700 flex items-center gap-1.5">
                <i class="fas fa-ruler-combined text-[#268BD2] text-[10px]"></i> Measure
            </span>
            <button x-show="cvMeasureActive" @click="viewerClearMeasure()" class="text-[9px] text-slate-400 hover:text-red-500 transition-colors"><i class="fas fa-times"></i> Clear</button>
        </div>
        <div class="p-2.5 space-y-2">
            <!-- Type dropdown -->
            <div>
                <label class="text-[9px] text-slate-400 font-semibold uppercase tracking-wide">Type</label>
                <select x-model="cvMeasureType" @change="viewerChangeMeasureType()"
                    class="w-full mt-0.5 px-2 py-1.5 rounded-lg border border-slate-200 text-[11px] text-slate-700 bg-slate-50 focus:border-[#268BD2] focus:outline-none cursor-pointer">
                    <option value="vertex">Vertex Position</option>
                    <option value="circle_center">Circle Center</option>
                    <option value="circle_diameter">Circle Diameter</option>
                    <option value="min_distance">Minimum Distance</option>
                    <option value="center_distance">Center Distance</option>
                    <option value="angle">Angle</option>
                    <option value="length">Length</option>
                    <option value="area">Area</option>
                    <option value="bounding_box">Bounding Box</option>
                </select>
            </div>
            <!-- Unit selector -->
            <div>
                <label class="text-[9px] text-slate-400 font-semibold uppercase tracking-wide">Unit</label>
                <select x-model="cvMeasureUnit" @change="viewerChangeMeasureUnit()"
                    class="w-full mt-0.5 px-2 py-1.5 rounded-lg border border-slate-200 text-[11px] text-slate-700 bg-slate-50 focus:border-[#268BD2] focus:outline-none cursor-pointer">
                    <option value="mm">mm</option>
                    <option value="cm">cm</option>
                    <option value="m">m</option>
                    <option value="in">in</option>
                    <option value="ft">ft</option>
                    <option value="yd">yd</option>
                </select>
            </div>
            <!-- Activate / Clear buttons -->
            <div class="flex gap-1.5">
                <button @click="viewerActivateMeasure()"
                    class="flex-1 py-1.5 rounded-lg text-[10px] font-bold transition-colors"
                    :class="cvMeasureActive ? 'bg-[#268BD2] text-white' : 'bg-slate-100 text-slate-600 hover:bg-[#268BD2]/10 hover:text-[#268BD2]'">
                    <i class="fas fa-play text-[8px]"></i> Activate
                </button>
                <button @click="viewerClearMeasure()"
                    class="flex-1 py-1.5 rounded-lg text-[10px] font-bold bg-slate-100 text-slate-600 hover:bg-slate-200 transition-colors">
                    <i class="fas fa-stop text-[8px]"></i> Clear
                </button>
            </div>
            <!-- Hint text -->
            <div x-show="cvMeasureHint" class="p-2 bg-blue-50 rounded-lg border border-blue-100 text-[10px] text-blue-600 leading-relaxed" x-text="cvMeasureHint"></div>
            <!-- Results table -->
            <div x-show="cvMeasureTable && cvMeasureTable.length > 0" class="border-t border-slate-100 pt-2">
                <div class="text-[9px] font-bold text-[#268BD2] uppercase tracking-wide mb-1">Results</div>
                <table class="w-full text-[10px]">
                    <tbody>
                        <template x-for="(row, i) in (cvMeasureTable || [])" :key="i">
                            <tr class="border-b border-slate-50">
                                <td class="py-1 pr-2 text-slate-500 font-medium align-top w-[40%]" x-text="row.key"></td>
                                <td class="py-1 text-slate-800 font-mono align-top" x-text="row.value"></td>
                            </tr>
                        </template>
                    </tbody>
                </table>
            </div>
            <!-- Empty state -->
            <div x-show="!cvMeasureActive && (!cvMeasureTable || cvMeasureTable.length === 0)" class="text-[10px] text-slate-400 text-center py-1">Select a type, then click Activate</div>
        </div>
    </div>

    <!-- ── Cutting Plane Panel ── -->
    <div x-show="cvPanelClip" x-transition:enter="transition ease-out duration-150" x-transition:enter-start="opacity-0 -translate-x-2" x-transition:enter-end="opacity-100 translate-x-0"
        class="absolute top-3 left-14 w-[230px] bg-white/95 backdrop-blur rounded-xl shadow-lg border border-slate-200 pointer-events-auto overflow-hidden">
        <div class="px-3 py-2.5 border-b border-slate-100 flex items-center justify-between">
            <span class="text-[11px] font-bold text-slate-700 flex items-center gap-1.5">
                <i class="fas fa-cut text-[#268BD2] text-[10px]"></i> Cutting Plane
            </span>
            <button @click="viewerResetClip()" class="text-[9px] text-slate-400 hover:text-[#268BD2] transition-colors"><i class="fas fa-undo text-[8px]"></i> Reset</button>
        </div>
        <div class="p-3 space-y-3">
            <!-- X Plane -->
            <div>
                <div class="flex items-center justify-between mb-1.5">
                    <label class="flex items-center gap-2 cursor-pointer">
                        <div class="relative">
                            <input type="checkbox" class="sr-only peer" :checked="cvClipX" @change="viewerToggleClip('x')">
                            <div class="w-7 h-4 rounded-full transition-colors" :class="cvClipX?'bg-red-500':'bg-slate-200'"></div>
                            <div class="absolute top-0.5 left-0.5 w-3 h-3 bg-white rounded-full shadow transition-transform" :class="cvClipX?'translate-x-3':''"></div>
                        </div>
                        <span class="text-[11px] font-bold text-red-600">X Plane</span>
                    </label>
                </div>
                <input type="range" min="0" max="100" step="1" :value="cvClipXValue" :disabled="!cvClipX"
                    @input="viewerSetClipValue('x', $event.target.value)"
                    class="w-full h-1.5 rounded-full appearance-none cursor-pointer disabled:opacity-30"
                    :class="cvClipX?'bg-red-200':'bg-slate-200'">
                <div class="flex justify-between mt-0.5"><span class="text-[9px] text-slate-400">0</span><span class="text-[9px] text-slate-600 font-mono" x-text="cvClipXValue"></span><span class="text-[9px] text-slate-400">100</span></div>
            </div>
            <!-- Y Plane -->
            <div>
                <div class="flex items-center justify-between mb-1.5">
                    <label class="flex items-center gap-2 cursor-pointer">
                        <div class="relative">
                            <input type="checkbox" class="sr-only peer" :checked="cvClipY" @change="viewerToggleClip('y')">
                            <div class="w-7 h-4 rounded-full transition-colors" :class="cvClipY?'bg-green-500':'bg-slate-200'"></div>
                            <div class="absolute top-0.5 left-0.5 w-3 h-3 bg-white rounded-full shadow transition-transform" :class="cvClipY?'translate-x-3':''"></div>
                        </div>
                        <span class="text-[11px] font-bold text-green-600">Y Plane</span>
                    </label>
                </div>
                <input type="range" min="0" max="100" step="1" :value="cvClipYValue" :disabled="!cvClipY"
                    @input="viewerSetClipValue('y', $event.target.value)"
                    class="w-full h-1.5 rounded-full appearance-none cursor-pointer disabled:opacity-30"
                    :class="cvClipY?'bg-green-200':'bg-slate-200'">
                <div class="flex justify-between mt-0.5"><span class="text-[9px] text-slate-400">0</span><span class="text-[9px] text-slate-600 font-mono" x-text="cvClipYValue"></span><span class="text-[9px] text-slate-400">100</span></div>
            </div>
            <!-- Z Plane -->
            <div>
                <div class="flex items-center justify-between mb-1.5">
                    <label class="flex items-center gap-2 cursor-pointer">
                        <div class="relative">
                            <input type="checkbox" class="sr-only peer" :checked="cvClipZ" @change="viewerToggleClip('z')">
                            <div class="w-7 h-4 rounded-full transition-colors" :class="cvClipZ?'bg-blue-500':'bg-slate-200'"></div>
                            <div class="absolute top-0.5 left-0.5 w-3 h-3 bg-white rounded-full shadow transition-transform" :class="cvClipZ?'translate-x-3':''"></div>
                        </div>
                        <span class="text-[11px] font-bold text-blue-600">Z Plane</span>
                    </label>
                </div>
                <input type="range" min="0" max="100" step="1" :value="cvClipZValue" :disabled="!cvClipZ"
                    @input="viewerSetClipValue('z', $event.target.value)"
                    class="w-full h-1.5 rounded-full appearance-none cursor-pointer disabled:opacity-30"
                    :class="cvClipZ?'bg-blue-200':'bg-slate-200'">
                <div class="flex justify-between mt-0.5"><span class="text-[9px] text-slate-400">0</span><span class="text-[9px] text-slate-600 font-mono" x-text="cvClipZValue"></span><span class="text-[9px] text-slate-400">100</span></div>
            </div>
            <!-- Intersection toggle -->
            <div class="border-t border-slate-100 pt-2">
                <button @click="viewerToggleClipIntersection()"
                    class="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg text-[11px] transition-colors hover:bg-slate-50">
                    <span class="text-slate-600 flex items-center gap-2"><i class="fas fa-compress-arrows-alt text-[#268BD2] text-[10px]"></i> Intersection Mode</span>
                    <span class="text-[10px] font-bold px-2 py-0.5 rounded-full" :class="cvClipIntersection?'bg-[#268BD2]/10 text-[#268BD2]':'bg-slate-100 text-slate-400'" x-text="cvClipIntersection?'On':'Off'"></span>
                </button>
            </div>
        </div>
    </div>

    <!-- ── Exploded View Panel ── -->
    <div x-show="cvPanelExplode" x-transition:enter="transition ease-out duration-150" x-transition:enter-start="opacity-0 -translate-x-2" x-transition:enter-end="opacity-100 translate-x-0"
        class="absolute top-3 left-14 w-[220px] bg-white/95 backdrop-blur rounded-xl shadow-lg border border-slate-200 pointer-events-auto overflow-hidden">
        <div class="px-3 py-2.5 border-b border-slate-100">
            <span class="text-[11px] font-bold text-slate-700 flex items-center gap-1.5">
                <i class="fas fa-expand-arrows-alt text-[#268BD2] text-[10px]"></i> Exploded View
            </span>
        </div>
        <div class="p-3 space-y-3">
            <!-- Toggle -->
            <button @click="viewerToggleExplode()"
                class="w-full py-2 rounded-lg text-[11px] font-bold border transition-colors flex items-center justify-center gap-2"
                :class="cvExplodeActive?'bg-[#268BD2] text-white border-[#268BD2]':'bg-slate-50 text-slate-700 border-slate-200 hover:border-[#268BD2] hover:text-[#268BD2]'">
                <i class="fas fa-expand-arrows-alt text-[10px]"></i>
                <span x-text="cvExplodeActive ? 'Explode Active' : 'Enable Explode'"></span>
            </button>
            <!-- Slider -->
            <div :class="cvExplodeActive ? 'opacity-100' : 'opacity-40 pointer-events-none'">
                <div class="flex items-center justify-between mb-1.5">
                    <span class="text-[10px] text-slate-500">Explosion Amount</span>
                    <span class="text-[10px] font-mono font-bold text-[#268BD2]" x-text="cvExplodeFactor + '%'"></span>
                </div>
                <input type="range" min="0" max="100" step="1" :value="cvExplodeFactor"
                    @input="viewerSetExplodeFactor($event.target.value)"
                    class="w-full h-2 rounded-full appearance-none cursor-pointer bg-gradient-to-r from-slate-200 to-[#268BD2]">
                <div class="flex justify-between mt-1">
                    <span class="text-[9px] text-slate-400">Collapsed</span>
                    <span class="text-[9px] text-slate-400">Exploded</span>
                </div>
            </div>
        </div>
    </div>

    {{-- ═══════════════════════════════════════════════════════
         RIGHT: Dimensions panel + Close/Open buttons
    ═══════════════════════════════════════════════════════ --}}
    <div class="absolute top-3 right-3 flex flex-col items-end gap-2">
        <!-- Close & Open New buttons -->
        <div class="flex gap-1.5 pointer-events-auto">
            <button @click="cvDownloadOriginal()" title="Download original file"
                class="w-9 h-9 rounded-xl flex items-center justify-center shadow-md border bg-white/95 text-slate-600 border-slate-200 hover:border-[#859900] hover:text-[#859900] transition-colors">
                <i class="fas fa-download text-sm"></i>
            </button>
            <button @click="cvCaptureScreenshot()" title="Screenshot (S)"
                class="w-9 h-9 rounded-xl flex items-center justify-center shadow-md border bg-white/95 text-slate-600 border-slate-200 hover:border-[#268BD2] hover:text-[#268BD2] transition-colors">
                <i class="fas fa-camera text-sm"></i>
            </button>
            <button @click="cvOpenUpload()" title="Open another file"
                class="w-9 h-9 rounded-xl flex items-center justify-center shadow-md border bg-white/95 text-slate-600 border-slate-200 hover:border-[#268BD2] hover:text-[#268BD2] transition-colors">
                <i class="fas fa-folder-open text-sm"></i>
            </button>
            <button @click="cvCloseViewer()" title="Close current model"
                class="w-9 h-9 rounded-xl flex items-center justify-center shadow-md border bg-white/95 text-slate-600 border-slate-200 hover:border-red-400 hover:text-red-500 transition-colors">
                <i class="fas fa-times text-sm"></i>
            </button>
        </div>
        <!-- Dimensions panel -->
        <div class="bg-white/95 backdrop-blur rounded-xl shadow-md border border-slate-200 p-3 text-xs min-w-[170px] pointer-events-auto">
            <div class="font-bold text-slate-700 flex items-center gap-1.5 text-[11px] mb-2">
                <i class="fas fa-ruler text-[#268BD2] text-[10px]"></i> Dimensions
            </div>
            <div class="space-y-1 text-slate-600">
                <div class="flex justify-between gap-4"><span class="text-red-500 font-bold text-[10px]">X</span><span class="font-mono text-[11px]" x-text="viewerDims.x + ' mm'"></span></div>
                <div class="flex justify-between gap-4"><span class="text-green-500 font-bold text-[10px]">Y</span><span class="font-mono text-[11px]" x-text="viewerDims.y + ' mm'"></span></div>
                <div class="flex justify-between gap-4"><span class="text-blue-500 font-bold text-[10px]">Z</span><span class="font-mono text-[11px]" x-text="viewerDims.z + ' mm'"></span></div>
            </div>
        </div>
    </div>

</div>
</template>
