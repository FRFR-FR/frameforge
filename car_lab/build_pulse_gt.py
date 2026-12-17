#!/usr/bin/env python3
"""
NEON DISTRICT — PULSE GT original car generator.
Creates a detailed, original sports car in Blender, exports a GLB for Three.js,
renders four inspection views, and writes a structural audit report.

Run:
  blender --background --python car_lab/build_pulse_gt.py -- --mode build --output-dir output/neon_car
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector


CAR_NAME = "PULSE GT"
EXPECTED_WHEELS = ("Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR")
ASSET_COLLECTION = "CAR_ASSET"
STUDIO_COLLECTION = "PREVIEW_STUDIO"


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("build", "audit"), default="build")
    parser.add_argument("--output-dir", default="output/neon_car")
    return parser.parse_args(argv)


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for block in list(datablocks):
            if block.users == 0:
                datablocks.remove(block)
    for collection in list(bpy.data.collections):
        if collection.name not in {"Collection"}:
            bpy.data.collections.remove(collection)
    scene = bpy.context.scene
    asset = bpy.data.collections.new(ASSET_COLLECTION)
    studio = bpy.data.collections.new(STUDIO_COLLECTION)
    scene.collection.children.link(asset)
    scene.collection.children.link(studio)
    return asset, studio


def link_to(obj, collection, game_asset=True):
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    collection.objects.link(obj)
    if game_asset:
        obj["game_asset"] = True
        obj["asset_owner"] = CAR_NAME
    return obj


def make_material(name, color, metallic=0.0, roughness=0.4, emission=None, emission_strength=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, alpha)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, alpha)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = alpha
        if emission:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
            elif "Emission" in bsdf.inputs:
                bsdf.inputs["Emission"].default_value = (*emission, 1.0)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 1.0:
        try:
            mat.surface_render_method = "DITHERED"
        except Exception:
            try:
                mat.blend_method = "BLEND"
            except Exception:
                pass
    return mat


def assign_mat(obj, mat):
    if obj.data and hasattr(obj.data, "materials"):
        obj.data.materials.clear()
        obj.data.materials.append(mat)
    return obj


def cube(name, location, dimensions, mat, collection, bevel=0.0, rotation=(0, 0, 0), game_asset=True):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    obj.rotation_euler = rotation
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign_mat(obj, mat)
    if bevel > 0:
        modifier = obj.modifiers.new("Machined edge radii", "BEVEL")
        modifier.width = bevel
        modifier.segments = 3
        modifier.limit_method = "ANGLE"
        normal = obj.modifiers.new("Weighted corner normals", "WEIGHTED_NORMAL")
    link_to(obj, collection, game_asset)
    return obj


def cylinder(name, location, radius, depth, mat, collection, rotation=(0, 0, 0), vertices=48, bevel=0.0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=location, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    assign_mat(obj, mat)
    if bevel > 0:
        mod = obj.modifiers.new("Soft machined edges", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        obj.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    return link_to(obj, collection, True)


def sphere(name, location, scale, mat, collection, segments=24, rings=12):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign_mat(obj, mat)
    for face in obj.data.polygons:
        face.use_smooth = True
    return link_to(obj, collection, True)


def torus(name, location, major_radius, minor_radius, mat, collection, rotation=(0, 0, 0), major_segments=48, minor_segments=12):
    bpy.ops.mesh.primitive_torus_add(
        major_segments=major_segments,
        minor_segments=minor_segments,
        location=location,
        rotation=rotation,
        major_radius=major_radius,
        minor_radius=minor_radius,
    )
    obj = bpy.context.object
    obj.name = name
    assign_mat(obj, mat)
    for face in obj.data.polygons:
        face.use_smooth = True
    return link_to(obj, collection, True)


def mesh_object(name, vertices, faces, mat, collection, smooth=False, solidify=0.0):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.validate(verbose=False)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    assign_mat(obj, mat)
    if smooth:
        for face in mesh.polygons:
            face.use_smooth = True
    if solidify:
        mod = obj.modifiers.new("Panel thickness", "SOLIDIFY")
        mod.thickness = solidify
        mod.offset = 0.0
    obj["game_asset"] = True
    obj["asset_owner"] = CAR_NAME
    return obj


def make_loft_body(collection, body_mat):
    # The front is -X. Each station defines width and upper silhouette height.
    stations = [
        (-2.28, 0.76, 0.78),
        (-2.08, 0.88, 0.83),
        (-1.68, 0.96, 0.87),
        (-1.22, 0.94, 0.90),
        (-0.88, 0.82, 1.05),
        (-0.55, 0.70, 1.36),
        (-0.10, 0.67, 1.45),
        ( 0.40, 0.68, 1.39),
        ( 0.82, 0.79, 1.08),
        ( 1.18, 0.91, 0.94),
        ( 1.72, 0.91, 0.88),
        ( 2.12, 0.82, 0.82),
        ( 2.28, 0.68, 0.76),
    ]
    ring = [
        (-1.00, 0.52), (-0.98, 0.76), (-0.80, 0.96),
        (-0.46, 1.00), (0.00, 1.015), (0.46, 1.00),
        (0.80, 0.96), (0.98, 0.76), (1.00, 0.52), (0.00, 0.46),
    ]
    verts = []
    faces = []
    for x, width, top in stations:
        for y_factor, z_factor in ring:
            z = 0.50 + (top - 0.50) * z_factor
            verts.append((x, width * y_factor, z))
    ring_size = len(ring)
    for s in range(len(stations) - 1):
        for i in range(ring_size):
            # Leave the central upper shell open from the windscreen to the rear screen.
            # This exposes the real cockpit and keeps the side shoulders intact.
            cabin_opening = (
                stations[s][0] >= -1.22 and
                stations[s + 1][0] <= 1.18 and
                i in (3, 4)
            )
            if cabin_opening:
                continue
            a = s * ring_size + i
            b = s * ring_size + (i + 1) % ring_size
            c = (s + 1) * ring_size + (i + 1) % ring_size
            d = (s + 1) * ring_size + i
            faces.append((a, b, c, d))
    faces.append(tuple(range(ring_size - 1, -1, -1)))
    last = (len(stations) - 1) * ring_size
    faces.append(tuple(last + i for i in range(ring_size)))
    body = mesh_object("Body_Main_Continuous_Loft", verts, faces, body_mat, collection, smooth=True)
    sub = body.modifiers.new("Body surface refinement", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    body["component"] = "primary monocoque outer shell"
    return body


def add_glass_panels(collection, glass_mat, trim_mat):
    # Front windscreen and rear screen.
    mesh_object(
        "Glass_Front_Windscreen",
        [(-1.34, -0.63, 0.98), (-1.34, 0.63, 0.98), (-0.66, 0.54, 1.365), (-0.66, -0.54, 1.365)],
        [(0, 1, 2, 3)], glass_mat, collection, smooth=True, solidify=0.012
    )
    mesh_object(
        "Glass_Rear_Screen",
        [(0.48, -0.54, 1.365), (0.48, 0.54, 1.365), (1.10, 0.70, 0.99), (1.10, -0.70, 0.99)],
        [(0, 1, 2, 3)], glass_mat, collection, smooth=True, solidify=0.012
    )
    # Side glazing is split into front and rear panes, leaving a visible centre pillar.
    for sign, side in ((-1, "LEFT"), (1, "RIGHT")):
        y0 = sign * 0.645
        y1 = sign * 0.555
        mesh_object(
            f"Glass_{side}_Front_Side_Window",
            [(-0.72, y0, 1.08), (-0.13, y0, 1.105), (-0.13, y1, 1.355), (-0.62, y1, 1.365)],
            [(0, 1, 2, 3)], glass_mat, collection, smooth=True, solidify=0.009
        )
        mesh_object(
            f"Glass_{side}_Rear_Side_Window",
            [(-0.01, y0, 1.105), (0.52, y0, 1.08), (0.43, y1, 1.355), (-0.01, y1, 1.355)],
            [(0, 1, 2, 3)], glass_mat, collection, smooth=True, solidify=0.009
        )
        cube(f"Window_{side}_Centre_Pillar", (-0.07, sign * 0.62, 1.22), (0.055, 0.045, 0.31), trim_mat, collection, bevel=0.018)
    # Roof crown: gently arched, body-coloured and separate from the glass.
    roof_verts = [
        (-0.67, -0.52, 1.375), (-0.67, 0.52, 1.375),
        (-0.10, -0.55, 1.435), (-0.10, 0.55, 1.435),
        (0.45, -0.52, 1.375), (0.45, 0.52, 1.375),
    ]
    mesh_object("Roof_Crown", roof_verts, [(0, 2, 3, 1), (2, 4, 5, 3)], trim_mat, collection, smooth=True, solidify=0.035)


def add_wheel(name, x, y, collection, tire_mat, rim_mat, accent_mat):
    z = 0.48
    # A named pivot controls each wheel as a complete assembly in the runtime.
    anchor = bpy.data.objects.new(name, None)
    collection.objects.link(anchor)
    anchor.location = (x, y, z)
    anchor.empty_display_type = "CIRCLE"
    anchor.empty_display_size = 0.31
    anchor["game_asset"] = True
    anchor["asset_owner"] = CAR_NAME
    anchor["component"] = "wheel pivot; rotate for steering/spin"
    parts = []
    # Torus normal is rotated onto the wheel axle (Y).
    parts.append(torus(name + "_Tire", (x, y, z), 0.285, 0.105, tire_mat, collection, rotation=(math.pi / 2, 0, 0)))
    parts.append(cylinder(name + "_Rim_Barrel", (x, y, z), 0.225, 0.14, rim_mat, collection, rotation=(math.pi / 2, 0, 0), bevel=0.012))
    for side in (-1, 1):
        face_y = y + side * 0.078
        parts.append(torus(name + f"_Rim_Lip_{side}", (x, face_y, z), 0.198, 0.018, accent_mat, collection, rotation=(math.pi / 2, 0, 0), major_segments=40))
        parts.append(cylinder(name + f"_Hub_{side}", (x, face_y + side * 0.006, z), 0.065, 0.025, accent_mat, collection, rotation=(math.pi / 2, 0, 0), vertices=32, bevel=0.006))
        for spoke_i in range(5):
            angle = (math.tau * spoke_i / 5.0) + 0.12
            parts.append(cube(
                name + f"_Spoke_{side}_{spoke_i+1}",
                (x + math.sin(angle) * 0.105, face_y + side * 0.006, z + math.cos(angle) * 0.105),
                (0.038, 0.025, 0.205), rim_mat, collection, bevel=0.012,
                rotation=(0, angle, 0)
            ))
    # Preserve each mesh's world transform while making the wheel pivot its parent.
    for part in parts:
        part.parent = anchor
        part.matrix_parent_inverse = anchor.matrix_world.inverted()
    return anchor

def add_interior(collection, interior_mat, seat_mat, trim_mat, screen_mat, accent_mat):
    # Cabin floor and twin bucket seats.
    cube("Interior_Floor", (0.05, 0, 0.67), (2.25, 1.23, 0.12), interior_mat, collection, bevel=0.06)
    for side, label in ((-1, "Driver"), (1, "Passenger")):
        y = side * 0.36
        cube(f"{label}_Seat_Base", (0.34, y, 0.79), (0.58, 0.46, 0.14), seat_mat, collection, bevel=0.08)
        back = cube(f"{label}_Seat_Back", (0.61, y, 1.015), (0.20, 0.47, 0.52), seat_mat, collection, bevel=0.075, rotation=(0, -0.13, 0))
        cube(f"{label}_Seat_Headrest", (0.69, y, 1.205), (0.15, 0.31, 0.14), seat_mat, collection, bevel=0.052)
        cube(f"{label}_Seat_Centre_Insert", (0.46, y, 0.91), (0.18, 0.25, 0.25), trim_mat, collection, bevel=0.045, rotation=(0, -0.13, 0))
    # Dashboard sweeps across the cabin; cockpit is at the front (-X).
    cube("Dashboard_Main", (-0.72, 0, 0.99), (0.48, 1.25, 0.18), interior_mat, collection, bevel=0.07)
    cube("Dashboard_Upper_Sweep", (-0.82, 0, 1.095), (0.31, 1.14, 0.055), trim_mat, collection, bevel=0.025)
    cube("Instrument_Cluster_Display", (-0.91, -0.32, 1.105), (0.025, 0.31, 0.095), screen_mat, collection, bevel=0.012)
    cube("Centre_Infotainment_Display", (-0.91, 0.20, 1.10), (0.025, 0.34, 0.13), screen_mat, collection, bevel=0.014)
    # Driver steering wheel, hub and column.
    torus("Steering_Wheel_Rim", (-0.45, -0.38, 1.055), 0.205, 0.027, trim_mat, collection, rotation=(0, math.pi / 2, 0), major_segments=48)
    cylinder("Steering_Wheel_Hub", (-0.45, -0.38, 1.055), 0.055, 0.10, accent_mat, collection, rotation=(0, math.pi / 2, 0), vertices=32)
    for angle in (0, math.tau / 3, 2 * math.tau / 3):
        spoke = cube(
            "Steering_Wheel_Spoke",
            (-0.45, -0.38 + math.sin(angle) * 0.105, 1.055 + math.cos(angle) * 0.105),
            (0.04, 0.025, 0.17), trim_mat, collection, bevel=0.009,
            rotation=(angle, 0, 0)
        )
    cylinder("Steering_Column", (-0.28, -0.38, 1.035), 0.043, 0.28, trim_mat, collection, rotation=(0, math.pi / 2, 0), vertices=24)
    # Centre tunnel, selector and pedals.
    cube("Centre_Console", (-0.03, 0, 0.79), (0.92, 0.25, 0.18), interior_mat, collection, bevel=0.055)
    cube("Selector_Base", (-0.30, 0, 0.90), (0.20, 0.13, 0.09), trim_mat, collection, bevel=0.025)
    cylinder("Selector_Lever", (-0.31, 0, 0.985), 0.025, 0.13, accent_mat, collection, vertices=20)
    for i in range(3):
        cube(f"Driver_Pedal_{i+1}", (-1.00, -0.54 + i * 0.13, 0.76), (0.08, 0.085, 0.025), trim_mat, collection, bevel=0.008)
    # Inner door cards and grab handles.
    for sign, label in ((-1, "Left"), (1, "Right")):
        cube(f"{label}_Door_Inner_Card", (0.02, sign * 0.66, 0.88), (1.18, 0.07, 0.24), interior_mat, collection, bevel=0.04)
        cube(f"{label}_Door_Grab_Handle", (-0.05, sign * 0.71, 0.94), (0.30, 0.025, 0.025), accent_mat, collection, bevel=0.012)


def create_preview_studio(studio, floor_mat):
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, 0.13))
    ground = bpy.context.object
    ground.name = "Preview_Ground"
    assign_mat(ground, floor_mat)
    link_to(ground, studio, game_asset=False)
    world = bpy.data.worlds.new("NEON_CAR_Studio_World") if not bpy.data.worlds else bpy.data.worlds[0]
    bpy.context.scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.018, 0.025, 0.040, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.32
    light_specs = [
        ("Key_Softbox", (-3.8, -4.5, 6.5), 1550, 5.0, (0.68, 0.82, 1.0)),
        ("Fill_Softbox", (-1.5, 4.5, 4.2), 1150, 4.0, (0.28, 0.68, 1.0)),
        ("Rear_Rim_Light", (4.3, 1.0, 5.0), 1850, 3.2, (1.0, 0.30, 0.12)),
        ("Front_Strip_Light", (-4.5, 1.5, 2.8), 850, 2.4, (0.36, 0.95, 1.0)),
    ]
    for name, location, energy, size, color in light_specs:
        data = bpy.data.lights.new(name, "AREA")
        data.energy = energy
        data.shape = "DISK"
        data.size = size
        data.color = color
        obj = bpy.data.objects.new(name, data)
        studio.objects.link(obj)
        obj.location = location
        obj.rotation_euler = (Vector((0, 0, 0.85)) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return ground


def make_camera(name, location, target, studio, lens=55):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    studio.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    data.lens = lens
    data.dof.use_dof = False
    return obj


def build_car(asset, studio):
    mats = {
        "body": make_material("Paint_Deep_Electric_Cyan", (0.018, 0.34, 0.48), metallic=0.82, roughness=0.22),
        "body_dark": make_material("Carbon_Composite", (0.012, 0.022, 0.032), metallic=0.58, roughness=0.31),
        "glass": make_material("Smoked_Blue_Glass", (0.012, 0.075, 0.105), metallic=0.34, roughness=0.12, alpha=0.84),
        "tire": make_material("Performance_Tire_Rubber", (0.012, 0.014, 0.018), metallic=0.0, roughness=0.83),
        "rim": make_material("Brushed_Titanium", (0.34, 0.42, 0.47), metallic=0.9, roughness=0.24),
        "accent": make_material("Cool_Aluminium", (0.62, 0.73, 0.78), metallic=0.94, roughness=0.2),
        "interior": make_material("Cabin_Matte_Charcoal", (0.025, 0.033, 0.044), metallic=0.18, roughness=0.64),
        "seat": make_material("Seat_Deep_Navy", (0.018, 0.050, 0.070), metallic=0.08, roughness=0.72),
        "screen": make_material("Display_Blue_Emission", (0.012, 0.16, 0.22), metallic=0.25, roughness=0.2, emission=(0.04, 0.55, 0.9), emission_strength=1.4),
        "headlamp": make_material("LED_Headlamp_White", (0.8, 0.94, 1.0), metallic=0.15, roughness=0.12, emission=(0.72, 0.92, 1.0), emission_strength=3.2),
        "tail": make_material("LED_Tail_Red", (0.55, 0.015, 0.028), metallic=0.1, roughness=0.2, emission=(1.0, 0.012, 0.02), emission_strength=2.0),
        "floor": make_material("Studio_Floor", (0.026, 0.034, 0.046), metallic=0.25, roughness=0.55),
    }

    root = bpy.data.objects.new("CAR_PULSE_GT_ROOT", None)
    asset.objects.link(root)
    root.empty_display_type = "CIRCLE"
    root.empty_display_size = 0.55
    root["game_asset"] = True
    root["asset_owner"] = CAR_NAME
    root["forward_axis"] = "-X"
    root["wheelbase_m"] = 2.87
    root["body_length_m"] = 4.56
    root["body_width_m"] = 1.92
    root["body_height_m"] = 1.45

    make_loft_body(asset, mats["body"])
    add_glass_panels(asset, mats["glass"], mats["body_dark"])
    # Dark aerodynamic lower body, splitter, skirts and rear diffuser.
    cube("Front_Splitter_Carbon", (-2.19, 0, 0.515), (0.36, 1.74, 0.075), mats["body_dark"], asset, bevel=0.035)
    cube("Rear_Diffuser_Carbon", (2.13, 0, 0.51), (0.34, 1.58, 0.09), mats["body_dark"], asset, bevel=0.03)
    for sign, label in ((-1, "Left"), (1, "Right")):
        cube(f"{label}_Side_Skirt", (0.02, sign * 0.91, 0.59), (2.75, 0.10, 0.13), mats["body_dark"], asset, bevel=0.035)
        # A narrow bright sill line adds a readable side profile.
        cube(f"{label}_Sill_Accent", (0.00, sign * 0.966, 0.635), (2.25, 0.018, 0.018), mats["accent"], asset, bevel=0.007)
        cube(f"{label}_Door_Seam", (0.20, sign * 0.944, 0.82), (0.018, 0.012, 0.33), mats["body_dark"], asset, bevel=0.005)
        # Side mirror stalk and housing.
        cylinder(f"{label}_Mirror_Stalk", (-0.68, sign * 0.89, 1.06), 0.025, 0.23, mats["body_dark"], asset, rotation=(math.pi / 2, 0, 0), vertices=20)
        cube(f"{label}_Mirror_Housing", (-0.69, sign * 1.035, 1.12), (0.22, 0.17, 0.12), mats["body"], asset, bevel=0.045)
        cube(f"{label}_Mirror_Glass", (-0.575, sign * 1.04, 1.12), (0.018, 0.115, 0.072), mats["glass"], asset, bevel=0.018)
        # Front and rear fender sculpt accents.
        cube(f"{label}_Front_Fender_Vent", (-1.43, sign * 0.925, 0.86), (0.34, 0.035, 0.10), mats["body_dark"], asset, bevel=0.035)
        for slat in range(3):
            cube(f"{label}_Vent_Slat_{slat+1}", (-1.43 + (slat-1)*0.075, sign * 0.949, 0.86), (0.022, 0.018, 0.055), mats["accent"], asset, bevel=0.006)

    # Four independent wheel assemblies, named for later steering and rotation control.
    for name, x, y in (
        ("Wheel_FL", -1.43, -0.91), ("Wheel_FR", -1.43, 0.91),
        ("Wheel_RL", 1.43, -0.91), ("Wheel_RR", 1.43, 0.91),
    ):
        add_wheel(name, x, y, asset, mats["tire"], mats["rim"], mats["accent"])

    # Front lighting and sculpted intakes.
    for sign, label in ((-1, "Left"), (1, "Right")):
        cube(f"{label}_Headlamp_Housing", (-2.20, sign * 0.56, 0.795), (0.045, 0.35, 0.105), mats["body_dark"], asset, bevel=0.035)
        cube(f"{label}_Headlamp_LED", (-2.228, sign * 0.56, 0.81), (0.025, 0.27, 0.037), mats["headlamp"], asset, bevel=0.014)
        cube(f"{label}_Tail_Lamp_Housing", (2.20, sign * 0.57, 0.785), (0.045, 0.35, 0.095), mats["body_dark"], asset, bevel=0.03)
        cube(f"{label}_Tail_Lamp_LED", (2.228, sign * 0.57, 0.79), (0.024, 0.27, 0.035), mats["tail"], asset, bevel=0.012)
    cube("Front_Centre_Intake", (-2.22, 0, 0.655), (0.055, 0.60, 0.16), mats["body_dark"], asset, bevel=0.035)
    for sign in (-1, 1):
        cube("Front_Corner_Intake", (-2.18, sign * 0.78, 0.66), (0.08, 0.18, 0.12), mats["body_dark"], asset, bevel=0.025)
    # Rear aero element and twin exhaust finishers.
    for sign in (-1, 1):
        cube("Rear_Wing_Pylon", (1.87, sign * 0.50, 1.03), (0.10, 0.07, 0.27), mats["body_dark"], asset, bevel=0.025)
        cylinder("Exhaust_Outer", (2.27, sign * 0.42, 0.59), 0.075, 0.11, mats["accent"], asset, rotation=(0, math.pi/2, 0), vertices=32, bevel=0.008)
        cylinder("Exhaust_Inner", (2.335, sign * 0.42, 0.59), 0.045, 0.02, mats["body_dark"], asset, rotation=(0, math.pi/2, 0), vertices=32)
    cube("Rear_Aero_Blade", (1.88, 0, 1.18), (0.30, 1.60, 0.075), mats["body_dark"], asset, bevel=0.035)
    # Discreet body details.
    cube("Front_Badge_Plate", (-2.235, 0, 0.72), (0.02, 0.19, 0.045), mats["accent"], asset, bevel=0.012)
    cube("Rear_Badge_Plate", (2.235, 0, 0.69), (0.02, 0.22, 0.045), mats["accent"], asset, bevel=0.012)
    for sign in (-1, 1):
        cube("Bonnet_Gill", (-1.68, sign * 0.30, 0.905), (0.28, 0.045, 0.018), mats["body_dark"], asset, bevel=0.008)

    add_interior(asset, mats["interior"], mats["seat"], mats["body_dark"], mats["screen"], mats["accent"])

    # Parent all car components to a single asset root, retaining named pieces.
    for obj in list(asset.objects):
        if obj is not root and obj.parent is None:
            obj.parent = root

    create_preview_studio(studio, mats["floor"])
    cameras = {
        "01_front_three_quarter.png": make_camera("Camera_Front_ThreeQuarter", (-5.7, -5.4, 2.55), (0, 0, 0.90), studio, 58),
        "02_rear_three_quarter.png": make_camera("Camera_Rear_ThreeQuarter", (5.6, 5.2, 2.45), (0, 0, 0.88), studio, 58),
        "03_side_profile.png": make_camera("Camera_Side_Profile", (-0.1, -7.4, 1.75), (0, 0, 0.86), studio, 62),
        "04_drivers_cockpit.png": make_camera("Camera_Driver_Cockpit", (0.90, -0.36, 1.18), (-1.38, -0.36, 1.02), studio, 48),
    }
    return cameras


def count_asset_triangles(asset_collection):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total = 0
    mesh_count = 0
    object_count = 0
    wheel_objects = set()
    for obj in asset_collection.objects:
        if obj.get("game_asset"):
            object_count += 1
            if obj.name in EXPECTED_WHEELS:
                wheel_objects.add(obj.name)
        if obj.type == "MESH" and obj.get("game_asset"):
            mesh_count += 1
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            try:
                mesh.calc_loop_triangles()
                total += len(mesh.loop_triangles)
            finally:
                evaluated.to_mesh_clear()
    return {
        "game_asset_object_count": object_count,
        "mesh_object_count": mesh_count,
        "evaluated_triangle_count": total,
        "wheel_anchor_names_found": sorted(wheel_objects),
        "wheel_anchor_count": len(wheel_objects),
    }


def write_audit(asset, output_dir):
    stats = count_asset_triangles(asset)
    required = [
        "Body_Main_Continuous_Loft",
        "Glass_Front_Windscreen",
        "Glass_Rear_Screen",
        "Roof_Crown",
        "Dashboard_Main",
        "Steering_Wheel_Rim",
        "Driver_Seat_Base",
        "Passenger_Seat_Base",
    ]
    names = {obj.name for obj in asset.objects}
    missing = [name for name in required if name not in names]
    missing_wheels = [name for name in EXPECTED_WHEELS if name not in names]
    checks = {
        "required_geometry_present": not missing,
        "four_wheel_assemblies_present": not missing_wheels,
        "four_named_wheel_anchors_present": stats["wheel_anchor_count"] == 4,
        "body_shell_present": "Body_Main_Continuous_Loft" in names,
        "interior_present": "Dashboard_Main" in names and "Steering_Wheel_Rim" in names,
        "browser_export_expected": True,
    }
    report = {
        "project": "NEON DISTRICT",
        "car": CAR_NAME,
        "status": "PASS" if all(checks.values()) else "FAIL",
        "coordinate_system": {"forward": "-X", "up": "+Z", "units": "metres"},
        "nominal_dimensions_metres": {"length": 4.56, "width": 1.92, "height": 1.45},
        "checks": checks,
        "missing_required_objects": missing,
        "missing_wheel_assemblies": missing_wheels,
        "geometry": stats,
        "deliverables": [
            "PULSE_GT.blend",
            "PULSE_GT.glb",
            "01_front_three_quarter.png",
            "02_rear_three_quarter.png",
            "03_side_profile.png",
            "04_drivers_cockpit.png",
        ],
        "notes": [
            "Original procedural design; no real vehicle brand or logo is used.",
            "Four wheel assemblies are separate mesh groups for later runtime steering and rotation.",
            "This is the first-car asset stage; driving physics and the city are separate later stages.",
        ],
    }
    path = output_dir / "PULSE_GT_AUDIT.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("AUDIT_REPORT", json.dumps(report, sort_keys=True))
    if report["status"] != "PASS":
        raise RuntimeError("PULSE GT asset audit failed")
    return report


def render_previews(cameras, output_dir):
    scene = bpy.context.scene
    # CPU Cycles avoids creating an EGL/OpenGL context on headless GitHub runners.
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        scene.view_settings.view_transform = "Standard"
    for filename, camera in cameras.items():
        scene.camera = camera
        scene.render.filepath = str(output_dir / filename)
        # For the diagnostic cockpit view only, temporarily hide the exterior
        # shell/glazing so the seat, dashboard and steering wheel can be inspected.
        # The exported GLB is not modified by these preview-only visibility flags.
        temporarily_hidden = []
        if filename == "04_drivers_cockpit.png":
            hide_names = {
                "Body_Main_Continuous_Loft",
                "Roof_Crown",
                "Window_Left_Centre_Pillar",
                "Window_Right_Centre_Pillar",
            }
            for obj in bpy.data.objects:
                if obj.name in hide_names or obj.name.startswith("Glass_"):
                    temporarily_hidden.append((obj, obj.hide_render))
                    obj.hide_render = True
        try:
            bpy.ops.render.render(write_still=True)
        finally:
            for obj, was_hidden in temporarily_hidden:
                obj.hide_render = was_hidden


def export_glb(asset_collection, output_dir):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in asset_collection.objects:
        if obj.get("game_asset"):
            obj.select_set(True)
    bpy.context.view_layer.objects.active = next(
        (obj for obj in asset_collection.objects if obj.name == "CAR_PULSE_GT_ROOT"), None
    )
    path = output_dir / "PULSE_GT.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
    )
    if not path.exists() or path.stat().st_size < 10000:
        raise RuntimeError("GLB export missing or unexpectedly small")
    print(f"GLB_EXPORT_OK path={path} bytes={path.stat().st_size}")


def main():
    args = parse_args()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    asset, studio = clear_scene()
    cameras = build_car(asset, studio)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(output_dir / "preview.png")
    scene.render.fps = 30
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True

    blend_path = output_dir / "PULSE_GT.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    print(f"BLEND_SAVE_OK path={blend_path} bytes={blend_path.stat().st_size}")

    export_glb(asset, output_dir)
    report = write_audit(asset, output_dir)
    if args.mode == "build":
        render_previews(cameras, output_dir)
    print("PULSE_GT_BUILD_COMPLETE", report["status"])


if __name__ == "__main__":
    main()
