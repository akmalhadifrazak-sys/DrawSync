// three-cad-viewer.js — Minimal Alpine mixin for viewing STL/STEP files
// Uses three-cad-viewer.esm.js vendor library for rendering only.

// Vendor files are served from /vendor/three-cad-viewer/ and /vendor/occt/
// We import them dynamically so Vite doesn't try to bundle the 3.6MB ESM.

let _ViewerModule = null;
let _occtModule = null;
let _viewerLoadPromise = null;
let _THREE_ref = null;  // THREE.js module reference, set by fetchGLBAsShapes

// Eagerly preload the viewer ESM module so it's ready by the time
// loadSTL is first called.  The 3.6 MB module is fetched in the background.
function preloadViewerModule() {
    if (_viewerLoadPromise) return _viewerLoadPromise;
    const base = window.DMS_BASE_URL || '/';
    const url = base + 'vendor/three-cad-viewer/' + 'three-cad-viewer.esm.js';
    const dynamicImport = new Function('u', 'return import(u)');
    _viewerLoadPromise = dynamicImport(url).then(mod => {
        _ViewerModule = mod;
        return mod;
    });
    return _viewerLoadPromise;
}

// Kick off preload immediately (non-blocking)
preloadViewerModule();

async function loadViewerModule() {
    if (_ViewerModule) return _ViewerModule;
    return preloadViewerModule();
}

let _occtLoadPromise = null;

// Preload occt-import-js in the background (useful for STEP/IGES files)
function preloadOcctModule() {
    if (_occtLoadPromise) return _occtLoadPromise;
    _occtLoadPromise = new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = (window.DMS_BASE_URL || '/') + 'vendor/occt/occt-import-js.js';
        script.onload = () => {
            if (typeof window.occtimportjs === 'function') {
                window.occtimportjs().then(mod => { _occtModule = mod; resolve(mod); }).catch(reject);
            } else {
                reject(new Error('occt-import-js failed to initialize'));
            }
        };
        script.onerror = () => reject(new Error('Failed to load occt-import-js'));
        document.head.appendChild(script);
    });
    return _occtLoadPromise;
}

async function loadOcctModule() {
    if (_occtModule) return _occtModule;
    return preloadOcctModule();
}

// ─── STL Parser (binary + ASCII) ───────────────────────────────
function parseSTL(arrayBuffer) {
    const dv = new DataView(arrayBuffer);
    const numTriangles = dv.getUint32(80, true);
    const expectedBinarySize = 84 + numTriangles * 50;
    const isBinary = arrayBuffer.byteLength === expectedBinarySize;

    if (isBinary) {
        return parseBinarySTL(arrayBuffer, numTriangles);
    } else {
        const headerStr = new TextDecoder().decode(new Uint8Array(arrayBuffer, 0, Math.min(512, arrayBuffer.byteLength)));
        if (headerStr.trimStart().startsWith('solid') && headerStr.includes('facet')) {
            return parseAsciiSTL(headerStr + new TextDecoder().decode(new Uint8Array(arrayBuffer, 512)));
        }
        if (numTriangles > 0 && arrayBuffer.byteLength >= 84 + numTriangles * 50) {
            return parseBinarySTL(arrayBuffer, numTriangles);
        }
        throw new Error('Could not determine STL format');
    }
}

function parseBinarySTL(arrayBuffer, numTriangles) {
    const dv = new DataView(arrayBuffer);
    const vertices = [];
    const triangles = [];
    const normals = [];
    const vertexMap = new Map();
    let vertexCount = 0;
    let offset = 84;
    for (let i = 0; i < numTriangles; i++) {
        const nx = dv.getFloat32(offset, true);
        const ny = dv.getFloat32(offset + 4, true);
        const nz = dv.getFloat32(offset + 8, true);
        offset += 12;
        for (let j = 0; j < 3; j++) {
            const x = dv.getFloat32(offset, true);
            const y = dv.getFloat32(offset + 4, true);
            const z = dv.getFloat32(offset + 8, true);
            offset += 12;
            const key = `${x},${y},${z}`;
            let idx = vertexMap.get(key);
            if (idx === undefined) {
                idx = vertexCount++;
                vertexMap.set(key, idx);
                vertices.push(x, y, z);
                normals.push(nx, ny, nz);
            } else {
                normals[idx * 3] = (normals[idx * 3] + nx) / 2;
                normals[idx * 3 + 1] = (normals[idx * 3 + 1] + ny) / 2;
                normals[idx * 3 + 2] = (normals[idx * 3 + 2] + nz) / 2;
            }
            triangles.push(idx);
        }
        offset += 2;
    }
    return { vertices, triangles, normals };
}

function parseAsciiSTL(text) {
    const vertices = [];
    const triangles = [];
    const normals = [];
    const vertexMap = new Map();
    let vertexCount = 0;
    const lines = text.split('\n');
    let currentNormal = [0, 0, 0];
    for (let line of lines) {
        line = line.trim();
        if (line.startsWith('facet normal')) {
            const parts = line.split(/\s+/);
            currentNormal = [parseFloat(parts[2]), parseFloat(parts[3]), parseFloat(parts[4])];
        } else if (line.startsWith('vertex')) {
            const parts = line.split(/\s+/);
            const x = parseFloat(parts[1]);
            const y = parseFloat(parts[2]);
            const z = parseFloat(parts[3]);
            const key = `${x},${y},${z}`;
            let idx = vertexMap.get(key);
            if (idx === undefined) {
                idx = vertexCount++;
                vertexMap.set(key, idx);
                vertices.push(x, y, z);
                normals.push(currentNormal[0], currentNormal[1], currentNormal[2]);
            } else {
                normals[idx * 3] = (normals[idx * 3] + currentNormal[0]) / 2;
                normals[idx * 3 + 1] = (normals[idx * 3 + 1] + currentNormal[1]) / 2;
                normals[idx * 3 + 2] = (normals[idx * 3 + 2] + currentNormal[2]) / 2;
            }
            triangles.push(idx);
        }
    }
    return { vertices, triangles, normals };
}

// ─── Edge computation ──────────────────────────────────────────
function computeEdges(vertices, triangles, brepFaces) {
    const edgeKey = (a, b) => a < b ? `${a}_${b}` : `${b}_${a}`;
    const numTri = triangles.length / 3;
    // Map each triangle index to its BREP face index
    const triFace = new Array(numTri).fill(-1);
    if (brepFaces && brepFaces.length > 0) {
        for (let fi = 0; fi < brepFaces.length; fi++) {
            for (let t = brepFaces[fi].first; t <= brepFaces[fi].last; t++) {
                if (t >= 0 && t < numTri) triFace[t] = fi;
            }
        }
    }
    // Collect boundary + inter-face edges (as vertex pairs)
    const edgeSet = new Set();
    const edgeFaceMap = new Map();
    for (let i = 0; i < triangles.length; i += 3) {
        const triIdx = i / 3;
        const a = triangles[i], b = triangles[i + 1], c = triangles[i + 2];
        const fi = triFace[triIdx];
        for (const [e0, e1] of [[a, b], [b, c], [c, a]]) {
            const key = edgeKey(e0, e1);
            if (!edgeFaceMap.has(key)) edgeFaceMap.set(key, new Set());
            edgeFaceMap.get(key).add(fi);
        }
    }
    const hasBrepFaces = brepFaces && brepFaces.length > 0;
    // Count edge occurrences (how many triangles share each edge)
    const edgeOccurrence = new Map();
    // For sharp-edge detection: map each edge to the triangles that share it
    const edgeTriangles = new Map();
    // Compute face normals for each triangle (needed for sharp-edge detection)
    const triNormals = [];
    for (let i = 0; i < triangles.length; i += 3) {
        const a = triangles[i], b = triangles[i + 1], c = triangles[i + 2];
        const ax = vertices[a*3], ay = vertices[a*3+1], az = vertices[a*3+2];
        const bx = vertices[b*3], by = vertices[b*3+1], bz = vertices[b*3+2];
        const cx = vertices[c*3], cy = vertices[c*3+1], cz = vertices[c*3+2];
        const ux = bx-ax, uy = by-ay, uz = bz-az;
        const vx = cx-ax, vy = cy-ay, vz = cz-az;
        let nx = uy*vz - uz*vy;
        let ny = uz*vx - ux*vz;
        let nz = ux*vy - uy*vx;
        const len = Math.sqrt(nx*nx + ny*ny + nz*nz) || 1;
        triNormals.push([nx/len, ny/len, nz/len]);
    }
    for (let i = 0; i < triangles.length; i += 3) {
        const a = triangles[i], b = triangles[i + 1], c = triangles[i + 2];
        const triIdx = i / 3;
        for (const [e0, e1] of [[a, b], [b, c], [c, a]]) {
            const key = edgeKey(e0, e1);
            edgeOccurrence.set(key, (edgeOccurrence.get(key) || 0) + 1);
            if (!edgeTriangles.has(key)) edgeTriangles.set(key, []);
            edgeTriangles.get(key).push(triIdx);
        }
    }
    // Filter: boundary edges (count===1) or inter-face edges (STEP/IGES only)
    // For GLB/mesh files (no brepFaces), also include sharp edges where the
    // dihedral angle between two adjacent faces exceeds a threshold.
    const SHARP_EDGE_THRESHOLD = Math.cos(30 * Math.PI / 180); // 30 degrees
    for (const [key, faces] of edgeFaceMap) {
        const count = edgeOccurrence.get(key) || 0;
        if (count === 1) {
            edgeSet.add(key);
        } else if (hasBrepFaces && !faces.has(-1) && faces.size > 1) {
            edgeSet.add(key);
        } else if (!hasBrepFaces && count === 2) {
            // Sharp edge detection for mesh-only files (GLB/STL/OBJ)
            // Find the two triangles sharing this edge and compute the
            // dihedral angle between their face normals.
            const [va, vb] = key.split('_').map(Number);
            const triList = edgeTriangles.get(key);
            if (triList && triList.length === 2) {
                const n1 = triNormals[triList[0]];
                const n2 = triNormals[triList[1]];
                if (n1 && n2) {
                    const dot = n1[0]*n2[0] + n1[1]*n2[1] + n1[2]*n2[2];
                    // dot < threshold means angle > 30° → sharp edge
                    if (dot < SHARP_EDGE_THRESHOLD) {
                        edgeSet.add(key);
                    }
                }
            }
        }
    }
    // Build adjacency: for each vertex, which vertices are connected by an edge
    const adj = new Map();
    for (const key of edgeSet) {
        const [a, b] = key.split('_').map(Number);
        if (!adj.has(a)) adj.set(a, []);
        if (!adj.has(b)) adj.set(b, []);
        adj.get(a).push(b);
        adj.get(b).push(a);
    }
    // Group edges into polylines (chains of connected segments)
    const visited = new Set();
    const edges = [];
    const segmentsPerEdge = [];
    for (const key of edgeSet) {
        if (visited.has(key)) continue;
        // Start a new chain. Find an endpoint (vertex with degree 1) or any vertex.
        const [startA, startB] = key.split('_').map(Number);
        // Find a chain endpoint: walk from startA backwards
        let chainStart = startA;
        // Try to find an endpoint by walking in one direction
        let prev = -1, curr = startA;
        const walkVisited = new Set();
        while (true) {
            const neighbors = adj.get(curr) || [];
            const next = neighbors.find(n => {
                const k = edgeKey(curr, n);
                return !walkVisited.has(k) && edgeSet.has(k);
            });
            if (next === undefined) break;
            walkVisited.add(edgeKey(curr, next));
            prev = curr;
            curr = next;
        }
        chainStart = curr;
        // Now walk forward from chainStart, collecting vertices
        const chain = [chainStart];
        let walkCurr = chainStart;
        const walkVisited2 = new Set();
        while (true) {
            const neighbors = adj.get(walkCurr) || [];
            const next = neighbors.find(n => {
                const k = edgeKey(walkCurr, n);
                return !walkVisited2.has(k) && edgeSet.has(k);
            });
            if (next === undefined) break;
            walkVisited2.add(edgeKey(walkCurr, next));
            visited.add(edgeKey(walkCurr, next));
            chain.push(next);
            walkCurr = next;
        }
        // Mark remaining edges in chain as visited
        for (let i = 0; i < chain.length - 1; i++) {
            visited.add(edgeKey(chain[i], chain[i + 1]));
        }
        if (chain.length < 2) continue;
        // Output the chain as segments: each segment is 2 points (6 floats)
        // Vendor format: edges is a flat array, spe[i] * 6 floats per edge
        for (let i = 0; i < chain.length - 1; i++) {
            const v0 = chain[i], v1 = chain[i + 1];
            edges.push(
                vertices[v0 * 3], vertices[v0 * 3 + 1], vertices[v0 * 3 + 2],
                vertices[v1 * 3], vertices[v1 * 3 + 1], vertices[v1 * 3 + 2],
            );
        }
        segmentsPerEdge.push(chain.length - 1);
    }
    return { edges, segmentsPerEdge };
}

