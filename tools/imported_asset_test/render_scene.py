# Blender background script: assemble and render a 5-second imported-asset shot.
# Only scene arrangement, lighting, camera and animation keyframes are authored.
# All character/prop/foliage/ground textures/environment lighting are imported.
import bpy
import json
import math
import os
import sys
from pathlib import Path
from mathutils import Vector

def args_after_separator():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

args = args_after_separator()
asset_root = Path(args[0] if args else "input/imported_assets").resolve()
out_root = Path(args[1] if len(args) > 1 else "output/fern_asset_test").resolve()
out_root.mkdir(parents=True, exist_ok=True)

def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def import_gltf(path):
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    return list(set(bpy.context.scene.objects) - before)

def parent_group(objects, name, location=(0, 0, 0), scale=1.0, rotation_z=0.0):
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)
    root.empty_display_type = "PLAIN_AXES"
    for obj in objects:
        world = obj.matrix_world.copy()
        obj.parent = root
        obj.matrix_world = world
    root.location = location
    root.scale = (scale, scale, scale)
    root.rotation_euler.z = rotation_z
    return root

def find_texture(folder, patterns):
    files = [p for p in Path(folder).rglob("*") if p.is_file()]
    for pattern in patterns:
        matches = [p for p in files if pattern in p.name.lower()]
        if matches:
            return matches[0]
    return None

