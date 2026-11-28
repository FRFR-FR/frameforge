#!/usr/bin/env python3
"""Render an imported JangaFX OpenVDB fire sequence as RGBA PNG frames with Blender."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def arguments():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--vdb-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--inspect-only", action="store_true")
    parser.add_argument("--bounds-json", required=True)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--frames", type=int, default=240)
    return parser.parse_args(argv)


def find_sequence(root: Path):
    candidates = list(root.rglob("*.vdb")) + list(root.rglob("*.VDB"))
    if len(candidates) < 50:
        raise RuntimeError("The archive did not contain a 50+ frame OpenVDB sequence.")
    groups = {}
    for path in candidates:
        match = re.match(r"^(.*?)(\d+)$", path.stem)
        if match:
            prefix, number = match.group(1), int(match.group(2))
            groups.setdefault((str(path.parent), prefix), []).append((number, path))
    if not groups:
        raise RuntimeError("OpenVDB files do not have frame-number suffixes; cannot safely build a sequence.")
    group = max(groups.values(), key=len)
    group.sort(key=lambda item: item[0])
    if len(group) < 50 or len(group) > 200:
        raise RuntimeError("The selected VDB sequence has an unexpected frame count: %d." % len(group))
    numbers = [item[0] for item in group]
    if len(set(numbers)) != len(numbers) or numbers != list(range(numbers[0], numbers[0] + len(numbers))):
        raise RuntimeError("VDB frame numbers are duplicated or contain gaps.")
    return [item[1] for item in group]


def prepare_sequence(files, work_dir: Path):
    sequence_dir = work_dir / "sequence"
    sequence_dir.mkdir(parents=True, exist_ok=True)
    output = []
    for index, source in enumerate(files, 1):
        target = sequence_dir / ("simple_fire_%04d.vdb" % index)
        if not target.exists():
            try:
                os.symlink(source.resolve(), target)
            except OSError:
                shutil.copy2(source, target)
        output.append(target)
    return output


def create_volume(vdb_files, bounds_path: Path):
    # Use Blender's supported importer so it opens the OpenVDB file through
    # the same native path as File > Import > OpenVDB.
    bpy.ops.object.select_all(action="DESELECT")
    imported = bpy.ops.object.volume_import(
        filepath=str(vdb_files[0]),
        use_sequence_detection=True,
        align="WORLD",
        location=(0.0, 0.0, 0.0),
    )
    if "FINISHED" not in imported:
        raise RuntimeError("Blender's native OpenVDB volume importer did not finish.")
    obj = bpy.context.object
    if obj is None or obj.type != "VOLUME":
        raise RuntimeError("Blender's OpenVDB importer did not create a Volume object.")

    volume = obj.data
    volume.filepath = str(vdb_files[0])
    volume.is_sequence = True
    volume.frame_start = 1
    volume.frame_duration = len(vdb_files)
    volume.frame_offset = 0
    volume.sequence_mode = "PING_PONG"

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_set(1)
    bpy.context.view_layer.update()
    grids_collection = volume.grids
    if hasattr(grids_collection, "load"):
        grids_collection.load()
    bpy.context.view_layer.update()
    grids = [grid.name for grid in volume.grids]
    if not grids:
        loaded = getattr(grids_collection, "is_loaded", None)
        error = getattr(grids_collection, "error_message", "")
        frame_path = getattr(grids_collection, "frame_filepath", "")
        raise RuntimeError(
            "Blender could not load the OpenVDB grids. "
            "is_loaded=%r, frame=%r, path=%r, error=%r, first_file=%r"
            % (loaded, getattr(grids_collection, "frame", None), frame_path, error, str(vdb_files[0]))
        )
    for grid in volume.grids:
        if hasattr(grid, "load"):
            grid.load()
    if hasattr(volume.grids, "active_index"):
        volume.grids.active_index = 0
    bpy.context.view_layer.update()
    grids = [grid.name for grid in volume.grids]
    names = set(grids)

    bounds = json.loads(bounds_path.read_text(encoding="utf-8"))
    chosen_name = bounds["camera_bounds_grid"]
    voxel_min = bounds["camera_bounds_min"]
    voxel_max = bounds["camera_bounds_max"]
    selected_grid = next((grid for grid in volume.grids if grid.name == chosen_name), volume.grids[0])
    transform = selected_grid.matrix_object
    corners = []
    # evalActiveVoxelBoundingBox returns inclusive voxel coordinates.
    for x in (voxel_min[0], voxel_max[0] + 1):
        for y in (voxel_min[1], voxel_max[1] + 1):
            for z in (voxel_min[2], voxel_max[2] + 1):
                corners.append(transform @ Vector((float(x), float(y), float(z))))
    local_min = Vector((min(p.x for p in corners), min(p.y for p in corners), min(p.z for p in corners)))
    local_max = Vector((max(p.x for p in corners), max(p.y for p in corners), max(p.z for p in corners)))
    centre = (local_min + local_max) * 0.5
    local_size = local_max - local_min
    height = max(float(local_size.z), float(local_size.x), float(local_size.y))
    if height <= 0:
        raise RuntimeError("OpenVDB active voxel bounds are degenerate: " + json.dumps(bounds))
    scale = 3.8 / height
    obj.scale = (scale, scale, scale)
    obj.location = (-centre.x * scale, -centre.y * scale, -centre.z * scale)
    world_size = [float(local_size[i]) * scale for i in range(3)]

    material = bpy.data.materials.new("JangaFX Simple Fire — blackbody volume")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    shader = nodes.new("ShaderNodeVolumePrincipled")
    shader.inputs["Color"].default_value = (0.24, 0.12, 0.055, 1.0)
    shader.inputs["Density"].default_value = 1.0
    # JangaFX's Blender export guidance maps its "flames" grid to the
    # Principled Volume Temperature Attribute. This Simple Fire archive
    # exposes "temperature" and "flames" (not a grid named "density"), so
    # use "temperature" as the density field and "flames" for blackbody heat.
    if "density" in names:
        shader.inputs["Density Attribute"].default_value = "density"
    elif "temperature" in names:
        shader.inputs["Density Attribute"].default_value = "temperature"
    elif "flames" in names:
        shader.inputs["Density Attribute"].default_value = "flames"

    if "flames" in names:
        shader.inputs["Temperature Attribute"].default_value = "flames"
        shader.inputs["Blackbody Intensity"].default_value = 1.35
    elif "temperature" in names:
        shader.inputs["Temperature Attribute"].default_value = "temperature"
        shader.inputs["Blackbody Intensity"].default_value = 1.35
    elif "flames" in names:
        shader.inputs["Emission Strength"].default_value = 2.0
        shader.inputs["Emission Color"].default_value = (1.0, 0.16, 0.025, 1.0)
    nodes.active = shader
    material.node_tree.links.new(shader.outputs["Volume"], output.inputs["Volume"])
    obj.data.materials.append(material)
    bpy.context.view_layer.update()

    bpy.context.view_layer.update()
    return obj, grids, world_size

def setup_scene(obj, world_size, args):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = False  # Ubuntu Blender build lacks OpenImageDenoiser
    if hasattr(scene.cycles, "volume_step_rate"):
        scene.cycles.volume_step_rate = 0.8
    scene.render.resolution_x = args.width
    scene.render.resolution_y = args.height
    scene.render.resolution_percentage = 100
    scene.render.fps = args.fps
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "AgX"

    world = bpy.data.worlds.new("Transparent studio world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0
    scene.world = world

    dims = Vector(obj.dimensions)
    camera_data = bpy.data.cameras.new("Fire volume camera")
    camera = bpy.data.objects.new("Fire volume camera", camera_data)
    scene.collection.objects.link(camera)
    max_dim = max(world_size)
    camera.location = Vector((0.0, -max_dim * 2.2, max_dim * 0.04))
    direction = Vector((0.0, 0.0, 0.0)) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    camera_data.type = "ORTHO"
    aspect = float(args.width) / float(args.height)
    camera_data.ortho_scale = max(world_size[0], world_size[2] * aspect, world_size[1]) * 1.28
    camera_data.dof.use_dof = False
    scene.camera = camera

    # No generated fire, particles, meshes or simulated substitutes are added.
    # The only visible effect source is the imported OpenVDB sequence.
    scene.frame_start = 1
    scene.frame_end = args.frames
    scene.render.filepath = str(Path(args.output_dir) / "fire_")
    scene.render.use_file_extension = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.compression = 8
    return scene


def main():
    args = arguments()
    vdb_root = Path(args.vdb_dir).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    files = find_sequence(vdb_root)
    work_dir = Path(os.environ.get("VDB_SEQUENCE_WORKDIR", str(output.parent / "blender-work"))).resolve()
    sequence = prepare_sequence(files, work_dir)
    bounds_path = Path(args.bounds_json).resolve()
    obj, grids, world_size = create_volume(sequence, bounds_path)
    report = {
        "asset": "JangaFX Simple Fire",
        "source_type": "imported OpenVDB volume sequence",
        "vdb_frame_count": len(sequence),
        "first_vdb": sequence[0].name,
        "grid_names": grids,
        "world_bounds_size": world_size,
        "voxel_bounds_source": str(bounds_path),
        "render_engine": "Blender Cycles CPU",
        "render_resolution": [args.width, args.height],
        "render_fps": args.fps,
        "frames_to_render": args.frames,
        "procedural_fire_created": False,
        "mesh_fire_created": False
    }
    (output / "blender-vdb-inspection.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)
    if args.inspect_only:
        return
    scene = setup_scene(obj, world_size, args)
    for frame in range(1, args.frames + 1):
        scene.frame_set(frame)
        scene.render.filepath = str(output / f"fire_{frame:04d}.png")
        bpy.ops.render.render(write_still=True)
    rendered = sorted(output.glob("fire_*.png"))
    if len(rendered) != args.frames:
        raise RuntimeError("Blender did not render the complete RGBA fire frame sequence.")
    if any(path.stat().st_size < 1000 for path in rendered):
        raise RuntimeError("One or more Blender fire frames are unexpectedly small.")
    report["rendered_png_frames"] = len(rendered)
    report["rendered_png_bytes"] = sum(path.stat().st_size for path in rendered)
    (output / "blender-vdb-inspection.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("PASS: rendered %d imported VDB frames as RGBA PNGs." % len(rendered), flush=True)


if __name__ == "__main__":
    main()
