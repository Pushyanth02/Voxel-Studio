#!/usr/bin/env python3
"""
Voxel Studio 2.2 — MagicaVoxel (.vox) Importer & C++ Rig Box Emitter
Parses standard MagicaVoxel RIFF .vox files (SIZE, XYZI, RGBA chunks),
merges contiguous same-color runs along X for compact geometry, and emits
either JSON voxel specs or ready-to-paste C++ `box(...)` calls for engine/rigs.hpp.

Compatible with assets exported from MagicaVoxel, voxel-mcp,
large-language-michelangelo, or mesh-to-voxel conversions (TripoSR / TRELLIS /
Hunyuan3D-2 / PartCrafter -> MagicaVoxel).
"""

import argparse
import json
import struct
import sys
from pathlib import Path


def _default_palette():
    # Fallback grayscale/warm palette if a .vox omits the RGBA chunk
    return [(i, i, i, 255) for i in range(256)]


def parse_vox(path: Path):
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"VOX ":
        raise ValueError(f"{path} is not a valid MagicaVoxel .vox file")
    version = struct.unpack_from("<I", data, 4)[0]
    size = (0, 0, 0)
    voxels = []
    palette = _default_palette()
    models = 0
    rgba = False

    def read_chunks(offset, end):
        nonlocal size, voxels, palette, models, rgba
        while offset + 12 <= end:
            cid = data[offset : offset + 4].decode("ascii", errors="replace")
            content_sz, children_sz = struct.unpack_from("<II", data, offset + 4)
            c_start = offset + 12
            c_end = c_start + content_sz
            if c_end + children_sz > end:
                raise ValueError("truncated VOX chunk")
            if cid == "SIZE" and content_sz >= 12:
                size = struct.unpack_from("<III", data, c_start)
            elif cid == "XYZI" and content_sz >= 4:
                n = struct.unpack_from("<I", data, c_start)[0]
                models += 1
                if n * 4 + 4 != content_sz:
                    raise ValueError("bad voxel count")
                pos = c_start + 4
                for _ in range(n):
                    if pos + 4 > c_end:
                        break
                    x, y, z, ci = struct.unpack_from("<BBBB", data, pos)
                    # MagicaVoxel is Z-up; convert to Voxel Studio Y-up (x, z, y)
                    voxels.append((x, z, y, ci))
                    pos += 4
            elif cid == "RGBA" and content_sz >= 1024:
                rgba = True
                pal = [(0, 0, 0, 0)]
                for i in range(255):
                    r, g, b, a = struct.unpack_from("<BBBB", data, c_start + i * 4)
                    pal.append((r, g, b, a))
                palette = pal
            if children_sz > 0:
                read_chunks(c_end, c_end + children_sz)
            offset = c_end + children_sz

    read_chunks(8, len(data))
    return {
        "models": models,
        "rgba": rgba,
        "version": version,
        "size": size,
        "voxels": voxels,
        "palette": palette,
    }


def greedy_runs_x(voxels):
    """Merge adjacent voxels with the same color index along the X axis."""
    by_yz = {}
    for x, y, z, ci in voxels:
        by_yz.setdefault((y, z, ci), []).append(x)
    boxes = []
    for (y, z, ci), xs in sorted(by_yz.items()):
        xs.sort()
        start = prev = xs[0]
        for x in xs[1:]:
            if x == prev + 1:
                prev = x
            else:
                boxes.append((start, prev, y, z, ci))
                start = prev = x
        boxes.append((start, prev, y, z, ci))
    return boxes


def emit_cpp(parsed, scale: float = 0.04, name: str = "importedAsset"):
    sx, sy_mv, sz_mv = parsed["size"]
    cx = (sx - 1) * 0.5
    cz = (sy_mv - 1) * 0.5
    pal = parsed["palette"]
    runs = greedy_runs_x(parsed["voxels"])
    lines = [
        f"// Auto-generated from .vox ({len(parsed['voxels'])} voxels -> {len(runs)} merged boxes)",
        f"inline void {name}(M m) {{",
    ]
    for x0, x1, y, z, ci in runs:
        r, g, b, _ = pal[ci] if ci < len(pal) else (200, 200, 200, 255)
        mx = ((x0 + x1) * 0.5 - cx) * scale
        my = (y + 0.5) * scale
        mz = (z - cz) * scale
        dx = (x1 - x0 + 1) * scale
        lines.append(
            f"    box(m, {mx:.6g}, {my:.6g}, {mz:.6g}, {dx:.6g}, {scale:.6g}, {scale:.6g}, "
            f"0x{r:02x}{g:02x}{b:02x});"
        )
    lines.append("}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(
        description="Import MagicaVoxel .vox into Voxel Studio C++ or JSON"
    )
    ap.add_argument("vox_file", type=Path, help="Path to .vox file")
    ap.add_argument("--format", choices=["cpp", "json", "stats"], default="stats")
    ap.add_argument(
        "--scale", type=float, default=0.04, help="World units per voxel (default 0.04)"
    )
    ap.add_argument("--name", default="importedAsset", help="C++ function name")
    args = ap.parse_args()

    parsed = parse_vox(args.vox_file)
    runs = greedy_runs_x(parsed["voxels"])
    if args.format == "stats":
        print(
            json.dumps(
                {
                    "file": str(args.vox_file),
                    "version": parsed["version"],
                    "size": parsed["size"],
                    "voxels": len(parsed["voxels"]),
                    "merged_boxes": len(runs),
                },
                indent=2,
            )
        )
    elif args.format == "json":
        print(
            json.dumps(
                {
                    "size": parsed["size"],
                    "scale": args.scale,
                    "boxes": runs,
                }
            )
        )
    else:
        print(emit_cpp(parsed, scale=args.scale, name=args.name))


if __name__ == "__main__":
    main()
