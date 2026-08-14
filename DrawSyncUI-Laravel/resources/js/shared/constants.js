// Centralized API base URL — read from Vite env, fallback to localhost for dev
export const API_BASE = import.meta.env.VITE_DRAWSYNC_API_URL || 'http://127.0.0.1:8100';

// Factory: create a fresh Three.js state container (one per viewer module)
// Alpine proxies break Three.js internal matrices, so we keep them outside reactivity.
export function createThreeState() {
    return {
        scene: null, camera: null, renderer: null, controls: null,
        mesh: null, axesHelper: null, gridHelper: null, clipPlane: null,
        measureOverlay: null, measureMarkers: [], measureArrow: null, measureLabel: null,
        measureLabelP1: null, measureLabelP2: null,
        // Circle detection state
        circleOverlay: null, circleMarker: null, circleMarker2: null,
        circleCenter1: null, circleCenter1Detected: false,
        // Angle measurement state
        angleVertex: null, angleP2: null, angleLine1: null, angleLine2: null, angleArc: null,
        measureDownPos: null, measureDownPointer: null, measureDownHandler: null, measureUpHandler: null,
        measureTouchDownHandler: null, measureTouchUpHandler: null,
        // Custom clip plane state
        clipCustomP1: null, clipCustomDownHandler: null, clipCustomUpHandler: null,
        clipCustomDownPointer: null, clipCustomDownPos: null,
        measureMaxDim: 10,
        capMesh: null, boundingBox: null,
        composer: null, bloomPass: null,
        // Multi-part assembly support (Mayo-inspired)
        partMeshes: [],          // array of { mesh, name, index, originalPos, centroid, visible }
        partGroup: null,         // THREE.Group holding all part meshes
        assemblyCenter: null,    // THREE.Vector3 center of assembly
        explodeFactor: 0,        // current explode distance multiplier
    };
}

// Shared measurement styling (cyan to match the reference image)
export const MEASURE_COLOR = 0x22D3EE;
export const MEASURE_BG = '#002B36';
export const MEASURE_TEXT = '#EEE8D5';
export const MEASURE_MARKER_DIVISOR = 80;

// ─── Unit System ──────────────────────────────────────────────
// All internal geometry is stored in millimeters (mm). These factors
// convert FROM mm TO the target unit.
export const UNIT_FACTORS = {
    mm: 1,
    cm: 0.1,
    m: 0.001,
    in: 0.0393701,
    ft: 0.00328084,
    yd: 0.00109361,
};

export const UNIT_LABELS = {
    mm: 'mm', cm: 'cm', m: 'm', in: 'in', ft: 'ft', yd: 'yd',
};

// Convert a raw mm value to the target unit (numeric, unrounded)
export function convertLength(mmValue, unit) {
    const factor = UNIT_FACTORS[unit] !== undefined ? UNIT_FACTORS[unit] : 1;
    return mmValue * factor;
}

// Convert + format a mm value into a display string with unit suffix.
// Precision adapts to the unit: mm/cm/in get 2 decimals, m/ft/yd get 3.
export function formatLength(mmValue, unit) {
    if (mmValue === null || mmValue === undefined || isNaN(mmValue)) return '—';
    const converted = convertLength(mmValue, unit);
    const precision = (unit === 'm' || unit === 'ft' || unit === 'yd') ? 3 : 2;
    return `${converted.toFixed(precision)} ${UNIT_LABELS[unit] || unit}`;
}

// Convert + format an mm² area value into the target unit²
export function formatArea(mmSqValue, unit) {
    if (mmSqValue === null || mmSqValue === undefined || isNaN(mmSqValue)) return '—';
    const factor = UNIT_FACTORS[unit] !== undefined ? UNIT_FACTORS[unit] : 1;
    const converted = mmSqValue * factor * factor;
    const precision = (unit === 'm' || unit === 'ft' || unit === 'yd') ? 4 : 2;
    return `${converted.toFixed(precision)} ${UNIT_LABELS[unit] || unit}\u00B2`;
}

