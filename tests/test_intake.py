import json
import struct
import tempfile
import unittest
from pathlib import Path

from core.intake import audit, glb, intake, inventory, vox
from core.store import LEGACY, digest, stable


def document():
    return dict(
        asset={"version": "2.0"},
        scene=0,
        scenes=[{"nodes": [0]}],
        nodes=[{"mesh": 0, "children": [1]}, {"name": "right_socket"}],
        meshes=[dict(primitives=[dict(attributes={"POSITION": 0}, targets=[{"POSITION": 1}])])],
        buffers=[{"byteLength": 112}],
        bufferViews=[
            {"buffer": 0, "byteOffset": a, "byteLength": n}
            for a, n in [(0, 36), (36, 36), (72, 8), (80, 24), (104, 8)]
        ],
        accessors=[
            dict(bufferView=i, count=n, type=t, componentType=5126)
            for i, (n, t) in enumerate(
                [(3, "VEC3"), (3, "VEC3"), (2, "SCALAR"), (2, "VEC3"), (2, "SCALAR")]
            )
        ],
        animations=[
            dict(
                name="Turn",
                channels=[
                    dict(sampler=0, target={"node": 0, "path": "translation"}),
                    dict(sampler=1, target={"node": 0, "path": "weights"}),
                ],
                samplers=[dict(input=2, output=3, interpolation="STEP"), dict(input=2, output=4)],
            )
        ],
    )


def pack(g):
    js = stable(g)
    js += b" " * (-len(js) % 4)
    points = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    delta = [0, 0, 0, 0, 0, 0, 0, 0.2, 0]
    raw = struct.pack("<28f", *points, *delta, 0, 1, 0, 0, 0, 0.3, 0, 0, 0, 1)
    return (
        struct.pack("<4sIII4s", b"glTF", 2, len(js) + len(raw) + 28, len(js), b"JSON")
        + js
        + struct.pack("<I4s", len(raw), b"BIN\0")
        + raw
    )


def policy(b):
    return dict(
        sha256=digest(b),
        license="owned",
        source="test fixture",
        author="Voxel Studio",
        title="Triangle",
        evidence="tests/test_intake.py",
        metres_per_unit=1,
        up="Y",
        local_use=True,
        require=dict(actions=1, clip_names=["Turn"]),
    )


class TestIntake(unittest.TestCase):
    def setUp(self):
        self.g = document()
        self.b = pack(self.g)
        self.p = policy(self.b)

    def test_rigid_with_morph(self):
        r = inventory(self.b, self.p)["coverage"]
        self.assertEqual(
            (r["route"], r["morph_targets"], r["sockets"], r["channels"]),
            ("rigid", 1, ["right_socket"], 2),
        )
        self.assertEqual(r["interpolation"], ["LINEAR", "STEP"])

    def test_legacy_volume(self):
        b = (LEGACY / "assets/library/crate.vox").read_bytes()
        self.assertEqual(vox(b)["opaque_cells"], 216)
        with self.assertRaises(ValueError):
            vox(b[:-1])

    def test_license_gate(self):
        for broken in (
            dict(license="unknown"),
            dict(author=""),
            dict(evidence=""),
            dict(local_use=False),
            dict(sha256="wrong"),
        ):
            with self.assertRaises(ValueError):
                inventory(self.b, self.p | broken)

    def test_wrong_axis(self):
        with self.assertRaisesRegex(ValueError, "axis"):
            inventory(self.b, self.p | dict(up="Z"))

    def test_bad_resource(self):
        self.g["buffers"][0]["uri"] = "../other.bin"
        with self.assertRaisesRegex(ValueError, "external"):
            glb(pack(self.g))

    def test_missing_texture(self):
        self.g["textures"] = [dict(source=0)]
        with self.assertRaisesRegex(ValueError, "missing"):
            glb(pack(self.g))

    def test_dropped_action(self):
        self.g["animations"] = []
        changed = pack(self.g)
        with self.assertRaisesRegex(ValueError, "coverage"):
            inventory(changed, policy(changed))

    def test_renamed_action(self):
        self.g["animations"][0]["name"] = "Idle"
        changed = pack(self.g)
        with self.assertRaisesRegex(ValueError, "dropped animation"):
            inventory(changed, policy(changed))

    def test_missing_weights(self):
        self.g["nodes"][0]["skin"] = 0
        self.g["skins"] = [{"joints": [1]}]
        with self.assertRaisesRegex(ValueError, "missing skin weights"):
            glb(pack(self.g))

    def test_bad_animation_range(self):
        self.g["accessors"][3]["count"] = 4
        with self.assertRaisesRegex(ValueError, "bounds"):
            glb(pack(self.g))

    def test_bad_interpolation(self):
        self.g["animations"][0]["samplers"][0]["interpolation"] = "DROP"
        with self.assertRaisesRegex(ValueError, "interpolation"):
            glb(pack(self.g))

    def test_cycle(self):
        self.g["nodes"][1]["children"] = [0]
        with self.assertRaisesRegex(ValueError, "cycle"):
            glb(pack(self.g))

    def test_verbatim_reaudit_and_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "wrong.vox"
            src.write_bytes(self.b)
            evidence = root / "rights.json"
            evidence.write_bytes(stable(self.p))
            out = root / "asset"
            response = intake(src, evidence, out)
            lock = response["lock_sha256"]
            self.assertEqual(audit(out, lock)["actions"], 1)
            self.assertEqual((out / "original.glb").read_bytes(), self.b)
            with self.assertRaises(ValueError):
                intake(src, evidence, out)
            with self.assertRaisesRegex(ValueError, "lock drift"):
                audit(out, "different")
            record = json.loads((out / "assets.lock.json").read_bytes())
            record["coverage"]["actions"] = 0
            (out / "assets.lock.json").write_bytes(stable(record))
            with self.assertRaisesRegex(ValueError, "changed coverage"):
                audit(out)
