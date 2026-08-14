#!/usr/bin/env python3
"""
Download a curated subset of the FreeCAD-library
(https://github.com/FreeCAD/FreeCAD-library) for local caching.

Usage:
    python scripts/download_parts.py

Parts are saved to data/parts_cache/{category}/{filename}
Only STEP and STL files are downloaded (skip .fcstd to save space).

License: All parts are CC-BY 3.0 — see
https://creativecommons.org/licenses/by/3.0/
"""

import os
import sys
import urllib.request
from pathlib import Path

# Project root = parent of scripts/
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CACHE_ROOT = PROJECT_ROOT / "data" / "parts_cache"

# GitHub raw URL base
RAW_BASE = "https://raw.githubusercontent.com/FreeCAD/FreeCAD-library/master"

# Parts to download: (github_path_dir, filename_stem, extensions, local_category)
PARTS = [
    # Bearings
    ("Mechanical Parts/Bearings", "608ZZ_Ball_Bearing",          [".step", ".stl"], "Bearings"),
    ("Mechanical Parts/Bearings", "623ZZ_Ball_Bearing",          [".step", ".stl"], "Bearings"),
    ("Mechanical Parts/Bearings", "624ZZ_Ball_Bearing",          [".stp",  ".stl"], "Bearings"),
    ("Mechanical Parts/Bearings", "F623ZZ_Ball_Bearing",         [".stp",  ".stl"], "Bearings"),
    # ISO 4762 — Hex Socket Head Cap Screws
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "ISO4762_Hex_Socket_Head_Cap_Screw_M3x10", [".step", ".stl"], "Fasteners/Bolts_Screws"),
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "ISO4762_Hex_Socket_Head_Cap_Screw_M3x16", [".step", ".stl"], "Fasteners/Bolts_Screws"),
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "ISO4762_Hex_Socket_Head_Cap_Screw_M3x25", [".step", ".stl"], "Fasteners/Bolts_Screws"),
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "ISO4762_Hex_Socket_Head_Cap_Screw_M4x20", [".step", ".stl"], "Fasteners/Bolts_Screws"),
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "ISO4762_Hex_Socket_Head_Cap_Screw_M6x12", [".step", ".stl"], "Fasteners/Bolts_Screws"),
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "ISO4762_Hex_Socket_Head_Cap_Screw_M6x40", [".step", ".stl"], "Fasteners/Bolts_Screws"),
    # ISO 4017 — Hex Head Cap Screws
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "ISO4017_Hex_Head_Cap_Screw_M6x25", [".step", ".stl"], "Fasteners/Bolts_Screws"),
    # ISO 10642 — Countersunk Head Screws
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "ISO10642_Hex_Socket_Countersunk_Head_Screw_M3x6",  [".step", ".stl"], "Fasteners/Bolts_Screws"),
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "ISO10642_Hex_Socket_Countersunk_Head_Screw_M3x10", [".step", ".stl"], "Fasteners/Bolts_Screws"),
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "ISO10642_Hex_Socket_Countersunk_Head_Screw_M6x12", [".step", ".stl"], "Fasteners/Bolts_Screws"),
    # ISO 7380 — Button Head Screws
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "ISO7380_Hex_Socket_Button_Head_Screw_M6x12", [".step", ".stl"], "Fasteners/Bolts_Screws"),
    # DIN 913 — Setscrews
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "DIN913_Setscrew_M3x3", [".step", ".STL"], "Fasteners/Bolts_Screws"),
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "DIN913_Setscrew_M3x4", [".step", ".STL"], "Fasteners/Bolts_Screws"),
    ("Mechanical Parts/Fasteners/Bolts & Screws/Metric", "DIN913_Setscrew_M3x5", [".step", ".STL"], "Fasteners/Bolts_Screws"),
]


def download_file(url: str, dest: Path) -> bool:
    """Download a file from URL to dest. Returns True on success."""
    try:
        print(f"  Fetching: {url}")
        req = urllib.request.Request(url, headers={"User-Agent": "DrawSync-Parts-Downloader/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        print(f"  ✓ Saved: {dest.relative_to(PROJECT_ROOT)} ({len(data):,} bytes)")
        return True
    except Exception as exc:
        print(f"  ✗ Failed: {exc}")
        return False


def main():
    print("=" * 70)
    print("FreeCAD-library Curated Parts Downloader")
    print(f"Cache root: {CACHE_ROOT}")
    print("=" * 70)

    success = 0
    failed = 0
    skipped = 0

    for github_dir, stem, extensions, local_cat in PARTS:
        print(f"\n--- {stem} ---")
        for ext in extensions:
            # GitHub raw URL: spaces in paths are %20 in URLs
            github_path = f"{github_dir}/{stem}{ext}".replace(" ", "%20")
            url = f"{RAW_BASE}/{github_path}"

            # Local path: replace spaces in category with underscores
            local_cat_safe = local_cat.replace(" ", "_")
            dest = CACHE_ROOT / local_cat_safe / f"{stem}{ext}"

            if dest.exists():
                print(f"  ⊘ Already exists: {dest.relative_to(PROJECT_ROOT)}")
                skipped += 1
                continue

            if download_file(url, dest):
                success += 1
            else:
                failed += 1

    print("\n" + "=" * 70)
    print(f"Done! Downloaded: {success}, Skipped (already exist): {skipped}, Failed: {failed}")
    print(f"Cache directory: {CACHE_ROOT}")
    if failed > 0:
        print("\nNote: Some files may use different extensions (.step vs .stp).")
        print("The parts_cache.py module checks for both.")
    print("=" * 70)


if __name__ == "__main__":
    main()
