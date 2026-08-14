<!-- MODULE C: CAD Viewer & AI Assistant (CADForge) -->
<div x-show="currentModule === 'cadforge'" class="h-full absolute inset-0 flex" style="display: none;">

    <!-- AI Assistant Pane (Left) -->
    <div class="w-[420px] border-r border-slate-200/60 bg-white flex flex-col flex-shrink-0 z-10">
        <div class="px-5 py-4 border-b border-slate-200/60 flex items-center justify-between">
            <div class="flex items-center gap-3">
                <div class="flex items-center justify-center w-10 h-10 rounded-full" style="background: linear-gradient(135deg, rgba(108,113,196,0.15), rgba(38,139,210,0.1)); border: 1px solid rgba(108,113,196,0.2);">
                    <i class="fas fa-robot text-[#6C71C4] text-base"></i>
                </div>
                <div>
                    <h3 class="font-bold text-slate-900 text-[15px]">CAD Assistant</h3>
                    <p class="text-[11px] text-slate-500 flex items-center gap-1.5">
                        <span class="w-1.5 h-1.5 rounded-full bg-[#859900]"></span> Online · Ready to help
                    </p>
                </div>
            </div>
            <div class="flex items-center gap-2">
                <!-- AI Model Selector -->
                <div class="relative">
                    <button @click="openModelDropdown()"
                        class="flex items-center gap-1.5 text-[11px] font-semibold px-2.5 py-1.5 rounded-lg bg-slate-100 text-slate-600 border border-slate-200 hover:bg-slate-200 transition-colors"
                        :class="modelOpen ? 'bg-slate-200' : ''"
                        title="Select AI model">
                        <i class="fas fa-microchip text-[10px] text-[#6C71C4]"></i>
                        <span x-text="cadModelLabel()"></span>
                        <i class="fas fa-chevron-down text-[8px] text-slate-400" :class="modelOpen ? 'rotate-180' : ''"></i>
                    </button>
                    <div x-show="modelOpen" @click.outside="modelOpen = false" class="absolute right-0 top-full mt-1 w-72 bg-white rounded-xl shadow-lg border border-slate-200 z-50 py-1.5" style="display: none;">
                        <div class="px-2.5 pb-2 border-b border-slate-100">
                            <div class="flex items-center gap-2 bg-slate-100 rounded-lg px-2.5 py-1.5">
                                <i class="fas fa-search text-[10px] text-slate-400"></i>
                                <input type="text" x-model="cadModelSearch" placeholder="Search multimodal models"
                                    class="bg-transparent border-none outline-none text-xs text-slate-700 w-full placeholder-slate-400"
                                    @click.stop autofocus>
                            </div>
                        </div>
                        <div class="px-2.5 py-1 text-[9px] text-slate-400 font-medium uppercase tracking-wide flex items-center gap-1">
                            <i class="fas fa-image text-[8px]"></i> Multimodal models (text + image + video)
                        </div>
                        <div class="max-h-[280px] overflow-y-auto py-1">
                            <template x-if="cadModelsLoading">
                                <div class="px-3 py-4 text-center text-[11px] text-slate-400">
                                    <i class="fas fa-spinner fa-spin mr-1"></i> Loading models...
                                </div>
                            </template>
                            <template x-if="!cadModelsLoading && filteredCadModelOptions().length === 0">
                                <div class="px-3 py-4 text-center text-[11px] text-slate-400">
                                    No models found
                                </div>
                            </template>
                            <template x-for="m in filteredCadModelOptions()" :key="m.id">
                                <button @click="selectModel(m.id)"
                                    class="w-full flex items-center gap-2 px-3 py-2 text-left text-xs hover:bg-slate-50 transition-colors"
                                    :class="cadModel === m.id ? 'bg-[#6C71C4]/5 text-[#6C71C4] font-semibold' : 'text-slate-600'">
                                    <i class="fas fa-microchip text-[10px]" :class="cadModel === m.id ? 'text-[#6C71C4]' : 'text-slate-300'"></i>
                                    <div class="flex-1 min-w-0">
                                        <div class="truncate" x-text="m.label"></div>
                                        <div class="text-[9px] text-slate-400 truncate" x-text="m.modalities"></div>
                                    </div>
                                    <i class="fas fa-check text-[10px] text-[#6C71C4]" x-show="cadModel === m.id"></i>
                                </button>
                            </template>
                        </div>
                    </div>
                </div>
                <button @click="clearCadSession()"
                    class="w-7 h-7 flex items-center justify-center rounded-lg border border-slate-300 bg-white text-slate-400 hover:text-[#DC322F] hover:border-[#DC322F]/30 transition-colors"
                    title="Start new conversation"
                    aria-label="Start new conversation">
                    <i class="fas fa-rotate-right text-[10px]"></i>
                </button>
            </div>
        </div>

        <!-- Chat Messages -->
        <div class="flex-1 overflow-y-auto px-4 py-5 space-y-3" id="ai-chat">
            <template x-for="(msg, index) in cadMessages" :key="index">
                <!-- User messages: right-aligned bubble -->
                <template x-if="msg.role === 'user'">
                    <div class="flex justify-end">
                        <div class="max-w-[85%] bg-[#268BD2] text-white rounded-2xl rounded-br-md px-4 py-2.5 text-sm leading-relaxed shadow-sm">
                            <!-- Attached images -->
                            <template x-if="msg.images && msg.images.length > 0">
                                <div class="flex flex-wrap gap-1.5 mb-2">
                                    <template x-for="(img, i) in msg.images" :key="i">
                                        <img :src="img" class="h-24 w-24 object-cover rounded-lg border border-white/20" />
                                    </template>
                                </div>
                            </template>
                            <p x-html="formatMessage(msg.content)"></p>
                        </div>
                    </div>
                </template>
                <!-- Assistant messages: left-aligned bubble with avatar -->
                <template x-if="msg.role === 'assistant'">
                    <div class="flex items-start gap-2.5">
                        <div class="w-7 h-7 rounded-full bg-[#6C71C4]/10 border border-[#6C71C4]/20 flex items-center justify-center flex-shrink-0 mt-0.5">
                            <i class="fas fa-robot text-[#6C71C4] text-[11px]"></i>
                        </div>
                        <div class="max-w-[85%] bg-slate-50 border border-slate-200/60 text-slate-800 rounded-2xl rounded-tl-md px-4 py-2.5 text-sm leading-relaxed">
                            <p x-html="formatMessage(msg.content)"></p>
                        </div>
                    </div>
                </template>
                <!-- System messages: compact, centered -->
                <template x-if="msg.role === 'system'">
                    <div class="flex justify-center">
                        <span class="text-[11px] text-slate-400 bg-slate-50 px-3 py-1 rounded-full border border-slate-100" x-html="formatMessage(msg.content)"></span>
                    </div>
                </template>
            </template>

            <!-- Typing Indicator -->
            <div x-show="cadProcessing" class="flex items-start gap-2.5">
                <div class="w-7 h-7 rounded-full bg-[#6C71C4]/10 border border-[#6C71C4]/20 flex items-center justify-center flex-shrink-0 mt-0.5">
                    <i class="fas fa-robot text-[#6C71C4] text-[11px]"></i>
                </div>
                <div class="bg-slate-50 border border-slate-200/60 rounded-2xl rounded-tl-md px-4 py-3 shadow-sm">
                    <div class="flex items-center gap-1.5">
                        <span class="w-2 h-2 rounded-full bg-[#6C71C4]/40 animate-bounce" style="animation-delay: 0ms"></span>
                        <span class="w-2 h-2 rounded-full bg-[#6C71C4]/40 animate-bounce" style="animation-delay: 150ms"></span>
                        <span class="w-2 h-2 rounded-full bg-[#6C71C4]/40 animate-bounce" style="animation-delay: 300ms"></span>
                    </div>
                </div>
            </div>
        </div>

        <!-- Input Area -->
        <div class="p-4 border-t border-slate-200 bg-white">
            <!-- Image Previews (multiple) -->
            <div x-show="cadImagePreviews.length > 0" class="mb-2 flex flex-wrap gap-2" style="display: none;">
                <template x-for="(preview, index) in cadImagePreviews" :key="index">
                    <div class="relative inline-block">
                        <img :src="preview" class="h-20 w-20 object-cover rounded-lg border border-slate-300" />
                        <button @click="removeCadImage(index)" type="button"
                            class="absolute -top-1.5 -right-1.5 w-5 h-5 bg-[#DC322F] text-white rounded-full flex items-center justify-center text-[10px] hover:bg-[#B3261E] transition-colors shadow"
                            title="Remove image">
                            <i class="fas fa-times"></i>
                        </button>
                    </div>
                </template>
            </div>

            <!-- NL Input -->
            <form @submit.prevent="generateCAD" class="relative">
                <textarea x-model="cadInput" @keydown.enter.prevent="generateCAD"
                    class="w-full bg-slate-50 border border-slate-300 rounded-2xl px-4 py-3 pr-20 text-sm text-slate-900 placeholder-slate-400 focus:outline-none focus:border-[#268BD2] focus:ring-1 focus:ring-[#268BD2] resize-none transition-shadow"
                    rows="2" placeholder="Describe the 3D part you want to create..."></textarea>
                <div class="absolute right-3 bottom-3 flex items-center gap-1.5">
                    <!-- Image Attachment Button -->
                    <label class="w-8 h-8 rounded-lg bg-slate-100 flex items-center justify-center text-slate-500 hover:text-[#268BD2] hover:bg-[#268BD2]/10 cursor-pointer transition-colors"
                        :class="cadImageFiles.length > 0 ? 'text-[#268BD2] bg-[#268BD2]/10' : ''"
                        title="Attach images (sketch, drawing, photo)">
                        <i class="fas fa-paperclip text-xs"></i>
                        <input type="file" accept="image/*" multiple class="hidden" @change="onCadImageSelect($event)" />
                    </label>
                    <!-- Submit Button -->
                    <button type="submit" :disabled="!cadInput.trim() || cadProcessing"
                        class="w-8 h-8 rounded-lg bg-[#268BD2] flex items-center justify-center text-white hover:bg-[#1F7AB8] disabled:opacity-50 transition-colors shadow shadow-[#268BD2]/30">
                        <i class="fas fa-paper-plane text-xs"></i>
                    </button>
                </div>
            </form>
            <p x-show="cadImageFiles.length > 0" class="text-[10px] text-[#268BD2] mt-1.5 flex items-center gap-1" style="display: none;">
                <i class="fas fa-image text-[8px]"></i> <span x-text="cadImageFiles.length + ' image(s) will be sent with your prompt for AI analysis'"></span>
            </p>
        </div>
    </div>

    <!-- Viewer / Code Pane (Right) -->
    <div class="flex-1 flex flex-col bg-white">
        <div class="px-6 py-3 border-b border-slate-200/60 flex justify-between items-center bg-white z-10">
            <div class="flex border border-slate-200 rounded-lg overflow-hidden bg-slate-50 p-1">
                <button @click="cadView = 'code'" class="px-4 py-1.5 text-xs font-semibold rounded-md transition-colors" :class="cadView === 'code' ? 'bg-white shadow-sm text-[#268BD2] border border-slate-200' : 'text-slate-500 hover:text-slate-700'">Python Macro</button>
                <button @click="cadView = 'viewer'; setTimeout(() => { if(stlUrl) { if(!_three.scene) { loadSTL(stlUrl); } else if(_three.renderer) { const c = document.getElementById('threejs-container'); if(c && c.clientWidth > 0) { _three.renderer.setSize(c.clientWidth, c.clientHeight); _three.camera.aspect = c.clientWidth/c.clientHeight; _three.camera.updateProjectionMatrix(); } } } }, 150)" class="px-4 py-1.5 text-xs font-semibold rounded-md transition-colors" :class="cadView === 'viewer' ? 'bg-white shadow-sm text-[#268BD2] border border-slate-200' : 'text-slate-500 hover:text-slate-700'">3D Viewer</button>
            </div>

            <div class="flex items-center gap-3">
                <span x-show="cadSource === 'opencode-go-agent'" class="text-[10px] font-bold text-[#859900] bg-[#859900]/10 border border-[#859900]/20 rounded-lg px-2 py-1 flex items-center gap-1 uppercase tracking-wide">
                    <i class="fas fa-check-circle text-[#859900]"></i> Generated
                </span>
                <span x-show="cadModelFallback" title="The requested model was unavailable; a fallback model was used instead"
                    class="text-[10px] font-bold text-[#CB4B16] bg-[#CB4B16]/10 border border-[#CB4B16]/20 rounded-lg px-2 py-1 flex items-center gap-1" style="display: none;">
                    <i class="fas fa-exclamation-triangle text-[#CB4B16]"></i>
                    <span>Fallback used: <span x-text="cadActualModel"></span></span>
                </span>
                <!-- Save & Download buttons -->
                <div x-show="cadResult" class="flex items-center gap-1.5" style="display: none;">
                    <button @click="downloadMacro()" title="Download Python Macro (.py)"
                        class="flex items-center gap-1.5 text-[11px] font-semibold px-2.5 py-1.5 rounded-lg bg-slate-100 text-slate-600 border border-slate-200 hover:bg-slate-200 transition-colors">
                        <i class="fas fa-file-code text-[10px] text-[#6C71C4]"></i>
                        <span>.py</span>
                    </button>
                    <button @click="downloadStl()" x-show="stlUrl" title="Download STL"
                        class="flex items-center gap-1.5 text-[11px] font-semibold px-2.5 py-1.5 rounded-lg bg-slate-100 text-slate-600 border border-slate-200 hover:bg-slate-200 transition-colors">
                        <i class="fas fa-cube text-[10px] text-[#268BD2]"></i>
                        <span>STL</span>
                    </button>
                    <button @click="downloadStep()" x-show="stlUrl" title="Download STEP"
                        class="flex items-center gap-1.5 text-[11px] font-semibold px-2.5 py-1.5 rounded-lg bg-slate-100 text-slate-600 border border-slate-200 hover:bg-slate-200 transition-colors">
                        <i class="fas fa-layer-group text-[10px] text-[#B58900]"></i>
                        <span>STEP</span>
                    </button>
                    <div class="w-px h-5 bg-slate-200 mx-0.5"></div>
                    <button @click="saveToDMS()" title="Save all files to Document Management System"
                        class="flex items-center gap-1.5 text-[11px] font-semibold px-2.5 py-1.5 rounded-lg bg-[#268BD2]/10 text-[#268BD2] border border-[#268BD2]/20 hover:bg-[#268BD2]/20 transition-colors">
                        <i class="fas fa-save text-[10px]"></i>
                        <span>Save to DMS</span>
                    </button>
                </div>
            </div>
        </div>

        <div class="flex-1 relative">
            <!-- Code View -->
            <div x-show="cadView === 'code'" class="absolute inset-0 bg-[#002B36] overflow-auto p-6 text-slate-300 text-[13px] leading-relaxed">
                <pre><code x-text="cadResult || '# Awaiting specification input to generate Python Macro...' "></code></pre>
            </div>
            <!-- 3D Viewer Area -->
            <div class="absolute inset-0 canvas-bg flex flex-col" id="threejs-container" x-bind:style="cadView === 'viewer' ? 'opacity:1;pointer-events:auto;' : 'opacity:0;pointer-events:none;'">
                <div x-show="!stlUrl" class="absolute inset-0 flex items-center justify-center flex-col pointer-events-none z-10">
                    <div class="w-64 h-64 border-2 border-dashed border-slate-300 rounded-2xl flex items-center justify-center bg-white/50 mb-4 text-slate-400">
                        <i class="fas fa-cube text-6xl opacity-50"></i>
                    </div>
                    <p class="text-slate-500 font-medium text-sm">Your 3D model will appear here</p>
                    <p class="text-slate-400 text-xs mt-1">Describe a part in the chat to get started</p>
                </div>

                <!-- Model Tree Panel (left side, collapsible) -->
                <div x-show="stlUrl && viewerAssemblyParts.length > 0" class="absolute top-3 left-3 z-30" x-data="{ treeOpen: true }">
                    <div class="bg-white/90 backdrop-blur rounded-lg shadow-md border border-slate-200">
                        <div class="flex items-center justify-between px-3 py-2 cursor-pointer" @click="treeOpen = !treeOpen">
                            <span class="text-[11px] font-bold text-slate-700 flex items-center gap-1.5">
                                <i class="fas fa-sitemap text-[#268BD2] text-[10px]"></i> Model Tree
                                <span class="text-[9px] text-slate-400" x-text="'(' + viewerAssemblyParts.length + ')' "></span>
                            </span>
                            <i class="fas text-[8px] text-slate-400" :class="treeOpen ? 'fa-chevron-up' : 'fa-chevron-down'"></i>
                        </div>
                        <div x-show="treeOpen" class="max-h-[300px] overflow-y-auto border-t border-slate-100 py-1">
                            <template x-for="(part, i) in viewerAssemblyParts" :key="part.index">
                                <div class="flex items-center gap-2 px-3 py-1.5 hover:bg-slate-50">
                                    <span class="w-2 h-2 rounded-full flex-shrink-0"
                                        :style="`background: hsl(${(part.index * 137.5) % 360}, 55%, 55%)`"></span>
                                    <span class="text-[11px] text-slate-700 truncate" x-text="part.name"></span>
                                </div>
                            </template>
                        </div>
                    </div>
                </div>

                <!-- Mayo-inspired Viewer Toolbar (top-left, offset when tree is open) -->
                <div x-show="stlUrl" class="absolute top-3 left-3 z-20 flex flex-col gap-2"
                    :style="viewerAssemblyParts.length > 0 ? 'top: 50px;' : 'top: 12px;'">
                    <!-- Standard Views -->
                    <div class="bg-white/90 backdrop-blur rounded-lg shadow-md border border-slate-200 p-1.5 flex gap-1">
                        <button @click="viewerSetView('iso')" title="Isometric" class="w-8 h-8 flex items-center justify-center rounded-md transition-colors" :class="viewerCurrentFace === 'iso' ? 'bg-[#268BD2] text-white' : 'text-slate-600 hover:bg-data-1-soft hover:text-[#268BD2]'">
                            <i class="fas fa-cube text-xs"></i>
                        </button>
                        <button @click="viewerSetView('front')" title="Front" class="w-8 h-8 flex items-center justify-center rounded-md transition-colors" :class="viewerCurrentFace === 'front' ? 'bg-[#268BD2] text-white' : 'text-slate-600 hover:bg-data-1-soft hover:text-[#268BD2]'">
                            <span class="text-[9px] font-bold">F</span>
                        </button>
                        <button @click="viewerSetView('back')" title="Back" class="w-8 h-8 flex items-center justify-center rounded-md transition-colors" :class="viewerCurrentFace === 'back' ? 'bg-[#268BD2] text-white' : 'text-slate-600 hover:bg-data-1-soft hover:text-[#268BD2]'">
                            <span class="text-[9px] font-bold">B</span>
                        </button>
                        <button @click="viewerSetView('top')" title="Top" class="w-8 h-8 flex items-center justify-center rounded-md transition-colors" :class="viewerCurrentFace === 'top' ? 'bg-[#268BD2] text-white' : 'text-slate-600 hover:bg-data-1-soft hover:text-[#268BD2]'">
                            <span class="text-[9px] font-bold">T</span>
                        </button>
                        <button @click="viewerSetView('bottom')" title="Bottom" class="w-8 h-8 flex items-center justify-center rounded-md transition-colors" :class="viewerCurrentFace === 'bottom' ? 'bg-[#268BD2] text-white' : 'text-slate-600 hover:bg-data-1-soft hover:text-[#268BD2]'">
                            <span class="text-[9px] font-bold">Bt</span>
                        </button>
                        <button @click="viewerSetView('left')" title="Left" class="w-8 h-8 flex items-center justify-center rounded-md transition-colors" :class="viewerCurrentFace === 'left' ? 'bg-[#268BD2] text-white' : 'text-slate-600 hover:bg-data-1-soft hover:text-[#268BD2]'">
                            <span class="text-[9px] font-bold">L</span>
                        </button>
                        <button @click="viewerSetView('right')" title="Right" class="w-8 h-8 flex items-center justify-center rounded-md transition-colors" :class="viewerCurrentFace === 'right' ? 'bg-[#268BD2] text-white' : 'text-slate-600 hover:bg-data-1-soft hover:text-[#268BD2]'">
                            <span class="text-[9px] font-bold">R</span>
                        </button>
                    </div>
                </div>

                <!-- Dimensions Info Panel (top-right) -->
                <div x-show="stlUrl" class="absolute top-3 right-3 z-20 bg-white/90 backdrop-blur rounded-lg shadow-md border border-slate-200 p-3 text-xs min-w-[200px]">
                    <div class="font-bold text-slate-700 mb-2 flex items-center gap-1.5">
                        <i class="fas fa-cube text-[#268BD2]"></i> Dimensions
                    </div>
                    <div class="space-y-1 text-slate-600">
                        <div class="flex justify-between"><span>Width (X):</span><span class="font-mono font-bold" x-text="viewerDims.x + ' mm'"></span></div>
                        <div class="flex justify-between"><span>Depth (Y):</span><span class="font-mono font-bold" x-text="viewerDims.y + ' mm'"></span></div>
                        <div class="flex justify-between"><span>Height (Z):</span><span class="font-mono font-bold" x-text="viewerDims.z + ' mm'"></span></div>
                    </div>
                </div>

                <!-- Canvas will be injected here by Three.js -->
            </div>
        </div>
    </div>
</div>
