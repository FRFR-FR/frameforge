#!/usr/bin/env python3
"""Read active voxel bounds from the imported VDB using the OpenVDB Python API."""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path

import pyopenvdb as vdb


def find_sequence(root: Path):
    candidates=list(root.rglob("*.vdb"))+list(root.rglob("*.VDB"))
    groups={}
    for path in candidates:
        match=re.match(r"^(.*?)(\d+)$",path.stem)
        if match:
            groups.setdefault((str(path.parent),match.group(1)),[]).append((int(match.group(2)),path))
    if not groups:
        raise RuntimeError("No numbered VDB sequence found.")
    sequence=max(groups.values(),key=len)
    sequence.sort(key=lambda x:x[0])
    if len(sequence)<50:
        raise RuntimeError("VDB sequence contains fewer than 50 frames.")
    nums=[x[0] for x in sequence]
    if nums != list(range(nums[0],nums[0]+len(nums))):
        raise RuntimeError("VDB sequence has missing or duplicate frame numbers.")
    return [x[1] for x in sequence]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--vdb-dir",required=True)
    parser.add_argument("--output",required=True)
    args=parser.parse_args()
    sequence=find_sequence(Path(args.vdb_dir).resolve())
    grids, metadata=vdb.readAll(str(sequence[0]))
    if not grids:
        raise RuntimeError("OpenVDB Python API did not find grids in the first frame.")
    found=[]
    for grid in grids:
        bounds=grid.evalActiveVoxelBoundingBox()
        if not bounds:
            continue
        minimum,maximum=bounds
        size=[int(maximum[i])-int(minimum[i])+1 for i in range(3)]
        found.append({
            "name":str(grid.name),
            "min":[int(x) for x in minimum],
            "max":[int(x) for x in maximum],
            "dimensions_voxels":size,
            "active_voxel_count":int(grid.activeVoxelCount())
        })
    if not found:
        raise RuntimeError("VDB grids exist but contain no active voxels.")
    # Frame the camera around the active flame voxels, not the larger smoke/density envelope.
    chosen=next((x for x in found if x["name"].lower()=="flames"),None)
    if chosen is None:
        chosen=next((x for x in found if x["name"].lower()=="density"),None)
    if chosen is None:
        chosen=max(found,key=lambda x:x["active_voxel_count"])
    report={
        "source_file":str(sequence[0]),
        "sequence_frames":len(sequence),
        "grid_names":[x["name"] for x in found],
        "grid_bounds":found,
        "camera_bounds_grid":chosen["name"],
        "camera_bounds_min":chosen["min"],
        "camera_bounds_max":chosen["max"],
        "camera_bounds_dimensions_voxels":chosen["dimensions_voxels"]
    }
    output=Path(args.output)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2),flush=True)


if __name__=="__main__":
    main()