// Convert + format an mm³ volume value into the target unit³
export function formatVolume(mmCubeValue, unit) {
    if (mmCubeValue === null || mmCubeValue === undefined || isNaN(mmCubeValue) || mmCubeValue <= 0) return '—';
    const factor = UNIT_FACTORS[unit] !== undefined ? UNIT_FACTORS[unit] : 1;
    const converted = mmCubeValue * factor * factor * factor;
    const precision = (unit === 'm' || unit === 'ft' || unit === 'yd') ? 5 : 2;
    return `${converted.toFixed(precision)} ${UNIT_LABELS[unit] || unit}\u00B3`;
}

// Shared utility: create an arrow-style measurement line group (line + cone arrowheads).
export function _createMeasureArrow(point1, point2, color, coneSize) {
    const THREE = window.THREE;
    const group = new THREE.Group();
    group.renderOrder = 998;

    // Line between the two points
    const lineGeom = new THREE.BufferGeometry().setFromPoints([point1, point2]);
    const lineMat = new THREE.LineBasicMaterial({ color: color, depthTest: false });
    const line = new THREE.Line(lineGeom, lineMat);
    line.renderOrder = 998;
    group.add(line);

    // Cone arrowheads at both endpoints
    const coneGeom = new THREE.ConeGeometry(coneSize / 4, coneSize * 0.6, 10);
    const coneMat = new THREE.MeshBasicMaterial({ color: color, depthTest: false });

    const dir = point2.clone().sub(point1).normalize();
    const startCone = new THREE.Mesh(coneGeom, coneMat);
    startCone.position.copy(point1);
    startCone.renderOrder = 999;
    // Orient cone to point from p1 toward p2
    startCone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().negate());
    group.add(startCone);

    const endCone = new THREE.Mesh(coneGeom, coneMat);
    endCone.position.copy(point2);
    endCone.renderOrder = 999;
    endCone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
    group.add(endCone);

    return group;
}

// Shared utility: create a label sprite showing distance on the measurement line
export function _createMeasureLabel(text, textColor, bgColor) {
    const THREE = window.THREE;
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    const fontSize = 28;
    ctx.font = `bold ${fontSize}px ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`;
    const padding = 10;
    const textWidth = ctx.measureText(text).width;
    const width = textWidth + padding * 2;
    const height = fontSize + padding * 2;
    canvas.width = width * 2;
    canvas.height = height * 2;
    ctx.scale(2, 2);
    ctx.font = `bold ${fontSize}px ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`;

    // Rounded background
    ctx.fillStyle = bgColor || '#1e293b';
    const r = 8;
    ctx.beginPath();
    ctx.moveTo(r, 0);
    ctx.lineTo(width - r, 0);
    ctx.quadraticCurveTo(width, 0, width, r);
    ctx.lineTo(width, height - r);
    ctx.quadraticCurveTo(width, height, width - r, height);
    ctx.lineTo(r, height);
    ctx.quadraticCurveTo(0, height, 0, height - r);
    ctx.lineTo(0, r);
    ctx.quadraticCurveTo(0, 0, r, 0);
    ctx.closePath();
    ctx.fill();

    // Text
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = textColor || '#ffffff';
    ctx.fillText(text, width / 2, height / 2 + 1);

    const texture = new THREE.CanvasTexture(canvas);
    texture.minFilter = THREE.LinearFilter;
    texture.magFilter = THREE.LinearFilter;
    const material = new THREE.SpriteMaterial({ map: texture, depthTest: false, transparent: true });
    const sprite = new THREE.Sprite(material);
    sprite.renderOrder = 1000;
    // Base scale matches the canvas aspect ratio
    sprite.scale.set(width / 40, height / 40, 1);
    return sprite;
}

// ─── Circle Detection Helpers ──────────────────────────────────

