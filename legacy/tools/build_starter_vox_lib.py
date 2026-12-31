#!/usr/bin/env python3
"""Voxel Studio 3.0 — Starter Procedural MagicaVoxel (.vox) Asset Library Generator.

Generates 12 clean binary RIFF/VOX models (SIZE + XYZI + RGBA) in assets/library/
along with assets/library/manifest.json for vox_import.py and set_dresser.py.
"""
import json
import struct
from pathlib import Path


def write_vox(path: Path, size_xyz, voxels, palette_rgb):
    """Write a valid MagicaVoxel v150 .vox binary file.
    voxels: list of (x, y, z, color_index_1_based) in MagicaVoxel Z-up coordinates.
    palette_rgb: list of up to 255 (r, g, b) tuples (index 1..255).
    """
    sx, sy, sz = size_xyz
    size_chunk = b"SIZE" + struct.pack("<IIIII", 12, 0, sx, sy, sz)
    xyzi_body = struct.pack("<I", len(voxels)) + b"".join(
        struct.pack("<BBBB", x, y, z, ci) for x, y, z, ci in voxels
    )
    xyzi_chunk = b"XYZI" + struct.pack("<II", len(xyzi_body), 0) + xyzi_body
    rgba_entries = []
    for i in range(256):
        if i < len(palette_rgb):
            r, g, b = palette_rgb[i]
            rgba_entries.append(struct.pack("<BBBB", r, g, b, 255))
        else:
            rgba_entries.append(struct.pack("<BBBB", 0, 0, 0, 255))
    rgba_body = b"".join(rgba_entries)
    rgba_chunk = b"RGBA" + struct.pack("<II", len(rgba_body), 0) + rgba_body
    children = size_chunk + xyzi_chunk + rgba_chunk
    main_chunk = b"MAIN" + struct.pack("<II", 0, len(children)) + children
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"VOX " + struct.pack("<I", 150) + main_chunk)


def fill_box(vox, x0, x1, y0, y1, z0, z1, ci):
    for x in range(x0, x1):
        for y in range(y0, y1):
            for z in range(z0, z1):
                vox[(x, y, z)] = ci


