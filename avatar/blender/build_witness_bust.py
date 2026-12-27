"""Headless Blender 5.3 pipeline: anatomical depth map, morphable .glb bust & preview.

Usage:
    blender --background --python avatar/blender/build_witness_bust.py

Outputs:
    interfaces/ps5-ui/assets/avatar/depth.png
    interfaces/ps5-ui/assets/avatar/witness_bust.glb
    interfaces/ps5-ui/assets/avatar/blender_studio_preview.png
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy  # type: ignore
import numpy as np  # type: ignore

ROOT = Path(__file__).resolve().parent.parent.parent
AVATAR_DIR = ROOT / "interfaces" / "ps5-ui" / "assets" / "avatar"
TEXTURE_PATH = AVATAR_DIR / "neutral.jpg"
DEPTH_OUT = AVATAR_DIR / "depth.png"
GLB_OUT = AVATAR_DIR / "witness_bust.glb"
PREVIEW_OUT = AVATAR_DIR / "blender_studio_preview.png"


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def generate_anatomical_depth_map(width: int = 864, height: int = 1152) -> np.ndarray:
    """Build a silky-smooth landmark-registered facial depth map (0=bg, 1=nose tip)."""
    xs = np.linspace(0.0, 1.0, width, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, height, dtype=np.float32)
    u, v = np.meshgrid(xs, ys)

    cx = 0.502
    dx = u - cx

    # Smooth wide cranial oval (no pinched temples, gentle fade into dark backdrop)
    head_r2 = (dx / 0.255) ** 2 + ((v - 0.355) / 0.258) ** 2
    head_dome = np.exp(-head_r2 * 1.45) * 0.68

    # Subtle gentle anatomical modulation (avoid harsh double-shading on real studio photo)
    nose = np.exp(-((dx / 0.044) ** 2) - (((v - 0.408) / 0.064) ** 2)) * 0.14
    nose_tip = np.exp(-((dx / 0.034) ** 2) - (((v - 0.428) / 0.032) ** 2)) * 0.08
    cheek_l = np.exp(-(((dx + 0.095) / 0.085) ** 2) - (((v - 0.415) / 0.072) ** 2))
    cheek_r = np.exp(-(((dx - 0.095) / 0.085) ** 2) - (((v - 0.415) / 0.072) ** 2))
    cheeks = (cheek_l + cheek_r) * 0.055
    chin = np.exp(-((dx / 0.088) ** 2) - (((v - 0.540) / 0.052) ** 2)) * 0.065

    # Curved organic neck + sloping shoulders (ZERO horizontal shelf line!)
    neck = np.exp(-((dx / 0.125) ** 2) - (((v - 0.635) / 0.125) ** 2)) * 0.34
    shoulder_v = 0.695 + (np.abs(dx) / 0.50) ** 1.65 * 0.24
    shoulder_ramp = 1.0 / (1.0 + np.exp(-np.clip((v - shoulder_v) * 14.0, -30.0, 30.0)))
    shoulder_width = np.exp(-((dx / 0.48) ** 2) * 1.15)
    torso = shoulder_ramp * shoulder_width * 0.46

    depth = np.maximum.reduce([head_dome, neck, torso]) + nose + nose_tip + cheeks + chin
    depth = np.clip(depth, 0.0, 1.0)
    # Soft outer edge feather so GLSL parallax never pulls frame borders
    edge_x = np.clip(np.minimum(u, 1.0 - u) / 0.06, 0.0, 1.0)
    edge_y = np.clip(np.minimum(v, 1.0 - v) / 0.06, 0.0, 1.0)
    depth = depth * (edge_x ** 0.7) * (edge_y ** 0.5)

    max_val = float(depth.max())
    if max_val > 1e-4:
        depth = depth / max_val * 0.96

    img = bpy.data.images.new("WITNESS_Depth", width=width, height=height, alpha=False)
    flipped = depth[::-1]
    rgba = np.ones((height, width, 4), dtype=np.float32)
    rgba[:, :, 0] = flipped
    rgba[:, :, 1] = flipped
    rgba[:, :, 2] = flipped
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = str(DEPTH_OUT)
    img.file_format = "PNG"
    img.save()
    return depth


def create_relief_head(depth_map: np.ndarray) -> bpy.types.Object:
    dh, dw = depth_map.shape
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=96, y_subdivisions=128, size=1.0)
    obj = bpy.context.active_object
    obj.name = "WITNESS_Persona_Mesh"
    obj.scale = (0.75, 1.0, 1.0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    mesh = obj.data
    for v in mesh.vertices:
        u = np.clip((v.co.x / 0.75) + 0.5, 0.0, 1.0)
        vv = np.clip(0.5 - v.co.y, 0.0, 1.0)  # top-down sample matching depth_map
        px = min(dw - 1, int(u * (dw - 1)))
        py = min(dh - 1, int(vv * (dh - 1)))
        v.co.z = float(depth_map[py, px]) * 0.22

    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        for loop_idx in poly.loop_indices:
            vert = mesh.vertices[mesh.loops[loop_idx].vertex_index]
            u = (vert.co.x / 0.75) + 0.5
            v_coord = vert.co.y + 0.5
            uv_layer.data[loop_idx].uv = (u, v_coord)

    # Basis + ARKit-inspired shape keys aligned to measured landmarks (top-down vv)
    obj.shape_key_add(name="Basis", from_mix=False)

    mouth_key = obj.shape_key_add(name="mouth_open", from_mix=False)
    for i, v in enumerate(mesh.vertices):
        u = (v.co.x / 0.75) + 0.5
        vv = 0.5 - v.co.y
        w = math.exp(-(((u - 0.502) / 0.068) ** 2) - (((vv - 0.495) / 0.032) ** 2))
        mouth_key.data[i].co.y -= 0.015 * w
        mouth_key.data[i].co.z -= 0.009 * w

    blink_key = obj.shape_key_add(name="blink", from_mix=False)
    for i, v in enumerate(mesh.vertices):
        u = (v.co.x / 0.75) + 0.5
        vv = 0.5 - v.co.y
        eye_l = math.exp(-(((u - 0.414) / 0.042) ** 2) - (((vv - 0.344) / 0.020) ** 2))
        eye_r = math.exp(-(((u - 0.590) / 0.042) ** 2) - (((vv - 0.344) / 0.020) ** 2))
        blink_key.data[i].co.y -= 0.009 * (eye_l + eye_r)

    brow_key = obj.shape_key_add(name="brow_raise", from_mix=False)
    for i, v in enumerate(mesh.vertices):
        u = (v.co.x / 0.75) + 0.5
        vv = 0.5 - v.co.y
        w = math.exp(-(((u - 0.502) / 0.145) ** 2) - (((vv - 0.312) / 0.028) ** 2))
        brow_key.data[i].co.y += 0.012 * w

    smile_key = obj.shape_key_add(name="smile", from_mix=False)
    for i, v in enumerate(mesh.vertices):
        u = (v.co.x / 0.75) + 0.5
        vv = 0.5 - v.co.y
        cl = math.exp(-(((u - 0.435) / 0.036) ** 2) - (((vv - 0.484) / 0.026) ** 2))
        cr = math.exp(-(((u - 0.569) / 0.036) ** 2) - (((vv - 0.484) / 0.026) ** 2))
        smile_key.data[i].co.y += 0.008 * (cl + cr)
        smile_key.data[i].co.x += 0.006 * (cr - cl)

    for poly in mesh.polygons:
        poly.use_smooth = True
    return obj


def attach_material(obj: bpy.types.Object) -> None:
    mat = bpy.data.materials.new(name="WITNESS_Portrait_Mat")
    nt = mat.node_tree
    if nt is None:
        mat.use_nodes = True
        nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.58
    bsdf.inputs["Specular IOR Level"].default_value = 0.28

    tex = nt.nodes.new("ShaderNodeTexImage")
    if TEXTURE_PATH.is_file():
        img = bpy.data.images.load(str(TEXTURE_PATH))
        img.pack()
        tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    obj.data.materials.append(mat)


def setup_studio_camera_and_lights() -> None:
    scene = bpy.context.scene
    world = bpy.data.worlds.new("ObsidianWorld")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.008, 0.012, 0.018, 1.0)
        bg.inputs["Strength"].default_value = 0.65

    key_data = bpy.data.lights.new("KeyLight", type="AREA")
    key_data.energy = 21.0
    key_data.size = 1.6
    key_data.color = (1.0, 0.96, 0.91)
    key_obj = bpy.data.objects.new("KeyLight", key_data)
    bpy.context.collection.objects.link(key_obj)
    key_obj.location = (-1.1, -0.9, 1.6)
    key_obj.rotation_euler = (math.radians(32), 0, math.radians(-38))

    rim_data = bpy.data.lights.new("RimLight", type="AREA")
    rim_data.energy = 15.0
    rim_data.size = 1.2
    rim_data.color = (0.66, 0.78, 0.94)
    rim_obj = bpy.data.objects.new("RimLight", rim_data)
    bpy.context.collection.objects.link(rim_obj)
    rim_obj.location = (1.1, 0.8, 1.2)
    rim_obj.rotation_euler = (math.radians(48), 0, math.radians(142))

    cam_data = bpy.data.cameras.new("StudioCam")
    cam_data.lens = 85.0
    cam_obj = bpy.data.objects.new("StudioCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    cam_obj.location = (0.0, 0.0, 2.35)
    cam_obj.rotation_euler = (0.0, 0.0, 0.0)
    scene.camera = cam_obj

    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 540
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(PREVIEW_OUT)


def main() -> None:
    clear_scene()
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    depth_map = generate_anatomical_depth_map(864, 1152)
    obj = create_relief_head(depth_map)
    attach_material(obj)
    setup_studio_camera_and_lights()

    bpy.ops.export_scene.gltf(
        filepath=str(GLB_OUT),
        export_format="GLB",
        export_morph=True,
        export_texcoords=True,
        export_materials="EXPORT",
    )
    bpy.ops.render.render(write_still=True)
    print(f"Generated {DEPTH_OUT}, exported {GLB_OUT}, rendered {PREVIEW_OUT}")


if __name__ == "__main__":
    main()
