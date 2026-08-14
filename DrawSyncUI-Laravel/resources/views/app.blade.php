<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>DrawSync | Industry 4.0 Engineering Portal</title>
    <link href="vendor/font-awesome/css/all.min.css" rel="stylesheet">
    <link rel="stylesheet" href="vendor/three-cad-viewer/three-cad-viewer.css">
    @vite(['resources/css/app.css', 'resources/js/drawsync.js'])

    <!-- Three.js importmap for GLTFLoader dynamic imports -->
    <script type="importmap">
    {
        "imports": {
            "three": "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js",
            "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"
        }
    }
    </script>

    <!-- Expose the app base URL for dynamic imports in JS modules -->
    <script>
        // Compute the base URL from the current page (works regardless of subpath)
        // The page URL is something like http://localhost/DrawSync/DrawSyncUI-Laravel/public/
        (function() {
            var path = window.location.pathname;
            // Remove any route suffix (e.g. /dms/...) to get the app root
            // The app root is the directory containing index.php
            var parts = path.split('/');
            // Find 'public' in the path and take everything up to and including it
            var publicIdx = parts.lastIndexOf('public');
            if (publicIdx >= 0) {
                window.DMS_BASE_URL = window.location.origin + parts.slice(0, publicIdx + 1).join('/') + '/';
            } else {
                // Fallback: use the directory part of the current path
                window.DMS_BASE_URL = window.location.origin + (path.endsWith('/') ? path : path.substring(0, path.lastIndexOf('/') + 1));
            }
        })();
        console.log('[DMS] Base URL:', window.DMS_BASE_URL);
        // Backend API URL from Laravel config (env-driven, no hardcoding)
        window.DRAWSYNC_API_URL = @json(config('drawsync.api_url'));
        console.log('[DMS] API URL:', window.DRAWSYNC_API_URL);
        window.threeReady = true;
        document.dispatchEvent(new CustomEvent('three-ready'));
    </script>
</head>
<body class="h-dvh flex overflow-hidden selection:bg-data-1-soft" x-data="engineeringPortal()">

    {{-- Global Sidebar --}}
    @include('components.sidebar')

    {{-- Mobile sidebar backdrop --}}
    <div x-show="sidebarOpen" @click="sidebarOpen = false"
         class="fixed inset-0 bg-black/30 z-20 md:hidden" x-transition.opacity style="display: none;"></div>

    {{-- Main Content Wrapper --}}
    <div class="flex-1 flex flex-col min-w-0 overflow-hidden bg-[#EEE8D5]">

        {{-- Global Header --}}
        @include('components.header')

        {{-- Dynamic Main Workspace --}}
        <main class="flex-1 overflow-auto relative">
            @include('modules.dashboard')
            @include('modules.workspace')
            @include('modules.projects')
            @include('modules.cad-forge')                                                                                                                                                                                       
            @include('modules.cad-viewer')
        </main>
    </div>

    {{-- Toast Notifications --}}
    <div class="fixed bottom-5 right-5 z-[100] flex flex-col gap-2.5 pointer-events-none" style="max-width: 380px;">
        <template x-for="toast in toasts" :key="toast.id">
            <div x-transition:enter="transition ease-out duration-300"
                 x-transition:enter-start="opacity-0 translate-x-8"
                 x-transition:enter-end="opacity-100 translate-x-0"
                 x-transition:leave="transition ease-in duration-200"
                 x-transition:leave-start="opacity-100 translate-x-0"
                 x-transition:leave-end="opacity-0 translate-x-8"
                 class="pointer-events-auto flex items-start gap-3 bg-white rounded-lg shadow-lg border border-slate-200/60 px-4 py-3"
                 :style="'border-left: 3px solid ' + toast.color">
                <i class="fas mt-0.5" :class="toast.icon" :style="'color:' + toast.color"></i>
                <p class="flex-1 text-[13px] text-slate-700 leading-snug" x-text="toast.message"></p>
                <button @click="dismissToast(toast.id)" class="text-slate-400 hover:text-slate-600 transition-colors flex-shrink-0">
                    <i class="fas fa-times text-[10px]"></i>
                </button>
            </div>
        </template>
    </div>

</body>
</html>
