# NEON DISTRICT — PULSE GT asset build

Stage 2 of the browser racing-game project.

## What this builds

```text
PULSE_GT.blend                       Editable Blender source project
PULSE_GT.glb                         Browser-ready glTF binary
PULSE_GT_AUDIT.json                  Structural and geometry audit
01_front_three_quarter.png           Front three-quarter inspection render
02_rear_three_quarter.png             Rear three-quarter inspection render
03_side_profile.png                   Side profile inspection render
04_drivers_cockpit.png                Driver cockpit inspection render
```

The car is an original low, wide sports-car design. Its front points along local -X; +Z is up; dimensions are in metres. The model includes a continuous body shell, roof crown, front and rear glazing, split side windows, four separately named wheel assemblies, aerodynamic lower trim, mirrors, lights, exhaust finishers, a rear aero blade and a two-seat cockpit with dashboard, displays, console, pedals and steering wheel.

No real vehicle, manufacturer badge or logo is copied.

## Build locally

Install Blender with the glTF 2.0 exporter, then run:

```bash
blender --background --python-exit-code 1 \
  --python car_lab/build_pulse_gt.py -- \
  --mode build --output-dir output/neon_car
```

The script saves the editable Blender project, exports the selected car asset to GLB, writes an audit JSON file and renders four inspection images. It does not render a video and it does not implement driving physics; those belong to later stages.

## GitHub Actions

The NEON DISTRICT — PULSE GT Blender Build workflow runs on pushes to car_lab/ or its workflow file. It installs Blender on a hosted Linux runner and uploads the build outputs as a 14-day Actions artifact. The run must complete successfully and the audit JSON must report PASS before this stage is considered verified.

## Current asset scope

This is the first vehicle asset only. Wheel objects are separate for later steer/spin animation, but no driving simulation, collision setup, four-car selection, city map or sound has been implemented yet.