// Algebraic least-squares circle fit (Pratt / Taubin method).
// Input: array of THREE.Vector3 points (assumed roughly coplanar).
// Returns { center: THREE.Vector3, radius: Number, normal: THREE.Vector3 } or null.
export function _fitCircleToPoints(points) {
    if (!points || points.length < 3) return null;
    const THREE = window.THREE;

    // Compute centroid
    const center = new THREE.Vector3();
    points.forEach(p => center.add(p));
    center.divideScalar(points.length);

    // Compute best-fit plane normal via PCA on centered points
    let xx = 0, yy = 0, zz = 0, xy = 0, xz = 0, yz = 0;
    points.forEach(p => {
        const dx = p.x - center.x, dy = p.y - center.y, dz = p.z - center.z;
        xx += dx * dx; yy += dy * dy; zz += dz * dz;
        xy += dx * dy; xz += dx * dz; yz += dy * dz;
    });
    const n = points.length;
    xx /= n; yy /= n; zz /= n; xy /= n; xz /= n; yz /= n;

    // Covariance matrix: [[xx,xy,xz],[xy,yy,yz],[xz,yz,zz]]
    // Find smallest eigenvalue eigenvector = plane normal
    // Using power iteration on the inverse (or just try all 3 candidate normals)
    // Simplified: use cross product of two edge directions as normal estimate
    const v1 = points[1].clone().sub(points[0]).normalize();
    const v2 = points[2].clone().sub(points[0]).normalize();
    let normal = new THREE.Vector3().crossVectors(v1, v2).normalize();
    if (normal.lengthSq() < 0.001) normal = new THREE.Vector3(0, 0, 1);

    // Project points onto the plane (using center as origin, normal as up)
    // Build two in-plane axes
    const u = new THREE.Vector3();
    if (Math.abs(normal.x) < 0.9) u.set(1, 0, 0);
    else u.set(0, 1, 0);
    const axisU = new THREE.Vector3().crossVectors(normal, u).normalize();
    const axisV = new THREE.Vector3().crossVectors(normal, axisU).normalize();

    // Project to 2D coordinates (u, v) in the plane
    const pts2D = points.map(p => {
        const d = p.clone().sub(center);
        return { u: d.dot(axisU), v: d.dot(axisV) };
    });

    // Algebraic circle fit: minimize sum of (u^2 + v^2 + A*u + B*v + C)^2
    // Solve linear system for [A, B, C]:
    // [Suu Suv Su] [A]   [-Suuu]
    // [Suv Svv Sv] [B] = [-Suvv]
    // [Su  Sv  S ] [C]   [-Suv_2]  (where Suv_2 = sum of u^2+v^2)
    let Suu = 0, Suv = 0, Svv = 0, Su = 0, Sv = 0, S = n;
    let Suuu = 0, Suvv = 0, Svvu = 0, Svvv = 0, Suv_2 = 0;
    pts2D.forEach(p => {
        Suu += p.u * p.u;
        Suv += p.u * p.v;
        Svv += p.v * p.v;
        Su += p.u;
        Sv += p.v;
        Suuu += p.u * p.u * p.u;
        Suvv += p.u * p.v * p.v;
        Svvu += p.v * p.v * p.u;
        Svvv += p.v * p.v * p.v;
        Suv_2 += p.u * p.u + p.v * p.v;
    });

    // Right-hand side
    const b1 = -(Suuu + Suvv);
    const b2 = -(Svvv + Svvu);
    const b3 = -Suv_2;

    // Solve 3x3 system via Cramer's rule
    const det = Suu * (Svv * S - Sv * Sv) - Suv * (Suv * S - Sv * Su) + Su * (Suv * Sv - Svv * Su);
    if (Math.abs(det) < 1e-12) return null;

    const A = (b1 * (Svv * S - Sv * Sv) - Suv * (b2 * S - Sv * b3) + Su * (b2 * Sv - Svv * b3)) / det;
    const B = (Suu * (b2 * S - Sv * b3) - b1 * (Suv * S - Sv * Su) + Su * (Suv * b3 - b2 * Su)) / det;
    const C = (Suu * (Svv * b3 - b2 * Sv) - Suv * (Suv * b3 - b2 * Su) + b1 * (Suv * Sv - Svv * Su)) / det;

    // Circle center in 2D: (-A/2, -B/2), radius: sqrt(A^2/4 + B^2/4 - C)
    const cu = -A / 2;
    const cv = -B / 2;
    const r2 = (A * A) / 4 + (B * B) / 4 - C;
    if (r2 < 0) return null;
    const radius = Math.sqrt(r2);

    // Convert 2D center back to 3D
    const center3D = center.clone()
        .add(axisU.clone().multiplyScalar(cu))
        .add(axisV.clone().multiplyScalar(cv));

    return { center: center3D, radius, normal };
}

