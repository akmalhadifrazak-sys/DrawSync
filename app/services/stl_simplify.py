"""Fast batch STL simplifier using numpy + scipy convex hull.
Reads binary STL directly (no trimesh overhead), computes convex hull
for parts with > MAX_FACES triangles, and writes simplified binary STL.
"""
import struct
import numpy as np
from pathlib import Path
from scipy.spatial import ConvexHull
import time
import sys

MAX_FACES = 5000  # Parts with more faces than this get simplified to convex hull


def read_binary_stl(path):
    """Read a binary STL file and return vertices (N,3) and faces (M,3)."""
    data = path.read_bytes()
    if len(data) < 84:
        return np.array([]), np.array([])
    n_tris = struct.unpack('<I', data[80:84])[0]
    expected = 84 + n_tris * 50
    if len(data) < expected:
        return np.array([]), np.array([])
    
    # Each triangle: 12 floats (normal + 3 vertices) + 2 bytes attribute
    # Parse all triangles at once with numpy
    raw = np.frombuffer(data[84:expected], dtype=np.uint8).reshape(-1, 50)
    # Extract vertex data: skip 12 bytes (normal), then 36 bytes (3 vertices), then 2 bytes (attr)
    verts = np.frombuffer(raw[:, 12:48].tobytes(), dtype=np.float32).reshape(-1, 3)
    faces = np.arange(len(verts)).reshape(-1, 3)
    return verts, faces


def write_binary_stl(path, vertices, faces):
    """Write a binary STL file from vertices (N,3) and faces (M,3)."""
    header = b'DrawSync simplified' + b' ' * (80 - 19)
    n_tris = len(faces)
    
    # Compute normals
    v0 = vertices[faces[:, 0]]
    v1 = vertices[faces[:, 1]]
    v2 = vertices[faces[:, 2]]
    normals = np.cross(v1 - v0, v2 - v0)
    norms = np.linalg.norm(normals, axis=1, keepdims=True)
    norms[norms == 0] = 1
    normals = normals / norms
    
    # Build the triangle records: 12 floats (normal) + 9 floats (vertices) + 2 bytes (attr)
    tri_data = np.zeros(n_tris, dtype=[
        ('normal', '<f4', 3),
        ('v0', '<f4', 3),
        ('v1', '<f4', 3),
        ('v2', '<f4', 3),
        ('attr', '<u2'),
    ])
    tri_data['normal'] = normals
    tri_data['v0'] = v0
    tri_data['v1'] = v1
    tri_data['v2'] = v2
    
    path.write_bytes(header + struct.pack('<I', n_tris) + tri_data.tobytes())


def simplify_stl(in_path, out_path, max_faces=MAX_FACES):
    """Simplify a binary STL file. Uses convex hull for large meshes."""
    verts, faces = read_binary_stl(in_path)
    n_faces = len(faces)
    
    if n_faces == 0:
        return False
    
    if n_faces <= max_faces:
        # Small enough — copy as-is
        import shutil
        shutil.copy2(str(in_path), str(out_path))
        return True
    
    # Compute convex hull for a clean solid approximation
    try:
        hull = ConvexHull(verts)
        hull_faces = hull.simplices
        write_binary_stl(out_path, verts, hull_faces)
        return True
    except Exception as e:
        print(f'  ConvexHull failed for {in_path.name}: {e}')
        return False


def batch_simplify(parts_dir, output_dir=None):
    """Simplify all STL files in parts_dir. 
    If output_dir is None, creates a _simplified subdirectory."""
    parts_dir = Path(parts_dir)
    if output_dir is None:
        output_dir = parts_dir.parent / f'{parts_dir.name}_simplified'
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    stl_files = sorted(parts_dir.glob('*.stl'))
    print(f'Processing {len(stl_files)} STL files...')
    
    total_before = 0
    total_after = 0
    simplified_count = 0
    
    for i, stl_path in enumerate(stl_files):
        out_path = output_dir / stl_path.name
        if out_path.exists() and out_path.stat().st_size > 100:
            # Already simplified
            continue
        
        before_size = stl_path.stat().st_size
        total_before += before_size
        
        start = time.time()
        ok = simplify_stl(stl_path, out_path)
        elapsed = time.time() - start
        
        if ok:
            after_size = out_path.stat().st_size
            total_after += after_size
            if after_size < before_size:
                simplified_count += 1
                print(f'  [{i+1}/{len(stl_files)}] {stl_path.name}: {before_size//1024}KB -> {after_size//1024}KB ({elapsed:.1f}s)')
            else:
                print(f'  [{i+1}/{len(stl_files)}] {stl_path.name}: kept as-is ({before_size//1024}KB)')
        else:
            print(f'  [{i+1}/{len(stl_files)}] {stl_path.name}: FAILED')
            total_after += before_size
    
    print(f'\nDone! Simplified {simplified_count} parts.')
    print(f'Total: {total_before//1024//1024}MB -> {total_after//1024//1024}MB')


if __name__ == '__main__':
    parts_dir = sys.argv[1] if len(sys.argv) > 1 else r'C:\xampp\htdocs\DrawSync\storage\previews\66_parts'
    batch_simplify(parts_dir)