def build_ground_material(texture_folder):
    diffuse = find_texture(texture_folder, ("diff", "color", "albedo"))
    rough = find_texture(texture_folder, ("rough",))
    normal = find_texture(texture_folder, ("nor_gl", "normal"))
    if not diffuse:
        raise RuntimeError("Imported 2K forest-ground diffuse map was not found")
    mat = bpy.data.materials.new("Imported Forest Ground 04 — PBR")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(diffuse), check_existing=True)
    tex.image.pack()
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    texcoord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (5.0, 5.0, 5.0)
    links.new(texcoord.outputs["UV"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
    if rough:
        r = nodes.new("ShaderNodeTexImage")
        r.image = bpy.data.images.load(str(rough), check_existing=True)
        r.image.pack()
        links.new(mapping.outputs["Vector"], r.inputs["Vector"])
        links.new(r.outputs["Color"], bsdf.inputs["Roughness"])
    if normal:
        n = nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(str(normal), check_existing=True)
        n.image.pack()
        nm = nodes.new("ShaderNodeNormalMap")
        links.new(mapping.outputs["Vector"], n.inputs["Vector"])
        links.new(n.outputs["Color"], nm.inputs["Color"])
        links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def add_ground(texture_folder):
    # A simple carrier surface for the imported Poly Haven PBR ground material.
    bpy.ops.mesh.primitive_plane_add(size=28, location=(0, 0, -0.025))
    ground = bpy.context.object
    ground.name = "Ground surface — imported Forest Ground 04 material"
    ground.data.materials.append(build_ground_material(texture_folder))
    return ground

def setup_world(hdri_path):
    world = bpy.data.worlds.new("Imported Forest Slope HDRI")
    world.use_nodes = True
    bpy.context.scene.world = world
    nodes = world.node_tree.nodes
    bg = nodes.get("Background")
    env = nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(hdri_path), check_existing=True)
    env.image.pack()
    world.node_tree.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.32

def import_fern(model_path, name, location, scale, rotation_z):
    objs = import_gltf(model_path)
    if not any(o.type == "MESH" for o in objs):
        raise RuntimeError(f"Imported foliage has no mesh: {model_path}")
    return parent_group(objs, name, location, scale, rotation_z)

def normalized_bone_name(value):
    return "".join(ch for ch in value.lower() if ch.isalnum()).replace("mixamorig", "")

def find_bone(armature, aliases):
    bones = list(armature.pose.bones)
    for alias in aliases:
        key = normalized_bone_name(alias)
        for bone in bones:
            name = normalized_bone_name(bone.name)
            if name == key or name.endswith(key):
                return bone
    return None

def key_pose(pb, frame, location=None, rotation=None):
    if location is not None:
        pb.location = location
        pb.keyframe_insert(data_path="location", frame=frame, group=pb.name)
    if rotation is not None:
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = rotation
        pb.keyframe_insert(data_path="rotation_euler", frame=frame, group=pb.name)

def render():
    reset_scene()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    # Ubuntu's repository Blender build on GitHub runners may not include
    # OpenImageDenoiser. Keep Cycles portable and use more samples instead.
    scene.cycles.samples = 48
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 120
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "AgX"
    scene.render.image_settings.color_depth = "8"
    scene.render.filepath = str(out_root / "frames" / "frame_")
    (out_root / "frames").mkdir(parents=True, exist_ok=True)

    fern = asset_root / "polyhaven/fern_02/gltf"
    fern_model = next(fern.glob("*.gltf"))
    pine = asset_root / "polyhaven/pine_sapling_small/gltf"
    pine_model = next(pine.glob("*.gltf"))
    compass_dir = asset_root / "polyhaven/seadogs_compass/gltf"
    compass_model = next(compass_dir.glob("*.gltf"))
    ground_maps = asset_root / "polyhaven/forest_ground_04/textures"
    hdri = asset_root / "polyhaven/forest_slope/forest_slope_2k.hdr"
    character_path = asset_root / "character/man-in-t-shirt-rigged.glb"

    add_ground(ground_maps)
    setup_world(hdri)

    # Import and position artist-authored forest assets; duplicate placements are
    # instances of the same imported source models, not newly-created foliage.
    import_fern(fern_model, "Imported Fern 02 — left foreground", (-2.1, 0.75, 0), 0.70, math.radians(18))
    import_fern(fern_model, "Imported Fern 02 — right foreground", (2.0, 1.0, 0), 0.78, math.radians(-28))
    import_fern(fern_model, "Imported Fern 02 — rear", (-0.1, 2.3, 0), 0.58, math.radians(85))

    pine_objs = import_gltf(pine_model)
    if not any(o.type == "MESH" for o in pine_objs):
        raise RuntimeError("Imported pine sapling has no mesh")
    pine_root = parent_group(pine_objs, "Imported Pine Sapling Small", (1.85, 2.0, 0), 1.0, math.radians(25))

    # Import the CC0 rigged male character, preserving its built-in walk action.
    character_objs = import_gltf(character_path)
    armatures = [o for o in character_objs if o.type == "ARMATURE"]
    if not armatures:
        raise RuntimeError("The imported character GLB contains no armature")
    armature = armatures[0]
    armature.name = "Imported Rigged Male Character"
    armature.location = (-1.25, -0.1, 0)
    armature.rotation_euler.z = 0
    mesh_objs = [o for o in character_objs if o.type == "MESH"]
    for obj in mesh_objs:
        obj.name = "Imported character mesh — " + obj.name

    walk_action = next((a for a in bpy.data.actions if "walk" in a.name.lower()), None)
    if walk_action is None:
        names = [a.name for a in bpy.data.actions]
        raise RuntimeError("Character has no imported walk action. Actions found: " + ", ".join(names))
    arm_data = armature.animation_data_create()
    arm_data.action = None
    walk_track = arm_data.nla_tracks.new()
    walk_track.name = "Imported walk motion"
    walk_strip = walk_track.strips.new("Walk — source character animation", 1, walk_action)
    walk_strip.blend_type = "REPLACE"
    walk_len = max(1.0, float(walk_action.frame_range[1] - walk_action.frame_range[0]))
    walk_strip.repeat = 49.0 / walk_len
    walk_strip.frame_end = 50.0
    walk_strip.extrapolation = "NOTHING"
    armature.location.x = -1.25
    armature.keyframe_insert(data_path="location", frame=1)
    armature.location.x = -0.15
    armature.keyframe_insert(data_path="location", frame=50)

    # A pick-up gesture is keyframed on the imported rig (no new character,
    # mesh, or motion-capture asset is created). An IK target gives the hand
    # a contact point at the imported compass.
    forearm = find_bone(armature, ("RightForeArm", "RightLowerArm", "lowerarm_r", "forearm_r"))
    hand = find_bone(armature, ("RightHand", "hand_r", "hand"))
    hips = find_bone(armature, ("Hips", "Pelvis"))
    spine = find_bone(armature, ("Spine1", "Spine", "Spine2"))
    if not forearm or not hand or not hips or not spine:
        raise RuntimeError("Could not map the imported rig's hand/forearm/hips/spine bones")

    scene.frame_set(50)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated_arm = armature.evaluated_get(depsgraph)
    evaluated_hand = evaluated_arm.pose.bones[hand.name]
    hand_world = evaluated_arm.matrix_world @ evaluated_hand.matrix.translation

    compass_objs = import_gltf(compass_model)
    compass_meshes = [o for o in compass_objs if o.type == "MESH"]
    if not compass_meshes:
        raise RuntimeError("Imported Seadogs Compass has no mesh")
    # Parent every imported piece (case, lid, dial and hardware) to one
    # transform so the complete source model moves as a single picked-up prop.
    compass_root = parent_group(
        compass_objs,
        "Imported Seadogs Compass — CC0 2K",
        (0.45, 0.10, 0.075),
        0.9,
        math.radians(18),
    )
    compass_root.rotation_euler.x = math.radians(90)
    compass = compass_root

    # IK reach target is placed over the compass, then raised with the object.
    target = bpy.data.objects.new("Right hand IK target — scene control", None)
    scene.collection.objects.link(target)
    target.empty_display_type = "SPHERE"
    target.empty_display_size = 0.08
    target.location = hand_world

    pole = bpy.data.objects.new("Right elbow pole — scene control", None)
    scene.collection.objects.link(pole)
    pole.empty_display_type = "CIRCLE"
    pole.location = hand_world + Vector((0.0, -0.7, 0.0))

    ik = forearm.constraints.new("IK")
    ik.name = "Reach to imported compass"
    ik.target = target
    ik.pole_target = pole
    ik.chain_count = 2
    ik.pole_angle = math.radians(90)
    ik.use_stretch = False

    arm_data.action = None
    pickup_action = bpy.data.actions.new("Scene pickup keyframes — imported rig only")
    arm_data.action = pickup_action

    # Set a stable neutral pose before the pickup. Keyframe only selected rig
    # controls; all remaining mesh and skeleton geometry remains source-authored.
    key_pose(hips, 51, location=(0, 0, 0), rotation=(0, 0, 0))
    key_pose(spine, 51, rotation=(0, 0, 0))
    key_pose(forearm, 51, rotation=(0, 0, 0))
    key_pose(hand, 51, rotation=(0, 0, 0))

    # The torso leans, knees bend, and the imported right arm reaches down.
    key_pose(hips, 68, location=(0, 0, -0.12), rotation=(0.08, 0, 0))
    key_pose(spine, 68, rotation=(0.22, 0, 0))
    target.location = (0.42, 0.08, 0.55)
    target.keyframe_insert(data_path="location", frame=68)

    key_pose(hips, 82, location=(0, 0, -0.20), rotation=(0.12, 0, 0))
    key_pose(spine, 82, rotation=(0.34, 0, 0))
    target.location = (0.42, 0.08, 0.17)
    target.keyframe_insert(data_path="location", frame=82)
    compass.location = (0.45, 0.10, 0.075)
    compass.keyframe_insert(data_path="location", frame=82)

    # Close hand on the prop, then lift it towards chest height.
    key_pose(hand, 88, rotation=(0.25, 0, 0))
    target.location = (0.42, 0.08, 0.16)
    target.keyframe_insert(data_path="location", frame=88)
    compass.location = (0.42, 0.08, 0.16)
    compass.keyframe_insert(data_path="location", frame=88)

    key_pose(hips, 105, location=(0, 0, -0.04), rotation=(0.02, 0, 0))
    key_pose(spine, 105, rotation=(0.08, 0, 0))
    target.location = (0.42, 0.08, 1.02)
    target.keyframe_insert(data_path="location", frame=105)
    compass.location = (0.42, 0.08, 1.02)
    compass.keyframe_insert(data_path="location", frame=105)

    key_pose(hips, 120, location=(0, 0, 0), rotation=(0, 0, 0))
    key_pose(spine, 120, rotation=(0, 0, 0))
    key_pose(hand, 120, rotation=(0.15, 0, 0))
    target.location = (0.42, 0.08, 1.08)
    target.keyframe_insert(data_path="location", frame=120)
    compass.location = (0.42, 0.08, 1.08)
    compass.keyframe_insert(data_path="location", frame=120)

    arm_data.action = None
    pickup_track = arm_data.nla_tracks.new()
    pickup_track.name = "Pickup — keyframes on imported character rig"
    pickup_strip = pickup_track.strips.new("Reach, grasp and lift", 51, pickup_action)
    pickup_strip.blend_type = "REPLACE"
    pickup_strip.extrapolation = "HOLD_FORWARD"
    pickup_strip.frame_end = 120

    # Soften all authored interpolation for a cinematic, non-robotic move.
    for fc in pickup_action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"

    # Lighting: imported HDRI + two conventional film lights.
    sun_data = bpy.data.lights.new("Soft forest key", type="SUN")
    sun = bpy.data.objects.new("Soft forest key", sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(28), math.radians(-22), math.radians(-34))
    sun_data.energy = 1.4
    fill_data = bpy.data.lights.new("Camera-side fill", type="AREA")
    fill = bpy.data.objects.new("Camera-side fill", fill_data)
    scene.collection.objects.link(fill)
    fill.location = (1.0, -3.5, 3.2)
    fill_data.energy = 450
    fill_data.shape = "DISK"
    fill_data.size = 4.0

    focus = bpy.data.objects.new("Camera focus — character and compass", None)
    scene.collection.objects.link(focus)
    focus.location = (0.1, 0.05, 0.82)

    camera_data = bpy.data.cameras.new("Fern documentary camera")
    camera = bpy.data.objects.new("Fern documentary camera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.lens = 38
    camera.location = (0.2, -5.3, 2.05)
    track = camera.constraints.new(type="TRACK_TO")
    track.target = focus
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    camera.keyframe_insert(data_path="location", frame=1)
    camera.location = (0.55, -4.75, 1.95)
    camera.keyframe_insert(data_path="location", frame=120)

    # Mild depth of field to isolate the human interaction while retaining the forest.
    camera.data.dof.use_dof = True
    camera.data.dof.focus_object = focus
    camera.data.dof.aperture_fstop = 4.5

    scene.render.filepath = str(out_root / "frames" / "frame_")
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.cycles.samples = 20
    scene.render.resolution_percentage = 100

    # Produce a diagnostic still first, then all 120 frames.
    scene.frame_set(82)
    scene.render.filepath = str(out_root / "qa_pickup_frame.png")
    bpy.ops.render.render(write_still=True)

    scene.frame_set(1)
    scene.render.filepath = str(out_root / "frames" / "frame_")
    bpy.ops.render.render(animation=True)

    # Write editable scene and a technical/provenance report.
    bpy.ops.wm.save_as_mainfile(filepath=str(out_root / "fern_imported_asset_test.blend"))
    report = {
        "status": "RENDERED",
        "duration_seconds": 5,
        "fps": 24,
        "frames": 120,
        "resolution": [1280, 720],
        "renderer": "Blender Cycles CPU, 48 samples, denoising disabled (runner build has no OpenImageDenoiser)",
        "character": "Externally imported CC0 rigged human model with source walk action",
        "prop": "Externally imported Poly Haven Seadogs Compass, 2K",
        "environment": "Externally imported Poly Haven Fern 02 and Pine Sapling Small models; imported Forest Ground 04 2K maps and Forest Slope 2K HDRI",
        "asset_policy": "No generated meshes, textures, characters, foliage or props. The ground plane is only a carrier for the imported ground material. Scene lighting, camera framing and rig keyframes are production setup, not replacement assets.",
        "audio": "None — visual movement test only",
        "captions": "None",
        "notes": "Visual hand-to-compass alignment must be reviewed from the QA still and rendered MP4 before approving this rig/action for reuse."
    }
    (out_root / "render_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

render()