// Create a 3D circle overlay (LineLoop) for visualization
export function _createCircleOverlay(center, radius, normal, color, segments = 64) {
    const THREE = window.THREE;
    // Build orthonormal basis on the circle's plane
    let u = new THREE.Vector3();
    if (Math.abs(normal.x) < 0.9) u.set(1, 0, 0);
    else u.set(0, 1, 0);
    const axisU = new THREE.Vector3().crossVectors(normal, u).normalize();
    const axisV = new THREE.Vector3().crossVectors(normal, axisU).normalize();

    const points = [];
    for (let i = 0; i <= segments; i++) {
        const angle = (i / segments) * Math.PI * 2;
        const p = center.clone()
            .add(axisU.clone().multiplyScalar(Math.cos(angle) * radius))
            .add(axisV.clone().multiplyScalar(Math.sin(angle) * radius));
        points.push(p);
    }
    const geom = new THREE.BufferGeometry().setFromPoints(points);
    const mat = new THREE.LineBasicMaterial({ color: color, depthTest: false, linewidth: 2 });
    const line = new THREE.LineLoop(geom, mat);
    line.renderOrder = 997;
    return line;
}

// Create an arc overlay showing the angle between two vectors from a vertex point
export function _createAngleArc(vertex, p2, p3, color, arcRadius, segments = 32) {
    const THREE = window.THREE;
    const v1 = p2.clone().sub(vertex);
    const v2 = p3.clone().sub(vertex);
    const len1 = v1.length();
    const len2 = v2.length();
    if (len1 < 1e-6 || len2 < 1e-6) return null;

    v1.normalize();
    v2.normalize();

    // Normal to the plane containing the two vectors
    const normal = new THREE.Vector3().crossVectors(v1, v2).normalize();
    if (normal.lengthSq() < 1e-8) return null;

    const angle = Math.acos(Math.max(-1, Math.min(1, v1.dot(v2))));

    // Build arc points
    const points = [];
    const r = Math.min(arcRadius, len1 * 0.3, len2 * 0.3);
    for (let i = 0; i <= segments; i++) {
        const t = i / segments;
        // Slerp between v1 and v2
        const sinTotal = Math.sin(angle);
        if (sinTotal < 1e-6) {
            points.push(vertex.clone().add(v1.clone().multiplyScalar(r)));
            break;
        }
        const a = Math.sin((1 - t) * angle) / sinTotal;
        const b = Math.sin(t * angle) / sinTotal;
        const dir = v1.clone().multiplyScalar(a).add(v2.clone().multiplyScalar(b));
        points.push(vertex.clone().add(dir.multiplyScalar(r)));
    }

    const geom = new THREE.BufferGeometry().setFromPoints(points);
    const mat = new THREE.LineBasicMaterial({ color: color, depthTest: false, linewidth: 2 });
    const line = new THREE.Line(geom, mat);
    line.renderOrder = 997;
    return line;
}
