"""Optional Blender 4.3 CPU study. Called only with the pinned KayKit Knight."""

import json
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

src, folder, size, samples = sys.argv[sys.argv.index("--") + 1 :]
folder = Path(folder)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
scene = bpy.context.scene
rig = bpy.data.objects["Rig"]
rig.animation_data.use_nla = False
rig.animation_data.action = bpy.data.actions["1H_Melee_Attack_Chop_Rig"]
end = rig.animation_data.action.frame_range[1]
meshes = []
for obj in list(scene.objects):
    if obj.type == "MESH":
        if obj.name.startswith("Knight_") or obj.name == "1H_Sword":
            obj.hide_render = False
            meshes.append(obj)
        else:
            obj.hide_render = True
samples = int(samples)
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = samples
scene.cycles.use_denoising = False
scene.cycles.use_adaptive_sampling = False
scene.cycles.seed = 45
scene.cycles.max_bounces = 1
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
scene.cycles.sample_clamp_indirect = 1.0
scene.render.resolution_percentage = 100
scene.render.resolution_x = scene.render.resolution_y = int(size)
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.world = bpy.data.worlds.new("slate")
scene.world.color = (0.085, 0.112, 0.19)
bpy.ops.object.camera_add(location=(3.7, -6.6, 2.78))
camera = scene.camera = bpy.context.object
camera.data.type = "ORTHO"


def aim(o, center):
    o.rotation_euler = (Vector(center) - o.location).to_track_quat("-Z", "Y").to_euler()


def lamp(pos, color, power, width):
    bpy.ops.object.light_add(type="AREA", location=pos)
    o = bpy.context.object
    aim(o, (0, 0, 1))
    o.data.energy = power
    o.data.color = color
    o.data.shape = "DISK"
    o.data.size = width


lamp((-3, -4, 5), (1, 0.83, 0.62), 530, 3)
lamp((4, 1, 3), (0.37, 0.63, 1), 540, 2)
lamp((-2, 3, 3), (1, 0.45, 0.15), 430, 2)
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, -0.002))
floor = bpy.context.object
mat = bpy.data.materials.new("Stage")
mat.diffuse_color = (0.027, 0.045, 0.092, 1)
floor.data.materials.append(mat)


def points(phase):
    at = phase * end
    scene.frame_set(int(at), subframe=at - int(at))
    graph = bpy.context.evaluated_depsgraph_get()
    points = []
    for m in meshes:
        o = m.evaluated_get(graph)
        points.extend(tuple(o.matrix_world @ v.co) for v in o.data.vertices)
    return np.array(points)


phases = (0.18, 0.46, 0.73)
weighted = [points(p) for p in phases]
# Same lens and bounding volume for all six images.
stack = np.concatenate(weighted)
center = Vector((stack.min(0) + stack.max(0)) / 2)
aim(camera, center)
bpy.context.view_layer.update()
view = np.array(camera.matrix_world.inverted())
xy = (stack @ view[:3, :3].T + view[:3, 3])[:, :2]
camera.data.ortho_scale = float(2.28 * np.abs(xy).max())
report = dict(
    source="KayKit Adventurers 1.0 Knight / Kay Lousberg / CC0-1.0",
    blender=bpy.app.version_string,
    action=rig.animation_data.action.name,
    phases=phases,
    vertices=len(stack) // len(phases),
    samples=samples,
    size=int(size),
    seconds={},
    measurements=[],
)
for mode in ("weighted", "rigid"):
    if mode == "rigid":
        edited = 0
        for m in meshes:
            for v in m.data.vertices:
                if not v.groups:
                    continue
                edited += int(sum(g.weight > 0.001 for g in v.groups) > 1)
                dominant = max(v.groups, key=lambda g: g.weight).group
                for g in v.groups:
                    g.weight = float(g.group == dominant)
            m.data.update()
        report["multi_weight_vertices"] = edited
    start = time.perf_counter()
    for i, p in enumerate(phases):
        xyz = points(p)
        if mode == "rigid":
            delta = np.linalg.norm(xyz - weighted[i], axis=1)
            report["measurements"].append(
                dict(
                    phase=p,
                    max_mm=float(1000 * delta.max()),
                    p95_mm=float(1000 * np.percentile(delta, 95)),
                    changed_over_mm=int(sum(delta > 0.001)),
                )
            )
        scene.render.filepath = str(folder / f"{mode}-{i}.png")
        bpy.ops.render.render(write_still=True)
    report["seconds"][mode] = time.perf_counter() - start
(folder / "metrics.json").write_text(json.dumps(report, indent=2))
