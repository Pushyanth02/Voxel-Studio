"""Portable, data-only palette packs for the block rig."""

import json
import re

from .store import ID, digest, need, path_checked

# Skin, hair, eye, top, second fabric, trousers, shoes, sleeve length, fringe.
LOOKS = {
    "denim": (0xE8A461, 0x20232D, 0x30201C, 0x79AC24, 0x2558A8, 0x295FAE, 0xEDE0C0, 5, "33222223"),
    "plum": (0xC5854C, 0xFFDA7A, 0x366156, 0x482247, 0xA55883, 0x201C32, 0xBA3C48, 8, "34432223"),
    "honey": (0x784536, 0x321C2B, 0x30202A, 0xE89A0A, 0xFFCF40, 0xB64048, 0x382339, 7, "33222344"),
    "lagoon": (0xA56745, 0x38211D, 0x3E4167, 0x10BDB0, 0x137583, 0x4831A5, 0x677489, 4, "32222223"),
    "fern": (0xFFD5A0, 0xE79027, 0x476035, 0x8ABB53, 0x33533C, 0x854332, 0x333045, 4, "33212344"),
    "poppy": (0x8C4F32, 0x251B1B, 0x30201D, 0xD62B45, 0xFFF2DA, 0xD4AF82, 0x271F22, 4, "32222223"),
    "frost": (0xC27B55, 0x905994, 0x442834, 0x9DCACC, 0x263447, 0x40233E, 0x171A2B, 8, "33222333"),
    "amber": (0xE8A07E, 0x9F4223, 0x49392B, 0xF6BF43, 0x9E4326, 0x125768, 0x2B2023, 3, "44322112"),
    "grove": (0xAD6743, 0x2D191D, 0x45251C, 0xBA3422, 0x591E20, 0x178055, 0x603227, 7, "32222234"),
    "guard": (0xA96442, 0x251A21, 0x432226, 0x116565, 0xE4AB48, 0x292A48, 0x613A2C, 9, "33222223"),
    "scout": (0xF2AD7A, 0x251C2D, 0x49303A, 0x2759C0, 0xF63917, 0x332642, 0x622F2F, 6, "32223344"),
}


COLORS = ("skin", "hair", "iris", "coat", "accent", "trousers", "shoes")


def resolve(item):
    if isinstance(item, str):
        need(item in LOOKS, "unknown block wardrobe")
        return item, LOOKS[item]
    need(isinstance(item, dict) and set(item) == {"base", "colors"}, "invalid look")
    base, colors = item["base"], item["colors"]
    need(isinstance(base, str) and base in LOOKS, "unknown base wardrobe")
    need(
        isinstance(colors, dict) and colors and set(colors) <= set(COLORS), "invalid palette fields"
    )
    row = list(LOOKS[base])
    for name, c in colors.items():
        need(isinstance(c, str) and re.fullmatch("#[0-9A-Fa-f]{6}", c), "invalid palette color")
        row[COLORS.index(name)] = int(c[1:], 16)
    return base, tuple(row)


def validate(raw, expected=None):
    need(len(raw) <= 65536, "oversized wardrobe pack")
    if expected is not None:
        need(digest(raw) == expected, "pack digest mismatch")

    def unique(pairs):
        need(len(dict(pairs)) == len(pairs), "duplicate pack field")
        return dict(pairs)

    p = json.loads(raw, object_pairs_hook=unique)
    need(
        set(p) == {"schema", "id", "version", "author", "license", "rig", "looks"}
        and p["schema"] == "voxel.wardrobe/1"
        and p["rig"] == "block32/1",
        "incompatible wardrobe pack",
    )
    need(
        ID.fullmatch(p["id"]) and re.fullmatch(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", p["version"]),
        "invalid pack id or version",
    )
    need(
        all(isinstance(p[k], str) and 0 < len(p[k].strip()) <= 200 for k in ["author", "license"]),
        "missing author or license",
    )
    need(isinstance(p["looks"], dict) and 1 <= len(p["looks"]) <= 64, "invalid look count")
    for name, item in p["looks"].items():
        need(ID.fullmatch(name) and isinstance(item, dict), "invalid wardrobe name")
        resolve(item)
    return p


def load(path, expected=None):
    path = path_checked(path)
    need(path.is_file() and path.stat().st_size <= 65536, "missing or oversized wardrobe pack")
    raw = path.read_bytes()
    return raw, validate(raw, expected)