// ─── Convert mesh data to viewer shape format ──────────────────
function meshToShapes(meshData, fileName, partColor = '#6f3038') {
    const { vertices, triangles, normals } = meshData;
    const numTriangles = triangles.length / 3;
    let xmin = Infinity, xmax = -Infinity;
    let ymin = Infinity, ymax = -Infinity;
    let zmin = Infinity, zmax = -Infinity;
    for (let i = 0; i < vertices.length; i += 3) {
        if (vertices[i] < xmin) xmin = vertices[i];
        if (vertices[i] > xmax) xmax = vertices[i];
        if (vertices[i + 1] < ymin) ymin = vertices[i + 1];
        if (vertices[i + 1] > ymax) ymax = vertices[i + 1];
        if (vertices[i + 2] < zmin) zmin = vertices[i + 2];
        if (vertices[i + 2] > zmax) zmax = vertices[i + 2];
    }
    const faceTypes = [];
    const trianglesPerFace = [];
    if (meshData.brepFaces && meshData.brepFaces.length > 0) {
        for (const bf of meshData.brepFaces) {
            faceTypes.push(0);
            trianglesPerFace.push(bf.last - bf.first + 1);
        }
    } else {
        for (let i = 0; i < numTriangles; i++) {
            faceTypes.push(0);
            trianglesPerFace.push(1);
        }
    }
    const baseName = fileName.replace(/\.[^.]+$/, '');
    const { edges, segmentsPerEdge } = computeEdges(vertices, triangles, meshData.brepFaces);
    const edgeTypes = segmentsPerEdge.map(() => 0);
    return {
        version: 3,
        parts: [{
            id: `/Group/${baseName}`,
            type: 'shapes',
            subtype: 'solid',
            name: baseName,
            shape: {
                vertices: vertices,
                triangles: triangles,
                normals: normals,
                edges: edges,
                obj_vertices: vertices,
                face_types: faceTypes,
                edge_types: edgeTypes,
                triangles_per_face: trianglesPerFace,
                segments_per_edge: segmentsPerEdge,
            },
            state: [1, 1],
            color: partColor,
            alpha: 1.0,
            texture: null,
            loc: [[0, 0, 0], [0, 0, 0, 1]],
            renderback: false,
            accuracy: null,
            bb: { xmin, xmax, ymin, ymax, zmin, zmax },
        }],
        loc: [[0, 0, 0], [0, 0, 0, 1]],
        name: 'Group',
        id: '/Group',
        normal_len: 0,
        bb: { xmin, xmax, ymin, ymax, zmin, zmax },
    };
}

// ─── STEP/IGES via occt-import-js ──────────────────────────────
async function parseStepIges(arrayBuffer, ext, fileName) {
    console.log('[occt] Parsing', ext.toUpperCase(), 'file, size:', arrayBuffer.byteLength, 'bytes');
    const occt = await loadOcctModule();
    console.log('[occt] Module loaded, calling Read' + (ext.startsWith('step') || ext === 'stp' ? 'Step' : 'Iges') + 'File...');
    const fileBuffer = new Uint8Array(arrayBuffer);
    // Tessellation parameters: linearDeflection controls how closely the
    // tessellated mesh follows the original surface; angularDeflection controls
    // how many segments are used for curved surfaces. These values give a
    // good balance of quality and performance for most CAD models.
    const params = {
        linearDeflection: 0.1,
        angularDeflection: 0.5,
    };
    let result;
    try {
        if (ext === 'step' || ext === 'stp') {
            result = occt.ReadStepFile(fileBuffer, params);
        } else if (ext === 'iges' || ext === 'igs') {
            result = occt.ReadIgesFile(fileBuffer, params);
        }
    } catch(e) {
        throw new Error('occt-import-js threw error parsing ' + ext.toUpperCase() + ': ' + e.message);
    }
    if (!result) {
        throw new Error('occt-import-js returned null for ' + ext.toUpperCase() + ' file');
    }
    if (!result.success) {
        throw new Error('Failed to parse ' + ext.toUpperCase() + ' file: ' + (result.error || 'unknown error'));
    }
    console.log('[occt] Parse succeeded, meshes:', result.meshes?.length || 0);
    return occtResultToShapes(result, fileName);
}

function occtResultToShapes(result, fileName) {
    const meshes = result.meshes || [];
    if (meshes.length === 0) throw new Error('No meshes found in file');
    const parts = [];
    let xmin = Infinity, xmax = -Infinity;
    let ymin = Infinity, ymax = -Infinity;
    let zmin = Infinity, zmax = -Infinity;
    for (let i = 0; i < meshes.length; i++) {
        const mesh = meshes[i];
        const pos = mesh.attributes.position.array;
        const norm = mesh.attributes.normal ? mesh.attributes.normal.array : null;
        const idx = mesh.index ? mesh.index.array : null;
        let mxmin = Infinity, mxmax = -Infinity;
        let mymin = Infinity, mymax = -Infinity;
        let mzmin = Infinity, mzmax = -Infinity;
        for (let j = 0; j < pos.length; j += 3) {
            if (pos[j] < xmin) xmin = pos[j];
            if (pos[j] > xmax) xmax = pos[j];
            if (pos[j + 1] < ymin) ymin = pos[j + 1];
            if (pos[j + 1] > ymax) ymax = pos[j + 1];
            if (pos[j + 2] < zmin) zmin = pos[j + 2];
            if (pos[j + 2] > zmax) zmax = pos[j + 2];
            if (pos[j] < mxmin) mxmin = pos[j];
            if (pos[j] > mxmax) mxmax = pos[j];
            if (pos[j + 1] < mymin) mymin = pos[j + 1];
            if (pos[j + 1] > mymax) mymax = pos[j + 1];
            if (pos[j + 2] < mzmin) mzmin = pos[j + 2];
            if (pos[j + 2] > mzmax) mzmax = pos[j + 2];
        }
        let triangles;
        if (idx) {
            triangles = Array.from(idx);
        } else {
            triangles = [];
            for (let j = 0; j < pos.length / 3; j++) triangles.push(j);
        }
        let normals = norm || new Array(pos.length).fill(0);
        let brepFaces = null;
        if (mesh.brep_faces && mesh.brep_faces.length > 0) {
            brepFaces = mesh.brep_faces.map(bf => ({ first: bf.first, last: bf.last }));
        }
        let color = '#a8b8c8';
        if (mesh.color) {
            const r = Math.round(mesh.color[0] * 255);
            const g = Math.round(mesh.color[1] * 255);
            const b = Math.round(mesh.color[2] * 255);
            color = `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`;
        } else {
            // Assign distinct colors per part for better visual distinction
            const palette = [
                '#5b9bd5', // blue
                '#70ad47', // green
                '#ffc000', // amber
                '#ed7d31', // orange
                '#a5a5a5', // gray
                '#264478', // dark blue
                '#9e480e', // dark orange
                '#636363', // dark gray
                '#997300', // dark amber
                '#43682b', // dark green
            ];
            color = palette[i % palette.length];
        }
        const meshName = mesh.name || `Part_${i}`;
        const safeId = meshName.replace(/[.\[\]:]/g, '_');
        const numTriangles = triangles.length / 3;
        const faceTypes = [];
        const trianglesPerFace = [];
        if (brepFaces) {
            for (const bf of brepFaces) {
                faceTypes.push(0);
                trianglesPerFace.push(bf.last - bf.first + 1);
            }
        } else {
            for (let j = 0; j < numTriangles; j++) {
                faceTypes.push(0);
                trianglesPerFace.push(1);
            }
        }
        const vertArr = Array.from(pos);
        const { edges, segmentsPerEdge } = computeEdges(vertArr, triangles, brepFaces);
        const edgeTypes = segmentsPerEdge.map(() => 0);
        parts.push({
            id: `/Group/${safeId}`,
            type: 'shapes',
            subtype: 'solid',
            name: meshName,
            shape: {
                vertices: vertArr,
                triangles: triangles,
                normals: Array.from(normals),
                edges: edges,
                obj_vertices: vertArr,
                face_types: faceTypes,
                edge_types: edgeTypes,
                triangles_per_face: trianglesPerFace,
                segments_per_edge: segmentsPerEdge,
            },
            state: [1, 1],
            color: color,
            alpha: 1.0,
            texture: null,
            loc: [[0, 0, 0], [0, 0, 0, 1]],
            renderback: false,
            accuracy: null,
            bb: { xmin: mxmin, xmax: mxmax, ymin: mymin, ymax: mymax, zmin: mzmin, zmax: mzmax },
        });
    }
    const baseName = fileName.replace(/\.[^.]+$/, '');
    return {
        version: 3,
        parts: parts,
        loc: [[0, 0, 0], [0, 0, 0, 1]],
        name: 'Group',
        id: '/Group',
        normal_len: 0,
        bb: { xmin, xmax, ymin, ymax, zmin, zmax },
    };
}

// ─── Fetch assembly parts manifest and load each part STL ──────
function assemblyPartColor(name, index) {
    const key = String(name || '').toLowerCase();
    // These names are based on the actual CATPart geometry: Gear_1 is the
    // large internal ring, Middle_Gear is the small brass sun gear, while the
    // carrier and repeated Support components are the dark red mechanism.
    if (key.includes('middle') || key.includes('sun')) {
        return '#a08b2d'; // brass/gold center gear
    }
    if (key.includes('gear_1') || key.includes('ring') || key.includes('union')) {
        return '#3f4147'; // graphite-gray outer ring
    }
    return '#6f3038'; // dark red-brown carrier, gears, and shafts
}