def build_library(lib_dir: Path):
    palette = [
        (78, 52, 38),    # 1: dark bark / timber
        (124, 82, 54),   # 2: warm wood
        (42, 86, 56),    # 3: deep pine green
        (60, 112, 72),   # 4: mid pine green
        (110, 116, 130), # 5: weathered stone
        (82, 86, 102),   # 6: dark stone
        (158, 164, 178), # 7: light stone highlight
        (168, 42, 58),   # 8: crimson banner
        (68, 44, 118),   # 9: indigo tapestry
        (212, 168, 66),  # 10: gold trim
        (120, 128, 140), # 11: iron / steel
        (255, 168, 56),  # 12: warm lantern / flame
        (96, 188, 255),  # 13: arcane crystal cyan
        (140, 102, 74),  # 14: leather / parchment
    ]
    manifest = []

    def emit(name, biome_tags, size, vox_dict, scale=0.14):
        vlist = [(x, y, z, c) for (x, y, z), c in vox_dict.items()]
        out_path = lib_dir / f"{name}.vox"
        write_vox(out_path, size, vlist, palette)
        manifest.append({
            "id": name,
            "file": f"{name}.vox",
            "biomes": biome_tags,
            "size": list(size),
            "voxels": len(vlist),
            "recommendedScale": scale,
        })

    # 1. pine_tree
    v = {}
    fill_box(v, 4, 6, 4, 6, 0, 5, 1)
    fill_box(v, 1, 9, 1, 9, 4, 7, 3)
    fill_box(v, 2, 8, 2, 8, 7, 10, 4)
    fill_box(v, 3, 7, 3, 7, 10, 12, 3)
    fill_box(v, 4, 6, 4, 6, 12, 14, 4)
    emit("pine_tree", ["valley_breach", "cottage_village"], (10, 10, 14), v, 0.22)

    # 2. ruined_pillar
    v = {}
    fill_box(v, 0, 6, 0, 6, 0, 2, 6)
    fill_box(v, 1, 5, 1, 5, 2, 11, 5)
    fill_box(v, 1, 4, 1, 5, 11, 13, 7)
    emit("ruined_pillar", ["valley_breach", "vault_ceremony"], (6, 6, 14), v, 0.24)

    # 3. weapon_rack
    v = {}
    fill_box(v, 0, 8, 1, 3, 0, 1, 1)
    fill_box(v, 0, 1, 1, 3, 1, 8, 1)
    fill_box(v, 7, 8, 1, 3, 1, 8, 1)
    fill_box(v, 1, 7, 1, 3, 5, 6, 2)
    for sx in (2, 4, 6):
        fill_box(v, sx, sx + 1, 2, 3, 1, 8, 11)
        fill_box(v, sx, sx + 1, 2, 3, 2, 3, 10)
    emit("weapon_rack", ["academy_guild"], (8, 4, 9), v, 0.16)

    # 4. barrel
    v = {}
    fill_box(v, 1, 5, 1, 5, 0, 6, 2)
    fill_box(v, 1, 5, 1, 5, 1, 2, 11)
    fill_box(v, 1, 5, 1, 5, 4, 5, 11)
    emit("barrel", ["cottage_village", "academy_guild", "valley_breach"], (6, 6, 6), v, 0.14)

    # 5. crate
    v = {}
    fill_box(v, 0, 6, 0, 6, 0, 6, 2)
    fill_box(v, 0, 6, 0, 1, 0, 1, 1)
    fill_box(v, 0, 6, 5, 6, 5, 6, 1)
    emit("crate", ["cottage_village", "academy_guild"], (6, 6, 6), v, 0.15)

    # 6. torch_sconce
    v = {}
    fill_box(v, 1, 3, 0, 2, 0, 4, 11)
    fill_box(v, 1, 3, 1, 3, 4, 7, 1)
    fill_box(v, 1, 3, 1, 3, 7, 9, 12)
    emit("torch_sconce", ["vault_ceremony", "academy_guild"], (4, 4, 9), v, 0.12)

    # 7. banner_tall
    v = {}
    fill_box(v, 0, 6, 1, 2, 11, 12, 10)
    fill_box(v, 1, 5, 1, 2, 2, 11, 8)
    fill_box(v, 2, 4, 1, 2, 0, 2, 8)
    fill_box(v, 2, 4, 1, 2, 6, 8, 10)
    emit("banner_tall", ["academy_guild", "vault_ceremony"], (6, 3, 12), v, 0.22)

    # 8. bookshelf
    v = {}
    fill_box(v, 0, 8, 0, 4, 0, 10, 1)
    for z in (1, 4, 7):
        fill_box(v, 1, 7, 1, 4, z, z + 2, 14)
        fill_box(v, 2, 3, 1, 4, z, z + 2, 8)
        fill_box(v, 5, 6, 1, 4, z, z + 2, 9)
    emit("bookshelf", ["cottage_village", "academy_guild"], (8, 4, 10), v, 0.18)

    # 9. boulder
    v = {}
    fill_box(v, 1, 7, 1, 6, 0, 4, 6)
    fill_box(v, 2, 6, 2, 5, 4, 5, 5)
    emit("boulder", ["valley_breach", "cottage_village"], (8, 7, 5), v, 0.22)

    # 10. crystal_shard
    v = {}
    fill_box(v, 1, 4, 1, 4, 0, 5, 13)
    fill_box(v, 2, 3, 2, 3, 5, 8, 13)
    emit("crystal_shard", ["vault_ceremony", "valley_breach"], (5, 5, 8), v, 0.18)

    # 11. stone_arch
    v = {}
    fill_box(v, 0, 2, 0, 3, 0, 10, 5)
    fill_box(v, 8, 10, 0, 3, 0, 10, 5)
    fill_box(v, 0, 10, 0, 3, 10, 12, 6)
    fill_box(v, 2, 8, 0, 3, 9, 10, 7)
    emit("stone_arch", ["valley_breach", "vault_ceremony", "academy_guild"], (10, 3, 12), v, 0.28)

    # 12. lantern_post
    v = {}
    fill_box(v, 1, 3, 1, 3, 0, 10, 11)
    fill_box(v, 1, 5, 1, 3, 9, 10, 11)
    fill_box(v, 3, 5, 1, 3, 7, 9, 12)
    emit("lantern_post", ["cottage_village", "valley_breach"], (6, 4, 11), v, 0.20)

    (lib_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
    print(f"Generated {len(manifest)} .vox assets in {lib_dir}")


if __name__ == "__main__":
    build_library(Path(__file__).resolve().parent.parent / "assets" / "library")
