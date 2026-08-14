<!-- MODULE: CAD Viewer (Standalone 3D Viewer — view-only) -->
<div x-show="currentModule === 'cadviewer'" class="h-full absolute inset-0 flex" style="display: none;">

    <!-- 3D Viewer Pane (Full width) -->
    <div class="flex-1 flex flex-col bg-white relative">
        @include('modules.cad-viewer-pane')
    </div>
</div>