// ─── Fetch GLB and convert to shapes for three-cad-viewer ───
// This loads a GLB file (from the backend /dms/preview/{id}/glb endpoint),
// parses it with Three.js GLTFLoader, traverses the scene graph, and
// converts each mesh into a "shapes" part that the three-cad-viewer can
// render with full measurement / explode / clip support.
async function fetchGLBAsShapes(glbUrl, fileName) {
    // Load Three.js and GLTFLoader via importmap (bare specifiers resolved
    // by the browser, not bundled by Vite).  We use new Function() to hide
    // the dynamic import from Vite's static analysis — otherwise Vite strips
    // the @vite-ignore comment during minification and tries to resolve 'three'
    // as an npm package, which fails or drops the import entirely.
    const dynamicImport = new Function('u', 'return import(u)');
    console.log('[fetchGLBAsShapes] importing three.js...');
    const THREE = await dynamicImport('three');
    _THREE_ref = THREE;  // Store for post-render quality enhancements
    console.log('[fetchGLBAsShapes] importing GLTFLoader...');
    const GLTFModule = await dynamicImport('three/addons/loaders/GLTFLoader.js');
    const GLTFLoader = GLTFModule.GLTFLoader;
    console.log('[fetchGLBAsShapes] fetching GLB from', glbUrl);

    const resp = await fetch(glbUrl);
    console.log('[fetchGLBAsShapes] GLB response:', resp.status, resp.statusText);
    if (!resp.ok) {
        // Try to read the error detail from the JSON response body
        let detail = '';
        try {
            const errBody = await resp.json();
            detail = errBody.detail || errBody.message || '';
        } catch (e) { /* not JSON */ }
        const err = new Error(`Failed to fetch GLB: HTTP ${resp.status}${detail ? ' — ' + detail : ''}`);
        err.status = resp.status;
        err.detail = detail;
        throw err;
    }
    const arrayBuffer = await resp.arrayBuffer();
    console.log('[fetchGLBAsShapes] GLB size:', arrayBuffer.byteLength, 'bytes');

    const loader = new GLTFLoader();
    const gltf = await new Promise((resolve, reject) => {
        loader.parse(arrayBuffer, '', resolve, reject);
    });
    console.log('[fetchGLBAsShapes] GLTF parsed, scene:', !!gltf.scene);

    // Phase 1: Extract raw mesh data from the GLTF scene into plain arrays.
    // We do NOT use any THREE classes inside the traverse callback to avoid
    // minifier temporal dead zone issues. We manually apply the world matrix
    // to each vertex using plain arithmetic.
    gltf.scene.updateMatrixWorld(true);

    const rawMeshes = [];
    let xmin = Infinity, xmax = -Infinity;
    let ymin = Infinity, ymax = -Infinity;
    let zmin = Infinity, zmax = -Infinity;

    gltf.scene.traverse((obj) => {
        if (!obj.isMesh) return;
        const geom = obj.geometry;
        if (!geom || !geom.attributes.position) return;

        const posAttr = geom.attributes.position;
        const index = geom.index;
        const normalAttr = geom.attributes.normal;
        const colorAttr = geom.attributes.color || geom.attributes.COLOR_0;

        // Get world matrix elements (4x4 matrix stored as Float64Array)
        const m = obj.matrixWorld.elements;
        // m is column-major: m[0..3] = col0, m[4..7] = col1, m[8..11] = col2, m[12..15] = col3
        // Transform: v' = M * v  (v as homogeneous [x,y,z,1])
        // v'.x = m[0]*x + m[4]*y + m[8]*z  + m[12]
        // v'.y = m[1]*x + m[5]*y + m[9]*z  + m[13]
        // v'.z = m[2]*x + m[6]*y + m[10]*z + m[14]

        const vertices = [];
        const normals = [];
        for (let i = 0; i < posAttr.count; i++) {
            const x = posAttr.array[i * 3];
            const y = posAttr.array[i * 3 + 1];
            const z = posAttr.array[i * 3 + 2];
            const wx = m[0]*x + m[4]*y + m[8]*z  + m[12];
            const wy = m[1]*x + m[5]*y + m[9]*z  + m[13];
            const wz = m[2]*x + m[6]*y + m[10]*z + m[14];
            vertices.push(wx, wy, wz);
            if (wx < xmin) xmin = wx; if (wx > xmax) xmax = wx;
            if (wy < ymin) ymin = wy; if (wy > ymax) ymax = wy;
            if (wz < zmin) zmin = wz; if (wz > zmax) zmax = wz;

            if (normalAttr) {
                // Normal transform: use upper-left 3x3 inverse-transpose
                // For uniform scale, just use the 3x3 part and normalize
                const nx = normalAttr.array[i * 3];
                const ny = normalAttr.array[i * 3 + 1];
                const nz = normalAttr.array[i * 3 + 2];
                const wnx = m[0]*nx + m[4]*ny + m[8]*nz;
                const wny = m[1]*nx + m[5]*ny + m[9]*nz;
                const wnz = m[2]*nx + m[6]*ny + m[10]*nz;
                const len = Math.sqrt(wnx*wnx + wny*wny + wnz*wnz) || 1;
                normals.push(wnx/len, wny/len, wnz/len);
            } else {
                normals.push(0, 0, 0);
            }
        }

        // Build triangle index array
        let triangles;
        if (index) {
            triangles = Array.from(index.array);
        } else {
            triangles = [];
            for (let i = 0; i < posAttr.count; i++) triangles.push(i);
        }

        // Get part name
        let partName = obj.name || '';
        if (!partName) {
            let parent = obj.parent;
            while (parent && !parent.name) parent = parent.parent;
            partName = parent ? parent.name : `Part_${rawMeshes.length}`;
        }
        // Sanitize the name for use in the viewer's path ID — dots, brackets,
        // and colons break the path resolution used by measurement tools.
        partName = partName.replace(/[.\[\]:]/g, '_');

        // Get color from vertex colors (COLOR_0) or material
        let partColor = '#a8b0bc';
        if (colorAttr && colorAttr.count > 0 && colorAttr.itemSize >= 3) {
            const r = colorAttr.array[0];
            const g = colorAttr.array[1];
            const b = colorAttr.array[2];
            const ri = r <= 1.0 ? Math.round(r * 255) : Math.round(r);
            const gi = g <= 1.0 ? Math.round(g * 255) : Math.round(g);
            const bi = b <= 1.0 ? Math.round(b * 255) : Math.round(b);
            partColor = `#${ri.toString(16).padStart(2,'0')}${gi.toString(16).padStart(2,'0')}${bi.toString(16).padStart(2,'0')}`;
        } else if (obj.material && obj.material.color) {
            const r = Math.round(obj.material.color.r * 255);
            const g = Math.round(obj.material.color.g * 255);
            const b = Math.round(obj.material.color.b * 255);
            partColor = `#${r.toString(16).padStart(2,'0')}${g.toString(16).padStart(2,'0')}${b.toString(16).padStart(2,'0')}`;
        }

        rawMeshes.push({ vertices, normals, triangles, partName, partColor });
    });

    if (rawMeshes.length === 0) {
        throw new Error('No meshes found in GLB');
    }

    // Phase 2: Process each raw mesh into a shapes part (outside traverse)
    const parts = [];
    const nodeNames = [];

    for (const raw of rawMeshes) {
        const { vertices, normals, triangles, partName, partColor } = raw;
        nodeNames.push(partName);

        // Deduplicate vertices
        const vertexMap = new Map();
        const dedupedVerts = [];
        const dedupedNormals = [];
        let vertCount = 0;
        const remap = new Array(vertices.length / 3);
        for (let i = 0; i < vertices.length / 3; i++) {
            const key = `${vertices[i*3]},${vertices[i*3+1]},${vertices[i*3+2]}`;
            if (!vertexMap.has(key)) {
                vertexMap.set(key, vertCount);
                dedupedVerts.push(vertices[i*3], vertices[i*3+1], vertices[i*3+2]);
                dedupedNormals.push(normals[i*3], normals[i*3+1], normals[i*3+2]);
                vertCount++;
            }
            remap[i] = vertexMap.get(key);
        }
        const dedupedTriangles = triangles.map(idx => remap[idx]);

        // Compute face normals if the GLB didn't include them
        let hasRealNormals = false;
        for (let i = 0; i < dedupedNormals.length; i++) {
            if (Math.abs(dedupedNormals[i]) > 0.001) { hasRealNormals = true; break; }
        }
        if (!hasRealNormals) {
            const computedNormals = new Array(dedupedVerts.length).fill(0);
            for (let i = 0; i < dedupedTriangles.length; i += 3) {
                const a = dedupedTriangles[i] * 3;
                const b = dedupedTriangles[i + 1] * 3;
                const c = dedupedTriangles[i + 2] * 3;
                const abx = dedupedVerts[b] - dedupedVerts[a];
                const aby = dedupedVerts[b+1] - dedupedVerts[a+1];
                const abz = dedupedVerts[b+2] - dedupedVerts[a+2];
                const acx = dedupedVerts[c] - dedupedVerts[a];
                const acy = dedupedVerts[c+1] - dedupedVerts[a+1];
                const acz = dedupedVerts[c+2] - dedupedVerts[a+2];
                const nx = aby * acz - abz * acy;
                const ny = abz * acx - abx * acz;
                const nz = abx * acy - aby * acx;
                const len = Math.sqrt(nx*nx + ny*ny + nz*nz) || 1;
                const fnx = nx / len, fny = ny / len, fnz = nz / len;
                computedNormals[a] = fnx; computedNormals[a+1] = fny; computedNormals[a+2] = fnz;
                computedNormals[b] = fnx; computedNormals[b+1] = fny; computedNormals[b+2] = fnz;
                computedNormals[c] = fnx; computedNormals[c+1] = fny; computedNormals[c+2] = fnz;
            }
            for (let i = 0; i < dedupedNormals.length; i++) dedupedNormals[i] = computedNormals[i];
        }

        // Per-part bounding box
        let pxmin = Infinity, pxmax = -Infinity;
        let pymin = Infinity, pymax = -Infinity;
        let pzmin = Infinity, pzmax = -Infinity;
        for (let i = 0; i < dedupedVerts.length; i += 3) {
            if (dedupedVerts[i] < pxmin) pxmin = dedupedVerts[i];
            if (dedupedVerts[i] > pxmax) pxmax = dedupedVerts[i];
            if (dedupedVerts[i+1] < pymin) pymin = dedupedVerts[i+1];
            if (dedupedVerts[i+1] > pymax) pymax = dedupedVerts[i+1];
            if (dedupedVerts[i+2] < pzmin) pzmin = dedupedVerts[i+2];
            if (dedupedVerts[i+2] > pzmax) pzmax = dedupedVerts[i+2];
        }

        // Compute edges
        const { edges, segmentsPerEdge } = computeEdges(dedupedVerts, dedupedTriangles, null);
        const edgeTypes = segmentsPerEdge.map(() => 0);
        const numTri = dedupedTriangles.length / 3;
        const faceTypes = new Array(numTri).fill(0);
        const trianglesPerFace = new Array(numTri).fill(1);

        parts.push({
            id: `/Group/${partName}`,
            type: 'shapes',
            subtype: 'solid',
            name: partName,
            shape: {
                vertices: dedupedVerts,
                triangles: dedupedTriangles,
                normals: dedupedNormals,
                edges: edges,
                obj_vertices: dedupedVerts,
                face_types: faceTypes,
                edge_types: edgeTypes,
                triangles_per_face: trianglesPerFace,
                segments_per_edge: segmentsPerEdge,
            },
            state: [1, 1],
            color: partColor,
            alpha: 1.0,
            texture: null,
            loc: [[0, 0, 0], [0, 0, 0, 1]],
            renderback: false,
            accuracy: null,
            bb: { xmin: pxmin, xmax: pxmax, ymin: pymin, ymax: pymax, zmin: pzmin, zmax: pzmax },
        });
    }
    console.log('[fetchGLBAsShapes] done:', parts.length, 'parts, rawMeshes:', rawMeshes.length,
                'bb:', { xmin, xmax, ymin, ymax, zmin, zmax });
    return {
        version: 3,
        parts: parts,
        loc: [[0, 0, 0], [0, 0, 0, 1]],
        name: 'Group',
        id: '/Group',
        normal_len: 0,
        bb: { xmin, xmax, ymin, ymax, zmin, zmax },
    };
}

async function fetchAssemblyParts(assemblyUrl, fileName) {
    const resp = await fetch(assemblyUrl);
    if (!resp.ok) {
        let detail = '';
        try { const err = await resp.json(); detail = err.detail || ''; } catch (e) {}
        throw new Error(detail || `Failed to fetch assembly: HTTP ${resp.status}`);
    }
    const manifest = await resp.json();
    const parts = manifest.parts || [];
    if (parts.length === 0) {
        throw new Error('Assembly has no parts');
    }

    // Fetch all part STLs in parallel, parse each, and convert to shapes
    const promises = parts.map(async (part, index) => {
        try {
            const stlResp = await fetch(part.stl_url);
            if (!stlResp.ok) return null;
            const buf = await stlResp.arrayBuffer();
            const meshData = parseSTL(buf);
            // Convert to shapes with the part name as the file name
            const shapes = meshToShapes(
                meshData,
                part.name + '.stl',
                assemblyPartColor(part.name, index),
            );
            return shapes;
        } catch (e) {
            console.warn('[assembly] Failed to load part', part.name, e);
            return null;
        }
    });

    const results = await Promise.all(promises);

    // Merge all parts from each shapes object into one combined shapes object
    const allParts = [];
    let xmin = Infinity, xmax = -Infinity, ymin = Infinity, ymax = -Infinity;
    let zmin = Infinity, zmax = -Infinity;

    for (const shapes of results) {
        if (!shapes || !shapes.parts) continue;
        for (const part of shapes.parts) {
            allParts.push(part);
        }
        if (shapes.bb) {
            if (shapes.bb.xmin < xmin) xmin = shapes.bb.xmin;
            if (shapes.bb.xmax > xmax) xmax = shapes.bb.xmax;
            if (shapes.bb.ymin < ymin) ymin = shapes.bb.ymin;
            if (shapes.bb.ymax > ymax) ymax = shapes.bb.ymax;
            if (shapes.bb.zmin < zmin) zmin = shapes.bb.zmin;
            if (shapes.bb.zmax > zmax) zmax = shapes.bb.zmax;
        }
    }

    if (allParts.length === 0) {
        throw new Error('No part STLs could be loaded');
    }

    return {
        version: 3,
        parts: allParts,
        loc: [[0, 0, 0], [0, 0, 0, 1]],
        name: 'Group',
        id: '/Group',
        normal_len: 0,
        bb: { xmin, xmax, ymin, ymax, zmin, zmax },
    };
}

// ─── Fetch a file from URL and convert to shapes ───────────────
async function fetchAndConvert(url, fileName) {
    let ext = fileName.split('.').pop().toLowerCase();
    // The /dms/preview/{id} endpoint always returns STL regardless of original format
    if (!['stl', 'step', 'stp', 'iges', 'igs', 'obj', 'ply'].includes(ext)) {
        ext = 'stl';
    }
    const resp = await fetch(url);
    if (!resp.ok) {
        // Try to extract a helpful error message from the backend
        let detail = '';
        try { const err = await resp.json(); detail = err.detail || ''; } catch (e) { /* not JSON */ }
        throw new Error(detail || `Failed to fetch ${url}: HTTP ${resp.status}`);
    }
    const arrayBuffer = await resp.arrayBuffer();

    if (ext === 'stl') {
        const meshData = parseSTL(arrayBuffer);
        return meshToShapes(meshData, fileName);
    } else if (ext === 'step' || ext === 'stp' || ext === 'iges' || ext === 'igs') {
        return await parseStepIges(arrayBuffer, ext, fileName);
    } else if (ext === 'obj' || ext === 'ply') {
        // For OBJ/PLY, try STL-like mesh parsing as fallback
        const meshData = parseSTL(arrayBuffer);
        return meshToShapes(meshData, fileName);
    }
    throw new Error(`Unsupported file extension: ${ext}`);
}

// ─── Alpine Mixin ──────────────────────────────────────────────
// Minimal viewer: load STL/STEP, render, basic view controls only.
// Viewer instances are stored in closure variables to avoid Alpine's
// reactive Proxy breaking the vendor's structuredClone().
export function stlViewerMixin() {
    let _viewer = null;
    let _display = null;
    let _loading = false;
    let _resizeHandler = null;
    let _stlLoadRetries = 0;
    let _cvExplodeData = null;

    // ── Measure modes (Mayo-style) ──
    const _cvMeasureModes = {
        vertex:            { label: 'Vertex Position',           tool: 'properties', filter: 'Vertex', hint: 'Click a vertex to measure its XYZ position.',              centerDistance: false },
        circle_center:     { label: 'Circle Center',             tool: 'properties', filter: 'Edge',   hint: 'Click a circular edge to measure its center point.',      centerDistance: false },
        circle_diameter:   { label: 'Circle Diameter',           tool: 'properties', filter: 'Edge',   hint: 'Click a circular edge to measure its diameter.',          centerDistance: false },
        min_distance:      { label: 'Minimum Distance',          tool: 'distance',   filter: 'All',    hint: 'Pick two shapes to measure minimum distance between them.', centerDistance: false },
        center_distance:   { label: 'Center Distance',           tool: 'distance',   filter: 'All',    hint: 'Pick two shapes to measure center-to-center distance.',  centerDistance: true  },
        angle:             { label: 'Angle',                     tool: 'distance',   filter: 'Edge',   hint: 'Pick two edges to measure the angle between them.',       centerDistance: false },
        length:            { label: 'Length',                    tool: 'properties', filter: 'Edge',   hint: 'Click an edge to measure its length.',                    centerDistance: false },
        area:              { label: 'Area',                      tool: 'properties', filter: 'Face',   hint: 'Click a face to measure its surface area.',               centerDistance: false },
        bounding_box:      { label: 'Bounding Box',              tool: 'properties', filter: 'All',    hint: 'Click a component to measure its bounding box.',          centerDistance: false },
    };

    const _cvUnitFactors = { mm: 1, cm: 0.1, m: 0.001, in: 1/25.4, ft: 1/304.8, yd: 1/914.4 };
    const _cvAreaFactors = { mm: 1, cm: 0.01, m: 0.000001, in: 1/645.16, ft: 1/92903.04, yd: 1/836127.36 };
    const _cvVolumeFactors = { mm: 1, cm: 0.001, m: 1e-9, in: 1/16387.064, ft: 1/28316846.592, yd: 1/764554857.984 };
    const _cvLengthKeys = new Set(['distance', 'length', 'radius', 'diameter']);
    const _cvAreaKeys = new Set(['area']);
    const _cvVolumeKeys = new Set(['volume']);

    return {
        // ── UI-facing viewer state ──
        viewerCurrentFace: 'iso',
        viewerDims: { x: 0, y: 0, z: 0, volume: 0 },
        viewerAssemblyParts: [],
        viewerAssemblySearch: '',
        viewerSelectedPartIndex: null,

        // View options
        viewerAxesVisible: false,
        viewerGridXY: false,
        viewerGridXZ: false,
        viewerGridYZ: false,
        viewerOrtho: true,

        // Cutting plane
        cvClipX: false,
        cvClipY: false,
        cvClipZ: false,
        cvClipXValue: 50,
        cvClipYValue: 50,
        cvClipZValue: 50,
        cvClipIntersection: false,

        // Explode
        cvExplodeActive: false,
        cvExplodeFactor: 0,

        // Measure
        cvMeasureActive: null,
        cvMeasureResults: '',
        cvMeasureType: 'vertex',
        cvMeasureUnit: 'mm',
        cvMeasureHint: '',
        cvMeasureTable: null,
        _cvLastMeasureResponse: null,
        _cvActiveMeasureTool: null,
        _cvOrigDistanceHandleSelection: null,
        _cvLastPickedPoint: null,
        _cvOrigHandleSelectedObj: null,

        // Panel visibility toggles
        cvPanelModelTree: false,
        cvPanelView: false,
        cvPanelMeasure: false,
        cvPanelClip: false,
        cvPanelExplode: false,

        // Accessor for external modules
        get _tcvViewer() { return _viewer; },
        get _tcvDisplay() { return _display; },
        _tcvDisposeViewer() {
            if (_viewer) {
                _viewer.hasAnimationLoop = false;
                _viewer.continueAnimation = false;
                _viewer.dispose();
                _viewer = null;
            }
            _display = null;
            if (_resizeHandler) {
                window.removeEventListener('resize', _resizeHandler);
                _resizeHandler = null;
            }
        },

        _msg(content) {
            if (this.currentModule === 'cadviewer') {
                this.cadViewerMessages.push({ role: 'system', content });
            } else {
                this.cadMessages.push({ role: 'system', content });
            }
        },

        // ── Core: load STL / STEP file into the viewer ──────
        // fileNameOverride lets callers specify the true filename/extension
        // when the URL itself doesn't carry one (e.g. API endpoints like
        // /dms/file/{id} that serve raw bytes without a file extension).
        async loadSTL(url, containerId = 'threejs-container', fileNameOverride = null) {
            return this._loadInternal(url, containerId, fileNameOverride, null);
        },

        // ── Core: load assembly (multiple part STLs) into the viewer ──
        // assemblyUrl returns JSON: { parts: [{name, stl_url}, ...] }
        async loadAssembly(assemblyUrl, containerId = 'threejs-container', fileNameOverride = null) {
            return this._loadInternal(assemblyUrl, containerId, fileNameOverride, 'assembly');
        },

        // ── Core: load GLB via three-cad-viewer (full feature support) ──
        // Fetches the GLB from the backend, parses it with GLTFLoader,
        // converts to the shapes format, and renders with three-cad-viewer.
        // This gives ALL files (CATPart, SLDPRT, assemblies, etc.) access
        // to measurement, explode, clip, and other viewer features.
        async loadGLBAssembly(glbUrl, containerId = 'threejs-container', fileNameOverride = null) {
            // Route through _loadInternal with 'glb' mode so we get the
            // full three-cad-viewer with all tools (measure, explode, clip).
            return this._loadInternal(glbUrl, containerId, fileNameOverride, 'glb');
        },

        async _loadInternal(url, containerId, fileNameOverride, mode) {
            const isAssemblyMode = mode === 'assembly';
            const isGlbMode = mode === 'glb';
            if (_loading) {
                console.warn('[three-cad-viewer] Already loading, aborting');
                return;
            }
            _loading = true;

            const container = document.getElementById(containerId);
            if (!container) {
                console.error('[three-cad-viewer] Container not found:', containerId);
                this._msg('\u274C 3D Viewer: container element not found.');
                _loading = false;
                return;
            }

            if (container.clientWidth === 0 || container.clientHeight === 0) {
                _stlLoadRetries++;
                if (_stlLoadRetries > 60) {
                    _stlLoadRetries = 0;
                    this._msg('\u274C 3D Viewer: container has zero size after retries.');
                    _loading = false;
                    return;
                }
                // Use setTimeout(5) instead of requestAnimationFrame for faster polling
                // Preserve the original mode (single vs assembly) on retry
                setTimeout(() => this._loadInternal(url, containerId, fileNameOverride, mode), 5);
                return;
            }
            _stlLoadRetries = 0;

            try {
                const fileName = fileNameOverride || url.split('/').pop();
                this._msg('\uD83C\uDFA8 3D Viewer: loading ' + fileName + '...');

                // Start fetching + parsing the file IN PARALLEL with loading
                // the viewer module and setting up the Display/Viewer.  This
                // hides network latency behind module import + DOM setup.
                let shapesPromise;
                if (isGlbMode) {
                    // GLB mode: fetch GLB, parse with GLTFLoader, convert to shapes
                    shapesPromise = fetchGLBAsShapes(url, fileName);
                } else if (isAssemblyMode) {
                    // Assembly mode: fetch JSON manifest, then fetch each part STL
                    shapesPromise = fetchAssemblyParts(url, fileName);
                } else {
                    shapesPromise = fetchAndConvert(url, fileName);
                }

                // For STEP/IGES, also preload the occt WASM module early.
                const ext = fileName.split('.').pop().toLowerCase();
                if (['step', 'stp', 'iges', 'igs'].includes(ext)) {
                    preloadOcctModule();
                }

                const { Viewer, Display } = await loadViewerModule();

                if (_viewer) {
                    _viewer.hasAnimationLoop = false;
                    _viewer.continueAnimation = false;
                    _viewer.dispose();
                    _viewer = null;
                }

                const displayOptions = {
                    cadWidth: container.clientWidth,
                    height: container.clientHeight,
                    treeWidth: 1,
                    theme: 'browser',
                    pinning: false,
                    keymap: { shift: 'shiftKey', ctrl: 'ctrlKey', meta: 'metaKey', alt: 'altKey' },
                    newTreeBehavior: true,
                    measureTools: true,
                    selectTool: true,
                    explodeTool: true,
                    zscaleTool: false,
                    zebraTool: false,
                    studioTool: false,
                    glass: false,
                    tools: false,
                };

                // Technical CAD/STP-style shading: orthographic, matte faces,
                // restrained lighting, and strong model edges rather than a
                // glossy/game-render appearance.
                const renderOptions = {
                    ambientIntensity: 0.7,
                    directIntensity: 1.35,
                    metalness: 0.0,
                    roughness: 0.85,
                    edgeColor: 0x000000,
                    defaultOpacity: 1.0,
                    normalLen: 0,
                };

                // eDrawings/CATIA assembly STL exports are Y-up (the stacking/
                // rotation axis of the mechanism runs along Y, confirmed by
                // per-slice radius profiling of the exported geometry), while
                // STEP/IGES files parsed via occt-import-js use the standard
                // Z-up CAD convention. Using the wrong "up" axis makes the
                // vendor library's default isometric camera look nearly
                // straight down the model's real axis, producing a confusing
                // "end-on" view instead of a proper 3/4 perspective.
                const viewerOptions = {
                    ortho: true,
                    ticks: 5,
                    timeit: false,
                    rotateSpeed: 1.0,
                    zoomSpeed: 1.0,
                    panSpeed: 1.0,
                    collapse: 1,
                    axes: false,
                    axes0: false,
                    grid: [false, false, false],
                    blackEdges: true,
                    control: 'trackball',
                    up: 'Z',
                };

                // Remove only a previous vendor viewer instance. Keep the Alpine
                // empty-state/upload prompt in the container so closing the model
                // can reveal it again for the next file selection.
                container.querySelectorAll('.tcv_cad_viewer').forEach(el => el.remove());
                _display = new Display(container, displayOptions);

                // Hide the vendor's own built-in toolbar (view cube, F/B/T/Bt/L/R,
                // axes/grid buttons) and the tree/clip/material side panel — we
                // use our own minimal set of custom overlay controls instead.
                for (const cls of ['tcv_cad_toolbar', 'tcv_cad_navigation']) {
                    const els = container.querySelectorAll('.' + cls);
                    els.forEach(el => { el.style.display = 'none'; });
                }

                const self = this;
                const nc = (change) => {
                    if (!change) return;
                    // Capture explode state changes
                    if (change.explode !== undefined) {
                        self.cvExplodeActive = !!change.explode;
                    }
                    // Capture ortho changes
                    if (change.ortho !== undefined) {
                        self.viewerOrtho = !!change.ortho;
                    }
                };
                _viewer = new Viewer(_display, displayOptions, nc);
                window.__tcvViewer = _viewer; // TEMP DEBUG: remove after clipping issue resolved

                // ── Intercept measurement responses ──
                // The vendor renders results into its own hidden DOM panels.
                // We capture the response here, convert units, and push the
                // data into Alpine reactive state so the overlay panel can
                // display it.
                const origHandleBackendResponse = _viewer.handleBackendResponse.bind(_viewer);

                // ── Circle fitting for circle_center / circle_diameter modes ──
                // occt-import-js doesn't provide edge_types, so all edges have
                // geomType=0 (Line). The vendor only fits circles when geomType
                // === 1 (Circle). We intercept answerMeasurement to try fitting
                // a circle to the picked edge's polyline ourselves.
                const origAnswerMeasurement = _viewer.cadTools.answerMeasurement.bind(_viewer.cadTools);
                _viewer.cadTools.answerMeasurement = function(payload) {
                    if (Array.isArray(payload) && payload.length === 2 &&
                        (self.cvMeasureType === 'circle_center' || self.cvMeasureType === 'circle_diameter')) {
                        const path = String(payload[0]);
                        const provider = _viewer.meshBackend?.getProvider?.();
                        const geom = provider?.resolve?.(path);
                        if (geom && geom.topo === 'edge' && Array.isArray(geom.positions)) {
                            const circ = self._cvFitCircle(geom.positions);
                            if (circ) {
                                const response = {
                                    type: 'backend_response',
                                    subtype: 'tool_response',
                                    tool_type: 'PropertiesMeasurement',
                                    meshBased: true,
                                    shape_type: 'Edge',
                                    geom_type: 'Circle',
                                    refpoint: circ.center,
                                    result: [{
                                        center: circ.center,
                                        radius: circ.radius,
                                        diameter: 2 * circ.radius,
                                    }],
                                };
                                _viewer.handleBackendResponse(response);
                                return;
                            }
                        }
                    }
                    return origAnswerMeasurement(payload);
                };

                _viewer.handleBackendResponse = function(response) {
                    if (response && response.tool_type) {
                        // For vertex mode: replace the entire response with a synthetic
                        // one that only contains the exact clicked 3D point.
                        if (self.cvMeasureType === 'vertex') {
                            if (self._cvLastPickedPoint) {
                                const pt = self._cvLastPickedPoint;
                                response = {
                                    type: 'backend_response',
                                    subtype: 'tool_response',
                                    tool_type: 'PropertiesMeasurement',
                                    meshBased: true,
                                    shape_type: 'Point',
                                    geom_type: 'Point',
                                    refpoint: [pt.x, pt.y, pt.z],
                                    result: [{ xyz: [pt.x, pt.y, pt.z] }],
                                };
                            }
                        }
                        // For circle_center / circle_diameter: override refpoint with the
                        // fitted circle center so the 3D measurement line points to the
                        // actual circle center, not the edge centroid.
                        if ((self.cvMeasureType === 'circle_center' || self.cvMeasureType === 'circle_diameter') &&
                            Array.isArray(response.result)) {
                            for (const g of response.result) {
                                if (g && Array.isArray(g.center)) {
                                    response.refpoint = g.center;
                                    break;
                                }
                            }
                        }
                        self._cvLastMeasureResponse = response;
                        const converted = self._cvConvertMeasureResponse(response);
                        self._cvRenderMeasureResponse(converted);
                        // Still call original so vendor's internal state stays consistent
                        // (e.g. measurement lines in 3D scene)
                        origHandleBackendResponse(converted);
                        return;
                    }
                    origHandleBackendResponse(response);
                };

                // Hide vendor's own measurement panels permanently.
                // Panel.show(true) sets style.display='inline-block' which would
                // override a simple display:none. We monkey-patch the show method
                // on both panels to prevent them from becoming visible.
                try {
                    const dp = _viewer.display?.distanceMeasurementPanel;
                    const pp = _viewer.display?.propertiesMeasurementPanel;
                    if (dp) { dp.style.display = 'none'; dp.style.setProperty('display', 'none', 'important'); }
                    if (pp) { pp.style.display = 'none'; pp.style.setProperty('display', 'none', 'important'); }
                    // Also monkey-patch the Panel.show methods so the vendor can't
                    // re-display them after a measurement completes.
                    if (_viewer.cadTools?.distanceMeasurement?.panel) {
                        _viewer.cadTools.distanceMeasurement.panel.show = () => {};
                    }
                    if (_viewer.cadTools?.propertiesMeasurement?.panel) {
                        _viewer.cadTools.propertiesMeasurement.panel.show = () => {};
                    }
                    // Also patch the display-level show methods
                    if (_viewer.display?.showDistancePanel) {
                        _viewer.display.showDistancePanel = () => {};
                    }
                    if (_viewer.display?.showPropertiesPanel) {
                        _viewer.display.showPropertiesPanel = () => {};
                    }
                } catch(e) { console.warn('[measure] panel hide error:', e); }

                // Await the shapes that were fetched in parallel above
                const shapes = await shapesPromise;
                if (!shapes || !shapes.parts || shapes.parts.length === 0) {
                    throw new Error('No shapes to render');
                }
                _viewer.render(shapes, renderOptions, viewerOptions);
                // ── Quality enhancements (applied after render) ──
                // Use the vendor's own API to set background and edge colors.
                // Manually setting scene.background or material colors gets
                // overwritten by the vendor's render loop (EnvironmentManager
                // re-applies background every frame, and Display re-applies
                // edgeColor from its internal state).
                try {
                    const rdr = _viewer.renderer;
                    if (rdr) {
                        // Keep the neutral, flatter CAD viewport appearance.
                        rdr.toneMapping = 0;
                        rdr.toneMappingExposure = 1.0;

                        // 2. Supersampling — force pixel ratio to at least 2x
                        const targetPixelRatio = Math.max(2, window.devicePixelRatio || 1);
                        rdr.setPixelRatio(targetPixelRatio);
                        rdr.setSize(container.clientWidth, container.clientHeight);

                        // 3. Enable shadow maps for depth
                        try {
                            rdr.shadowMap.enabled = true;
                            rdr.shadowMap.type = 2; // PCFSoftShadowMap
                        } catch(e) {}
                    }

                    // 4. Set light background — the vendor's EnvironmentManager only
                    //    manages background when Studio mode is active. When Studio is
                    //    NOT active, scene.background is null and the renderer defaults
                    //    to black. We set a solid light color directly. This persists
                    //    because the vendor doesn't overwrite it when Studio is off.
                    try {
                        const scene = _viewer.rendered?.scene;
                        if (scene && _THREE_ref) {
                            // Solid light gray background — clean, professional CAD look
                            scene.background = new _THREE_ref.Color(0xf0f0f0);
                        }
                        // Also set the renderer clear color as a fallback
                        if (rdr) rdr.setClearColor(0xf0f0f0, 1);
                    } catch(bgErr) {
                        console.warn('[three-cad-viewer] background set failed:', bgErr);
                    }

                    // 5. Ensure edges are black — blackEdges: true is already set in
                    //    viewerOptions, but also call the vendor API to be sure.
                    try {
                        if (_viewer.setBlackEdges) {
                            _viewer.setBlackEdges(true, false);
                        }
                    } catch(edgeErr) {
                        console.warn('[three-cad-viewer] edge color set failed:', edgeErr);
                    }

                    // 6. Boost existing lights for better visibility
                    try {
                        const scene = _viewer.rendered?.scene;
                        if (scene) {
                            scene.traverse(obj => {
                                if (obj.isLight && obj.isAmbientLight) {
                                    obj.intensity = 0.75;
                                }
                                if (obj.isLight && obj.isDirectionalLight) {
                                    obj.position.set(-4, 6, 5);
                                    obj.intensity = 0.9;
                                }
                            });
                        }
                    } catch(lightErr) {
                        console.warn('[three-cad-viewer] light setup skipped:', lightErr);
                    }

                    // 7. Trigger a redraw via the vendor's update method
                    try {
                        if (_viewer.update) _viewer.update(true, false);
                    } catch(e) {}
                } catch (qErr) {
                    console.warn('[three-cad-viewer] quality enhancement skipped:', qErr);
                }

                // Force the renderer to fill the full container dimensions.
                // Must be called AFTER render() — the viewer requires a
                // rendered scene before allowing resize operations.
                if (_viewer.resizeCadView) {
                    _viewer.resizeCadView(container.clientWidth, 0, container.clientHeight, true);
                }

                // The vendor's automatic assembly view looks almost straight
                // down the Y axis for this CATProduct, making the three shafts
                // overlap into a flat trefoil. Start CATProduct assemblies at
                // the same useful 3/4 perspective as the reference CAD view.
                // This only changes the initial camera; trackball controls
                // remain available for the user to rotate afterward.
                if ((isAssemblyMode || isGlbMode) && shapes.bb && _viewer.rendered?.camera) {
                    try {
                        const cam = _viewer.rendered.camera.getCamera();
                        const bb = shapes.bb;
                        const cx = (bb.xmin + bb.xmax) / 2;
                        const cy = (bb.ymin + bb.ymax) / 2;
                        const cz = (bb.zmin + bb.zmax) / 2;
                        const dx = bb.xmax - bb.xmin;
                        const dy = bb.ymax - bb.ymin;
                        const dz = bb.zmax - bb.zmin;
                        const distance = Math.max(dx, dy, dz) * 2.15;
                        cam.up.set(0, 1, 0);
                        cam.position.set(
                            cx + distance * 0.78,
                            cy + distance * 0.62,
                            cz + distance * 0.78,
                        );
                        cam.lookAt(cx, cy, cz);
                        cam.updateProjectionMatrix();
                        _viewer.renderer.render(_viewer.rendered.scene, cam);
                    } catch (cameraErr) {
                        console.warn('[three-cad-viewer] assembly camera setup skipped:', cameraErr);
                    }
                }

                if (shapes.bb) {
                    const bb = shapes.bb;
                    this.viewerDims = {
                        x: Math.round((bb.xmax - bb.xmin) * 100) / 100,
                        y: Math.round((bb.ymax - bb.ymin) * 100) / 100,
                        z: Math.round((bb.zmax - bb.zmin) * 100) / 100,
                        volume: 0,
                    };
                }

                if (shapes.parts && shapes.parts.length > 1) {
                    this.viewerAssemblyParts = shapes.parts.map((p, i) => ({
                        name: p.name || `Part_${i + 1}`,
                        index: i,
                        visible: true,
                    }));
                    this.viewerAssemblySearch = '';
                    this.viewerSelectedPartIndex = null;
                } else {
                    this.viewerAssemblyParts = [];
                    this.viewerAssemblySearch = '';
                    this.viewerSelectedPartIndex = null;
                }

                this.viewerCurrentFace = 'iso';

                // Reset all panel/feature states for the new file
                this.cvPanelModelTree = false; this.cvPanelView = false;
                this.cvPanelMeasure = false; this.cvPanelClip = false; this.cvPanelExplode = false;
                this.cvClipX = false; this.cvClipY = false; this.cvClipZ = false;
                this.cvClipXValue = 50; this.cvClipYValue = 50; this.cvClipZValue = 50;
                this.cvClipIntersection = false;
                this.cvExplodeActive = false; this.cvExplodeFactor = 0;
                this.cvMeasureActive = null; this.cvMeasureResults = '';
                this.cvMeasureType = 'vertex'; this.cvMeasureUnit = 'mm';
                this.cvMeasureHint = ''; this.cvMeasureTable = null;
                this._cvLastMeasureResponse = null; this._cvActiveMeasureTool = null;
                this._cvOrigDistanceHandleSelection = null;
                this._cvLastPickedPoint = null;
                this._cvOrigHandleSelectedObj = null;
                this.viewerAxesVisible = false; this.viewerGridXY = false;
                this.viewerGridXZ = false; this.viewerGridYZ = false;

                this._msg('\uD83C\uDF89 3D model rendered. Drag to rotate.');

                if (!_resizeHandler) {
                    _resizeHandler = () => {
                        if (_viewer && container.clientWidth > 0) {
                            if (_viewer.resizeCadView) {
                                _viewer.resizeCadView(container.clientWidth, 0, container.clientHeight, true);
                            } else if (_viewer.resize) {
                                _viewer.resize(container.clientWidth, container.clientHeight);
                            }
                            // Re-apply supersampling pixel ratio after resize,
                            // since the vendor's resize may reset it to 1.
                            try {
                                const rdr = _viewer.renderer;
                                if (rdr) {
                                    const targetPixelRatio = Math.max(2, window.devicePixelRatio || 1);
                                    if (rdr.getPixelRatio() !== targetPixelRatio) {
                                        rdr.setPixelRatio(targetPixelRatio);
                                        rdr.setSize(container.clientWidth, container.clientHeight);
                                    }
                                }
                            } catch (e) { /* no-op */ }
                        }
                    };
                    window.addEventListener('resize', _resizeHandler);
                }

            } catch (err) {
                console.error('[three-cad-viewer] load error:', err);

                // ── Fallback for STEP/IGES: try client-side occt-import-js ──
                // If the backend GLB conversion fails (or backend is down),
                // attempt to fetch the raw file and parse it with occt-import-js
                // in the browser.
                const _ext = fileName.split('.').pop().toLowerCase();
                if (isGlbMode && ['step', 'stp', 'iges', 'igs'].includes(_ext)) {
                    const fileIdMatch = url.match(/\/dms\/preview\/(\d+)/);
                    const fileId = fileIdMatch ? fileIdMatch[1] : null;
                    if (fileId) {
                        const apiBase = (typeof API_BASE !== 'undefined' ? API_BASE :
                            (window.DRAWSYNC_API_URL || 'http://127.0.0.1:8100'));
                        const rawUrl = `${apiBase}/dms/file/${fileId}`;
                        console.log('[three-cad-viewer] STEP/IGES GLB failed, trying occt-import-js fallback:', rawUrl);
                        try {
                            const fallbackShapes = await fetchAndConvert(rawUrl, fileName);
                            if (fallbackShapes && fallbackShapes.parts && fallbackShapes.parts.length > 0) {
                                console.log('[three-cad-viewer] occt-import-js fallback succeeded, rendering...');
                                _viewer.render(fallbackShapes, renderOptions, viewerOptions);
                                // Re-apply quality enhancements
                                try {
                                    const rdr = _viewer.renderer;
                                    if (rdr) {
                                        rdr.toneMapping = 0;
                                        rdr.toneMappingExposure = 1.0;
                                        const targetPixelRatio = Math.max(2, window.devicePixelRatio || 1);
                                        rdr.setPixelRatio(targetPixelRatio);
                                        rdr.setSize(container.clientWidth, container.clientHeight);
                                    }
                                    const scene = _viewer.rendered?.scene;
                                    if (scene && _THREE_ref) {
                                        scene.background = new _THREE_ref.Color(0xf0f0f0);
                                    }
                                    if (rdr) rdr.setClearColor(0xf0f0f0, 1);
                                    if (_viewer.setBlackEdges) _viewer.setBlackEdges(true, false);
                                    if (_viewer.update) _viewer.update(true, false);
                                } catch(qErr) { console.warn('[three-cad-viewer] fallback quality enhancement skipped:', qErr); }

                                if (_viewer.resizeCadView) {
                                    _viewer.resizeCadView(container.clientWidth, 0, container.clientHeight, true);
                                }
                                if (fallbackShapes.bb) {
                                    const bb = fallbackShapes.bb;
                                    this.viewerDims = {
                                        x: Math.round((bb.xmax - bb.xmin) * 100) / 100,
                                        y: Math.round((bb.ymax - bb.ymin) * 100) / 100,
                                        z: Math.round((bb.zmax - bb.zmin) * 100) / 100,
                                        volume: 0,
                                    };
                                }
                                if (fallbackShapes.parts && fallbackShapes.parts.length > 1) {
                                    this.viewerAssemblyParts = fallbackShapes.parts.map((p, i) => ({
                                        name: p.name || `Part_${i + 1}`,
                                        index: i,
                                        visible: true,
                                    }));
                                } else {
                                    this.viewerAssemblyParts = [];
                                }
                                this.viewerCurrentFace = 'iso';
                                this._msg('\uD83C\uDFA9 3D model rendered (occt-import-js fallback). Drag to rotate.');
                                _loading = false;
                                return;
                            }
                        } catch (fallbackErr) {
                            console.error('[three-cad-viewer] occt-import-js fallback also failed:', fallbackErr);
                        }
                    }
                }

                // Fall back to showing a rendered PNG image (like PDF viewer style)
                // instead of an error box. The backend renders a large isometric
                // PNG from the cached STL preview.
                const container = document.getElementById(containerId);
                if (container) {
                    // Clear any previous error divs
                    container.querySelectorAll('.cv-error-fallback, .tcv_cad_viewer').forEach(el => el.remove());

                    // Extract file_id from the URL (e.g. /dms/preview/102/glb → 102)
                    const fileIdMatch = url.match(/\/dms\/preview\/(\d+)/);
                    const fileId = fileIdMatch ? fileIdMatch[1] : null;

                    if (fileId) {
                        const imgUrl = `${typeof API_BASE !== 'undefined' ? API_BASE : 'http://127.0.0.1:8100'}/dms/preview-image/${fileId}`;
                        const wrapper = document.createElement('div');
                        wrapper.className = 'cv-error-fallback';
                        wrapper.style.cssText = 'position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;background:#f0f0f0;z-index:50;';

                        // Status text
                        const status = document.createElement('div');
                        status.style.cssText = 'color:#64748B;font-size:12px;margin-bottom:8px;font-family:sans-serif;';
                        status.textContent = 'Loading preview image...';
                        wrapper.appendChild(status);

                        // Image element
                        const img = document.createElement('img');
                        img.style.cssText = 'max-width:90%;max-height:80%;object-fit:contain;border-radius:8px;box-shadow:0 4px 12px rgba(0,0,0,0.1);background:white;';
                        img.alt = 'CAD Preview';
                        img.onload = () => {
                            status.textContent = 'Preview image (3D viewer unavailable)';
                        };
                        img.onerror = () => {
                            // If even the image fails, show the error message
                            wrapper.innerHTML = '';
                            let userMsg = err.message || 'Unknown error';
                            const errDiv = document.createElement('div');
                            errDiv.style.cssText = 'position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);background:#fee;color:#c00;padding:16px 24px;border-radius:8px;font-size:13px;font-family:sans-serif;z-index:100;text-align:center;max-width:80%;';
                            errDiv.innerHTML = '<b>3D Viewer Error</b><br/>' + userMsg + '<br/><small>Check console for details</small>';
                            wrapper.appendChild(errDiv);
                        };
                        img.src = imgUrl;
                        wrapper.appendChild(img);
                        container.appendChild(wrapper);
                    } else {
                        // No file ID — show error message
                        let userMsg = err.message || 'Unknown error';
                        const errDiv = document.createElement('div');
                        errDiv.style.cssText = 'position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);background:#fee;color:#c00;padding:16px 24px;border-radius:8px;font-size:13px;font-family:sans-serif;z-index:100;text-align:center;max-width:80%;';
                        errDiv.innerHTML = '<b>3D Viewer Error</b><br/>' + userMsg + '<br/><small>Check console for details</small>';
                        container.appendChild(errDiv);
                    }
                }
                this._msg('\u26A0\uFE0F 3D Viewer: fell back to image preview');
            } finally {
                _loading = false;
            }
        },

        // ── Standard view methods ────────────────────────────
        viewerSetView(face) {
            if (!_viewer) return;
            // The vendor library uses 'rear' instead of 'back' as the
            // direction key; keep 'back' in our own UI state so button
            // highlighting (viewerCurrentFace === 'back') still works.
            const vendorFace = face === 'back' ? 'rear' : face;
            try {
                if (_viewer.presetCamera) {
                    _viewer.presetCamera(vendorFace);
                } else if (_display && _display.setView) {
                    _display.setView(vendorFace);
                }
                this.viewerCurrentFace = face;
            } catch (err) {
                console.warn('[three-cad-viewer] viewerSetView skipped: viewer not ready yet.');
            }
        },

        viewerReset() {
            if (!_viewer) return;
            try {
                if (_viewer.reset) {
                    _viewer.reset();
                } else if (_display && _display.setView) {
                    _display.setView('iso');
                }
                this.viewerCurrentFace = 'iso';
            } catch (err) {
                console.warn('[three-cad-viewer] viewerReset skipped: viewer not ready yet.');
            }
        },

        // ── View Options ─────────────────────────────────────
        viewerToggleAxes() {
            if (!_viewer) return;
            this.viewerAxesVisible = !this.viewerAxesVisible;
            try { _viewer.setAxes(this.viewerAxesVisible); } catch(e) {}
        },

        viewerToggleGrid(plane) {
            if (!_viewer) return;
            if (plane === 'xy') this.viewerGridXY = !this.viewerGridXY;
            else if (plane === 'xz') this.viewerGridXZ = !this.viewerGridXZ;
            else if (plane === 'yz') this.viewerGridYZ = !this.viewerGridYZ;
            try { _viewer.setGrids(this.viewerGridXY, this.viewerGridXZ, this.viewerGridYZ); } catch(e) {}
        },

        viewerToggleOrtho() {
            if (!_viewer) return;
            this.viewerOrtho = !this.viewerOrtho;
            try { _viewer.setOrtho(this.viewerOrtho); } catch(e) {}
        },

        // ── Model Tree ───────────────────────────────────────
        filteredViewerAssemblyParts() {
            const query = (this.viewerAssemblySearch || '').trim().toLowerCase();
            if (!query) return this.viewerAssemblyParts;
            return this.viewerAssemblyParts.filter(part => (part.name || '').toLowerCase().includes(query));
        },

        _cvPartGroups(part) {
            const groups = _viewer?.nestedGroup?.groups || _viewer?.rendered?.nestedGroup?.groups;
            if (!groups || !part) return [];
            const name = (part.name || '').toLowerCase();
            return Object.entries(groups).filter(([path, group]) => {
                if (!group || group.isObjectGroup === undefined) return false;
                const pathLower = path.toLowerCase();
                return pathLower.includes(name) || pathLower.includes(`part_${part.index + 1}`);
            }).map(([, group]) => group);
        },

        _cvSetPartVisible(part, visible) {
            this._cvPartGroups(part).forEach(group => {
                if (typeof group.setShapeVisible === 'function') group.setShapeVisible(visible);
                if (typeof group.setEdgesVisible === 'function') group.setEdgesVisible(visible);
            });
            part.visible = visible;
        },

        viewerTogglePart(partIndex) {
            if (!_viewer) return;
            const part = this.viewerAssemblyParts.find(p => p.index === partIndex);
            if (!part) return;
            try {
                this._cvSetPartVisible(part, part.visible === false);
                _viewer.update && _viewer.update();
            } catch(e) { console.warn('[viewer] togglePart error:', e); }
        },

        viewerToggleAllParts(visible) {
            if (!_viewer) return;
            this.viewerAssemblyParts.forEach(part => this._cvSetPartVisible(part, visible));
            try { _viewer.update && _viewer.update(); } catch(e) {}
        },

        viewerIsolatePart(partIndex) {
            if (!_viewer) return;
            const selected = this.viewerAssemblyParts.find(p => p.index === partIndex);
            if (!selected) return;
            const isolate = this.viewerAssemblyParts.some(p => p.visible !== false && p.index !== partIndex);
            this.viewerAssemblyParts.forEach(part => this._cvSetPartVisible(part, !isolate || part.index === partIndex));
            this.viewerSelectedPartIndex = isolate ? partIndex : null;
            try { _viewer.update && _viewer.update(); } catch(e) {}
            if (isolate) this.viewerZoomToPart(partIndex);
        },

        viewerZoomToPart(partIndex) {
            if (!_viewer || !_THREE_ref) return;
            const part = this.viewerAssemblyParts.find(p => p.index === partIndex);
            if (!part) return;
            const objects = this._cvPartGroups(part);
            if (!objects.length) return;
            try {
                const box = new _THREE_ref.Box3();
                objects.forEach(object => box.expandByObject(object));
                if (box.isEmpty()) return;
                const center = box.getCenter(new _THREE_ref.Vector3());
                const size = box.getSize(new _THREE_ref.Vector3());
                const radius = Math.max(size.x, size.y, size.z, 1) * 1.25;
                const camera = _viewer.rendered?.camera?.getCamera?.();
                if (!camera) return;
                const direction = camera.position.clone().sub(center).normalize();
                camera.position.copy(center.clone().add(direction.multiplyScalar(radius * 2.2)));
                camera.lookAt(center);
                camera.updateProjectionMatrix();
                this.viewerSelectedPartIndex = partIndex;
                _viewer.renderer?.render(_viewer.rendered.scene, camera);
            } catch(e) { console.warn('[viewer] zoomToPart error:', e); }
        },

        // ── Cutting Plane ────────────────────────────────────
        // Based on the original repo's api-test.html pattern

        // Directly traverse the live scene graph and force every material's
        // clippingPlanes + needsUpdate, then force a render. This bypasses
        // nestedGroup.groups (which does not appear to cover every rendered
        // mesh in this embedding) and was empirically verified to reliably
        // make clipping visible, whereas relying solely on
        // nestedGroup.setClipPlanes()/_viewer.update() was not sufficient.
        _cvForceApplyClipping() {
            if (!_viewer || !_viewer.rendered || !_viewer.rendered.scene) return;
            const planes = _viewer.clipping?.clipPlanes;
            if (!planes) return;
            let count = 0;
            _viewer.rendered.scene.traverse((obj) => {
                if (!obj.isMesh || !obj.material) return;
                const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
                mats.forEach((m) => {
                    // Skip stencil/helper materials (frontStencil, backStencil, etc.)
                    // that are part of the clipping cap rendering infrastructure.
                    if (m.type === 'MeshBasicMaterial' && m.clippingPlanes && m.clippingPlanes.length <= 1) return;
                    m.clippingPlanes = planes;
                    m.needsUpdate = true;
                    count++;
                });
            });
            try {
                if (_viewer.renderer && _viewer.rendered.camera) {
                    _viewer.renderer.render(_viewer.rendered.scene, _viewer.rendered.camera.getCamera());
                }
            } catch (e) { console.warn('[viewer] force apply clipping render error:', e); }
            return count;
        },

        _cvEnableClipping() {
            // Each call in its own try/catch so one failure doesn't block the rest
            try { if (_viewer.setActiveTab) _viewer.setActiveTab('clip'); } catch (e) { console.warn('[viewer] setActiveTab error:', e); }
            try { if (_viewer.setLocalClipping) _viewer.setLocalClipping(true); } catch (e) { console.warn('[viewer] setLocalClipping error:', e); }
            try { if (_viewer.clipping && _viewer.clipping.setVisible) _viewer.clipping.setVisible(true); } catch (e) { console.warn('[viewer] clipping.setVisible error:', e); }
            try { if (_viewer.nestedGroup && _viewer.nestedGroup.setBackVisible) _viewer.nestedGroup.setBackVisible(true); } catch (e) { console.warn('[viewer] setBackVisible error:', e); }
            try {
                if (_viewer.clipping && _viewer.nestedGroup) {
                    _viewer.nestedGroup.setClipPlanes(_viewer.clipping.clipPlanes);
                }
            } catch (e) { console.warn('[viewer] setClipPlanes error:', e); }
            try { if (_viewer.update) _viewer.update(true, false); } catch (e) { console.warn('[viewer] update error:', e); }
            const forcedCount = this._cvForceApplyClipping();
            // Deep debug: inspect clip planes and first few materials
            try {
                const cp = _viewer.clipping?.clipPlanes;
                if (cp) {
                }
                const groups = _viewer.nestedGroup?.groups;
                if (groups) {
                    let count = 0;
                    for (const path in groups) {
                        const g = groups[path];
                        if (g && g.front && g.front.material) {
                            const m = g.front.material;
                            if (++count >= 3) break;
                        }
                    }
                }
            } catch(e) { console.warn('[_cvEnableClipping] debug error:', e); }
        },

        _cvDisableClipping() {
            const gs = _viewer.gridSize || 100;
            const half = gs / 2;
            for (let i = 0; i < 3; i++) {
                try { _viewer.setClipSlider(i, half); } catch(e) {}
            }
            try { if (_viewer.setLocalClipping) _viewer.setLocalClipping(false); } catch (e) {}
            try { if (_viewer.clipping && _viewer.clipping.setVisible) _viewer.clipping.setVisible(false); } catch (e) {}
            try { if (_viewer.nestedGroup && _viewer.nestedGroup.setBackVisible) _viewer.nestedGroup.setBackVisible(false); } catch (e) {}
            try { if (_viewer.setActiveTab) _viewer.setActiveTab('tree'); } catch (e) {}
        },

        viewerToggleClip(axis) {
            if (!_viewer) return;
            const idx = axis === 'x' ? 0 : axis === 'y' ? 1 : 2;
            const stateKey = `cvClip${axis.toUpperCase()}`;
            const valKey = `cvClip${axis.toUpperCase()}Value`;
            this[stateKey] = !this[stateKey];
            try {
                const anyActive = this.cvClipX || this.cvClipY || this.cvClipZ;
                if (anyActive) {
                    this._cvEnableClipping();
                } else {
                    this._cvDisableClipping();
                }
                const gs = _viewer.gridSize || 100;
                const half = gs / 2;
                if (this[stateKey]) {
                    // Map UI 0-100 to vendor range -half to +half
                    // 0 = fully clipped, 50 = center (half cut), 100 = no clipping
                    const mapped = (this[valKey] - 50) / 50 * half;
                    // Use setClipSlider to position the cut
                    _viewer.setClipSlider(idx, mapped);
                    // Debug: check plane state AFTER setClipSlider
                    try {
                        const cp = _viewer.clipping?.clipPlanes?.[idx];
                        if (cp) {
                        }
                    } catch(e) {}
                    if (_viewer.update) _viewer.update(true, false);
                    const forcedCount = this._cvForceApplyClipping();
                } else {
                    // Disable: push to edge (no clipping)
                    _viewer.setClipSlider(idx, half);
                }
            } catch(e) { console.warn('[viewer] toggleClip error:', e); }
        },

        viewerSetClipValue(axis, value) {
            if (!_viewer) return;
            const idx = axis === 'x' ? 0 : axis === 'y' ? 1 : 2;
            const valKey = `cvClip${axis.toUpperCase()}Value`;
            this[valKey] = Number(value);
            try {
                // Map UI 0-100 to vendor range -half to +half
                const gs = _viewer.gridSize || 100;
                const half = gs / 2;
                const mapped = (this[valKey] - 50) / 50 * half;
                _viewer.setClipSlider(idx, mapped);
                this._cvForceApplyClipping();
            } catch(e) {}
        },

        viewerToggleClipIntersection() {
            if (!_viewer) return;
            this.cvClipIntersection = !this.cvClipIntersection;
            try {
                _viewer.setClipIntersection(this.cvClipIntersection);
                this._cvForceApplyClipping();
            } catch(e) {}
        },

        viewerResetClip() {
            if (!_viewer) return;
            this.cvClipX = false; this.cvClipY = false; this.cvClipZ = false;
            this.cvClipXValue = 50; this.cvClipYValue = 50; this.cvClipZValue = 50;
            this.cvClipIntersection = false;
            try {
                _viewer.resetClip();
                this._cvDisableClipping();
                this._cvForceApplyClipping();
            } catch(e) {}
        },

        // ── Exploded View ────────────────────────────────────
        // Custom implementation that traverses ALL groups in nestedGroup.groups
        // (including CompoundGroups and ObjectGroups with empty bounding boxes
        // that the vendor's explode() skips).  Positions are manipulated directly
        // instead of going through the animation system.

        _cvExplodeEnable() {
            if (!_viewer?.rendered?.nestedGroup?.rootGroup) return;
            const ng = _viewer.rendered.nestedGroup;
            ng.rootGroup.updateMatrixWorld(true);

            // Calculate assembly bounding box, center, and diagonal
            let cx = 0, cy = 0, cz = 0;
            let assemblyDiag = 1;
            try {
                const bb = ng.boundingBox();
                cx = (bb.min.x + bb.max.x) / 2;
                cy = (bb.min.y + bb.max.y) / 2;
                cz = (bb.min.z + bb.max.z) / 2;
                const dx = bb.max.x - bb.min.x;
                const dy = bb.max.y - bb.min.y;
                const dz = bb.max.z - bb.min.z;
                assemblyDiag = Math.sqrt(dx * dx + dy * dy + dz * dz);
                if (assemblyDiag < 0.001) assemblyDiag = 1;
            } catch(e) {
                console.warn('[explode] bbox error, using origin:', e);
            }

            // Uniform displacement magnitude — proportional to model size.
            // At factor=1 (100%), each part moves 0.5 * assemblyDiag.
            const uniformMagnitude = assemblyDiag * 0.5;

            // Helper: compute world-space bounding box of an object by
            // examining all child geometries (meshes AND edge lines).
            function computeWorldBBox(obj) {
                let minX = Infinity, minY = Infinity, minZ = Infinity;
                let maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;
                let found = false;
                obj.traverse((child) => {
                    if (!child.geometry) return;
                    child.updateMatrixWorld();
                    const g = child.geometry;
                    if (!g.boundingBox) g.computeBoundingBox();
                    if (!g.boundingBox || g.boundingBox.min.x === Infinity) return;
                    const bbMin = g.boundingBox.min.clone();
                    const bbMax = g.boundingBox.max.clone();
                    bbMin.applyMatrix4(child.matrixWorld);
                    bbMax.applyMatrix4(child.matrixWorld);
                    if (bbMin.x < minX) minX = bbMin.x;
                    if (bbMin.y < minY) minY = bbMin.y;
                    if (bbMin.z < minZ) minZ = bbMin.z;
                    if (bbMax.x > maxX) maxX = bbMax.x;
                    if (bbMax.y > maxY) maxY = bbMax.y;
                    if (bbMax.z > maxZ) maxZ = bbMax.z;
                    found = true;
                });
                if (!found) return null;
                return {
                    minX, minY, minZ, maxX, maxY, maxZ,
                    cx: (minX + maxX) / 2,
                    cy: (minY + maxY) / 2,
                    cz: (minZ + maxZ) / 2,
                };
            }

            // Helper: compute local-space direction from assembly center to
            // part center.  The direction is computed in world space, then
            // converted to the group's parent local space (since group.position
            // is in parent-local coordinates, not world space).
            // This matches the reference implementation's approach.
            let dirCounter = 0;
            function computeLocalDirection(group, partBBox) {
                const wdx = partBBox.cx - cx;
                const wdy = partBBox.cy - cy;
                const wdz = partBBox.cz - cz;

                // Convert world-space direction to parent's local space
                // by using the same technique as the reference:
                // set group.position to the world delta, use parent.worldToLocal,
                // then subtract the origin's local position.
                const tmpX = group.position.x, tmpY = group.position.y, tmpZ = group.position.z;

                group.position.set(wdx, wdy, wdz);
                if (group.parent) group.parent.worldToLocal(group.position);
                const lx = group.position.x, ly = group.position.y, lz = group.position.z;

                group.position.set(0, 0, 0);
                if (group.parent) group.parent.worldToLocal(group.position);
                const ox = group.position.x, oy = group.position.y, oz = group.position.z;

                group.position.set(tmpX, tmpY, tmpZ);

                let vx = lx - ox, vy = ly - oy, vz = lz - oz;
                let mag = Math.sqrt(vx * vx + vy * vy + vz * vz);

                if (mag < 1e-6) {
                    // Part is at the exact center — assign a deterministic
                    // direction based on a counter so co-located parts
                    // don't all move in the same direction.
                    const axes = [
                        [1, 0, 0], [-1, 0, 0],
                        [0, 1, 0], [0, -1, 0],
                        [0, 0, 1], [0, 0, -1],
                    ];
                    const axis = axes[dirCounter % axes.length];
                    dirCounter++;
                    return { dx: axis[0], dy: axis[1], dz: axis[2] };
                }

                return { dx: vx / mag, dy: vy / mag, dz: vz / mag };
            }

            // Collect ObjectGroups to explode.
            // Use isObjectGroup check (like the reference) instead of
            // !isCompoundGroup — more precise and catches edge cases.
            const data = [];
            let skippedCompound = 0, skippedOther = 0, emptyBbox = 0;
            for (const id in ng.groups) {
                const group = ng.groups[id];
                if (!group || !group.position) { skippedOther++; continue; }
                if (!group.isObjectGroup) { skippedCompound++; continue; }

                const partBBox = computeWorldBBox(group);
                if (!partBBox) { emptyBbox++; continue; }

                const dir = computeLocalDirection(group, partBBox);

                data.push({
                    obj: group,
                    id: id,
                    origX: group.position.x,
                    origY: group.position.y,
                    origZ: group.position.z,
                    offX: dir.dx * uniformMagnitude,
                    offY: dir.dy * uniformMagnitude,
                    offZ: dir.dz * uniformMagnitude,
                });
            }

            _cvExplodeData = data;
            const trackedObjs = new Set(data.map(d => d.obj));

            // ── Second pass: traverse the full scene graph to find any
            // groups with geometry that weren't in nestedGroup.groups.
            let extraCount = 0;
            const rootGroup = ng.rootGroup;
            if (rootGroup) {
                rootGroup.traverse((obj) => {
                    if (!obj.position) return;
                    if (trackedObjs.has(obj)) return;
                    if (obj.isCompoundGroup) return;
                    if (obj === rootGroup) return;

                    // Check if this object has any geometry children
                    let hasGeom = false;
                    obj.traverse((child) => {
                        if (child.geometry) hasGeom = true;
                    });
                    if (!hasGeom) return;

                    // Skip if any ancestor is already tracked
                    let ancestorTracked = false;
                    let p = obj.parent;
                    while (p) {
                        if (trackedObjs.has(p)) { ancestorTracked = true; break; }
                        p = p.parent;
                    }
                    if (ancestorTracked) return;

                    const partBBox = computeWorldBBox(obj);
                    if (!partBBox) return;

                    const dir = computeLocalDirection(obj, partBBox);

                    data.push({
                        obj: obj,
                        id: obj.name || '(untracked)',
                        origX: obj.position.x,
                        origY: obj.position.y,
                        origZ: obj.position.z,
                        offX: dir.dx * uniformMagnitude,
                        offY: dir.dy * uniformMagnitude,
                        offZ: dir.dz * uniformMagnitude,
                    });
                    trackedObjs.add(obj);
                    extraCount++;
                });
            }
            data.forEach(d => {
            });
        },

        _cvExplodeApply(factor) {
            if (!_cvExplodeData) return;
            // factor is 0-1, applied directly to the uniform offset
            for (const d of _cvExplodeData) {
                d.obj.position.x = d.origX + d.offX * factor;
                d.obj.position.y = d.origY + d.offY * factor;
                d.obj.position.z = d.origZ + d.offZ * factor;
            }
            try {
                if (_viewer.update) {
                    _viewer.update(true, true);
                } else if (_viewer.renderer && _viewer.rendered.camera) {
                    _viewer.renderer.render(_viewer.rendered.scene, _viewer.rendered.camera.getCamera());
                }
            } catch(e) { console.warn('[explode] render error:', e); }
        },

        _cvExplodeDisable() {
            if (!_cvExplodeData) return;
            for (const d of _cvExplodeData) {
                d.obj.position.x = d.origX;
                d.obj.position.y = d.origY;
                d.obj.position.z = d.origZ;
            }
            _cvExplodeData = null;
            try {
                if (_viewer.update) {
                    _viewer.update(true, true);
                } else if (_viewer.renderer && _viewer.rendered.camera) {
                    _viewer.renderer.render(_viewer.rendered.scene, _viewer.rendered.camera.getCamera());
                }
            } catch(e) { console.warn('[explode] disable render error:', e); }
        },

        viewerToggleExplode() {
            if (!_viewer) return;
            this.cvExplodeActive = !this.cvExplodeActive;
            try {
                if (this.cvExplodeActive) {
                    this._cvExplodeEnable();
                    this.cvExplodeFactor = 50;
                    this._cvExplodeApply(0.5);
                } else {
                    this._cvExplodeDisable();
                    this.cvExplodeFactor = 0;
                }
            } catch(e) { console.warn('[viewer] toggleExplode error:', e); }
        },

        viewerSetExplodeFactor(value) {
            if (!_viewer || !this.cvExplodeActive) return;
            this.cvExplodeFactor = Number(value);
            try {
                this._cvExplodeApply(this.cvExplodeFactor / 100);
            } catch(e) { console.warn('[viewer] setExplodeFactor error:', e); }
        },

        // ── Measure Tools (Mayo-style) ──────────────────────

        _cvFitCircle(positions) {
            // positions is a flat array [x0,y0,z0, x1,y1,z1, ...]
            const n = Math.floor(positions.length / 3);
            if (n < 6) return null; // need at least 6 points for a reliable circle fit

            // Use 3 well-spaced sample points to fit a circumcircle (same approach
            // as vendor's circleFromPolyline). Then verify all points lie close to
            // the fitted circle to confirm it's actually circular.
            const at = (i) => [positions[3*i], positions[3*i+1], positions[3*i+2]];

            // Try multiple triplets and pick the best fit
            let best = null;
            const triplets = [
                [0, Math.floor(n/3), Math.floor(2*n/3)],
                [0, Math.floor(n/2), n-1],
                [Math.floor(n/4), Math.floor(n/2), Math.floor(3*n/4)],
                [0, 1, n-1],
                [Math.floor(n/3), Math.floor(2*n/3), n-1],
            ];

            for (const [ia, ib, ic] of triplets) {
                const a = at(ia), b = at(ib), c = at(ic);
                // Vectors ac, bc
                const acx = a[0]-c[0], acy = a[1]-c[1], acz = a[2]-c[2];
                const bcx = b[0]-c[0], bcy = b[1]-c[1], bcz = b[2]-c[2];
                // Normal N = ac × bc
                const nx = acy*bcz - acz*bcy;
                const ny = acz*bcx - acx*bcz;
                const nz = acx*bcy - acy*bcx;
                const denom = 2 * (nx*nx + ny*ny + nz*nz);
                if (denom < 1e-20) continue;

                const acLenSq = acx*acx + acy*acy + acz*acz;
                const bcLenSq = bcx*bcx + bcy*bcy + bcz*bcz;
                // tmp = |ac|² * bc - |bc|² * ac
                const tx = acLenSq*bcx - bcLenSq*acx;
                const ty = acLenSq*bcy - bcLenSq*acy;
                const tz = acLenSq*bcz - bcLenSq*acz;
                // center = c + (tmp × N) / denom
                const cx = c[0] + (ty*nz - tz*ny) / denom;
                const cy = c[1] + (tz*nx - tx*nz) / denom;
                const cz = c[2] + (tx*ny - ty*nx) / denom;
                const radius = Math.sqrt((cx-a[0])**2 + (cy-a[1])**2 + (cz-a[2])**2);
                if (radius < 1e-10) continue;

                // Verify: check that all points are within 5% of radius from center
                let maxErr = 0;
                for (let i = 0; i < n; i++) {
                    const px = positions[3*i], py = positions[3*i+1], pz = positions[3*i+2];
                    const d = Math.sqrt((px-cx)**2 + (py-cy)**2 + (pz-cz)**2);
                    const err = Math.abs(d - radius) / radius;
                    if (err > maxErr) maxErr = err;
                }

                if (maxErr < 0.05) {
                    // Good circle fit
                    return { center: [cx, cy, cz], radius };
                }
                if (best === null || maxErr < best.err) {
                    best = { center: [cx, cy, cz], radius, err: maxErr };
                }
            }

            // Return best fit only if reasonably close (within 15% tolerance)
            if (best && best.err < 0.15) {
                return { center: best.center, radius: best.radius };
            }
            return null;
        },

        _cvFmtKey(key) {
            return String(key).replace(/_/g, ' ');
        },

        _cvFmtValue(value) {
            if (typeof value === 'number') return value.toFixed(3);
            if (Array.isArray(value) && value.length === 3) {
                return `(${value.map(v => Number(v).toFixed(3)).join(', ')})`;
            }
            if (typeof value === 'string') return value;
            return JSON.stringify(value);
        },

        _cvIsBBoxObject(value) {
            return value && typeof value === 'object' && !Array.isArray(value) &&
                Object.values(value).every(v => Array.isArray(v) && v.length === 3);
        },

        _cvConvertMeasureResponse(response) {
            try {
                const resp = JSON.parse(JSON.stringify(response));
                const unit = this.cvMeasureUnit;
                const lenF = _cvUnitFactors[unit] ?? 1;
                const areaF = _cvAreaFactors[unit] ?? 1;
                const volF = _cvVolumeFactors[unit] ?? 1;
                if (Array.isArray(resp.refpoint))  resp.refpoint  = resp.refpoint.map(v => v * lenF);
                if (Array.isArray(resp.refpoint1)) resp.refpoint1 = resp.refpoint1.map(v => v * lenF);
                if (Array.isArray(resp.refpoint2)) resp.refpoint2 = resp.refpoint2.map(v => v * lenF);
                if (Array.isArray(resp.result)) {
                    resp.result = resp.result.map(group => {
                        if (!group || typeof group !== 'object') return group;
                        const out = {};
                        for (const [key, value] of Object.entries(group)) {
                            const lower = key.toLowerCase();
                            if (typeof value === 'number' && _cvLengthKeys.has(lower)) {
                                out[key] = value * lenF;
                            } else if (typeof value === 'number' && _cvAreaKeys.has(lower)) {
                                out[key] = value * areaF;
                            } else if (typeof value === 'number' && _cvVolumeKeys.has(lower)) {
                                out[key] = value * volF;
                            } else if (Array.isArray(value) && value.length === 3) {
                                out[key] = value.map(v => v * lenF);
                            } else if (lower === 'bb' && this._cvIsBBoxObject(value)) {
                                out[key] = {};
                                for (const [bbKey, bbValue] of Object.entries(value)) {
                                    out[key][bbKey] = Array.isArray(bbValue) ? bbValue.map(v => v * lenF) : bbValue;
                                }
                            } else {
                                out[key] = value;
                            }
                        }
                        return out;
                    });
                }
                return resp;
            } catch(e) {
                console.warn('[measure] convert error:', e);
                return response;
            }
        },

        _cvRenderMeasureResponse(response) {
            if (!response) { this.cvMeasureTable = null; return; }
            const unit = this.cvMeasureUnit;
            const rows = [];
            const groups = Array.isArray(response.result) ? response.result : [];

            // Helper to find a key in result groups (case-insensitive)
            const findKey = (target) => {
                const tl = target.toLowerCase();
                for (const g of groups) {
                    if (!g || typeof g !== 'object') continue;
                    for (const k of Object.keys(g)) {
                        if (k.toLowerCase() === tl) return g[k];
                    }
                }
                return undefined;
            };

            switch (this.cvMeasureType) {
                case 'vertex': {
                    const xyz = findKey('xyz') || (Array.isArray(response.refpoint) ? response.refpoint : null);
                    if (xyz) rows.push({ key: `Position (${unit})`, value: this._cvFmtValue(xyz) });
                    break;
                }
                case 'circle_center': {
                    const center = findKey('center') || (Array.isArray(response.refpoint) ? response.refpoint : null);
                    if (center) rows.push({ key: `Center (${unit})`, value: this._cvFmtValue(center) });
                    break;
                }
                case 'circle_diameter': {
                    const dia = findKey('diameter');
                    if (dia !== undefined) rows.push({ key: `Diameter (${unit})`, value: this._cvFmtValue(dia) });
                    const rad = findKey('radius');
                    if (rad !== undefined) rows.push({ key: `Radius (${unit})`, value: this._cvFmtValue(rad) });
                    break;
                }
                case 'min_distance':
                case 'center_distance': {
                    const dist = findKey('distance');
                    if (dist !== undefined) rows.push({ key: `Distance (${unit})`, value: this._cvFmtValue(dist) });
                    const p1 = Array.isArray(response.refpoint1) ? response.refpoint1 : null;
                    const p2 = Array.isArray(response.refpoint2) ? response.refpoint2 : null;
                    if (p1) rows.push({ key: `Point 1 (${unit})`, value: this._cvFmtValue(p1) });
                    if (p2) rows.push({ key: `Point 2 (${unit})`, value: this._cvFmtValue(p2) });
                    break;
                }
                case 'angle': {
                    const ang = findKey('angle');
                    if (ang !== undefined) rows.push({ key: 'Angle (°)', value: this._cvFmtValue(ang) });
                    break;
                }
                case 'length': {
                    const len = findKey('length');
                    if (len !== undefined) rows.push({ key: `Length (${unit})`, value: this._cvFmtValue(len) });
                    break;
                }
                case 'area': {
                    const area = findKey('area');
                    if (area !== undefined) rows.push({ key: `Area (${unit}²)`, value: this._cvFmtValue(area) });
                    break;
                }
                case 'bounding_box': {
                    for (const g of groups) {
                        if (!g || typeof g !== 'object') continue;
                        for (const k of Object.keys(g)) {
                            if (k.toLowerCase() === 'bb' && this._cvIsBBoxObject(g[k])) {
                                const bb = g[k];
                                if (bb.min) rows.push({ key: `Min (${unit})`, value: this._cvFmtValue(bb.min) });
                                if (bb.max) rows.push({ key: `Max (${unit})`, value: this._cvFmtValue(bb.max) });
                                if (bb.size) rows.push({ key: `Size (${unit})`, value: this._cvFmtValue(bb.size) });
                            }
                        }
                    }
                    break;
                }
                default: {
                    // Fallback: show everything
                    if (response.shape_type) rows.push({ key: 'Shape', value: response.shape_type });
                    for (const g of groups) {
                        if (!g || typeof g !== 'object') continue;
                        for (const k of Object.keys(g)) {
                            rows.push({ key: this._cvFmtKey(k), value: this._cvFmtValue(g[k]) });
                        }
                    }
                }
            }

            if (rows.length === 0) rows.push({ key: 'Result', value: 'No measurement data' });
            this.cvMeasureTable = rows;
        },

        _cvSetDistanceCenterMode(flag) {
            if (!_viewer?.cadTools?.distanceMeasurement) return;
            const dm = _viewer.cadTools.distanceMeasurement;
            if (flag) {
                if (!this._cvOrigDistanceHandleSelection) {
                    this._cvOrigDistanceHandleSelection = dm.handleSelection;
                }
                dm.handleSelection = (selectedObj, shift = false) => {
                    return this._cvOrigDistanceHandleSelection.call(dm, selectedObj, true);
                };
            } else if (this._cvOrigDistanceHandleSelection) {
                dm.handleSelection = this._cvOrigDistanceHandleSelection;
                this._cvOrigDistanceHandleSelection = null;
            }
        },

        _cvDeactivateMeasureTool() {
            if (this._cvActiveMeasureTool && _viewer) {
                try { _viewer.display.setTool(this._cvActiveMeasureTool, false); } catch(e) { console.warn('[measure] deactivate error:', e); }
                this._cvActiveMeasureTool = null;
            }
            this._cvSetDistanceCenterMode(false);
            // Restore original handleSelectedObj if patched
            if (this._cvOrigHandleSelectedObj && _viewer?.cadTools) {
                _viewer.cadTools.handleSelectedObj = this._cvOrigHandleSelectedObj;
                this._cvOrigHandleSelectedObj = null;
            }
            this._cvLastPickedPoint = null;
            this.cvMeasureActive = null;
        },

        viewerActivateMeasure() {
            if (!_viewer) return;
            const mode = _cvMeasureModes[this.cvMeasureType];
            if (!mode) return;
            this._cvDeactivateMeasureTool();
            this.cvMeasureTable = null;
            this.cvMeasureHint = mode.hint;
            this._cvLastPickedPoint = null;

            try {
                // Set the shape filter (works even when dropdown is hidden)
                if (_viewer.display?.shapeFilterDropDownMenu) {
                    const dd = _viewer.display.shapeFilterDropDownMenu;
                    // Always set currentFilter directly — setValue may fail silently
                    // if the dropdown DOM elements are dummies (tools:false mode)
                    const key = mode.filter.toLowerCase();
                    if (key === 'all' || key === 'none') {
                        dd.currentFilter = [null];
                    } else {
                        dd.currentFilter = [key];
                    }
                    // Also try setValue for completeness (updates DOM label)
                    try { dd.setValue(mode.filter); } catch(e) { /* ignore */ }
                } else {
                    console.warn('[measure] shapeFilterDropDownMenu not found');
                }
                if (mode.tool === 'distance') {
                    this._cvSetDistanceCenterMode(mode.centerDistance === true);
                }

                // For vertex mode: monkey-patch handleSelectedObj to capture the
                // exact 3D click point from the picker (IdPicked.point).
                // The vendor's backend returns the component centroid, but we
                // want the actual point the user clicked on.
                if (this.cvMeasureType === 'vertex' && _viewer.cadTools) {
                    if (!this._cvOrigHandleSelectedObj) {
                        this._cvOrigHandleSelectedObj = _viewer.cadTools.handleSelectedObj.bind(_viewer.cadTools);
                    }
                    const origFn = this._cvOrigHandleSelectedObj;
                    const measureSelf = this;
                    _viewer.cadTools.handleSelectedObj = function(selectedObj, isNewObject, shift) {
                        if (selectedObj && selectedObj.point) {
                            measureSelf._cvLastPickedPoint = { x: selectedObj.point.x, y: selectedObj.point.y, z: selectedObj.point.z };
                        } else {
                            console.warn('[measure] selectedObj has no point! selectedObj:', selectedObj);
                        }
                        return origFn(selectedObj, isNewObject, shift);
                    };
                }
                _viewer.display.setTool(mode.tool, true);
                this._cvActiveMeasureTool = mode.tool;
                this.cvMeasureActive = mode.tool;
            } catch(e) { console.error('[measure] activate error:', e); }
        },

        viewerChangeMeasureType() {
            this.viewerActivateMeasure();
        },

        viewerChangeMeasureUnit() {
            if (this._cvLastMeasureResponse) {
                const converted = this._cvConvertMeasureResponse(this._cvLastMeasureResponse);
                this._cvRenderMeasureResponse(converted);
            }
        },

        viewerClearMeasure() {
            this._cvDeactivateMeasureTool();
            this.cvMeasureTable = null;
            this.cvMeasureHint = 'Select a measure type, then click Activate and pick shapes in the viewport.';
            this._cvLastMeasureResponse = null;
            this._cvLastPickedPoint = null;
        },

        // ── Stubs for compatibility with external modules ───
        _initScene(container) {},
        _clearAllMeshes() {},
    };
}
