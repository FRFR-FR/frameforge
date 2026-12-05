#!/usr/bin/env python3
"""Assemble the 10:00 The Grieving programme plus its single 0:20 end screen.

Only explicitly allowlisted, manually reviewed excerpts are rendered. Source
audio is muted; the Qwen3 narration is the programme soundtrack.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PROJECT = Path(__file__).resolve().parent
DEFAULT_MANIFEST = PROJECT / "clip_manifest.json"
FANMADE_URL = "https://www.youtube.com/watch?v=N27qNyE42PU"


def run(command: list[str]) -> None:
    print("+", " ".join(str(x) for x in command), flush=True)
    completed = subprocess.run(command, check=False)
    if completed.returncode:
        raise RuntimeError(f"Command failed with exit code {completed.returncode}: {command[0]}")


def load_manifest(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("project") != "the-grieving":
        raise ValueError("Clip manifest project name must be 'the-grieving'.")
    if int(data.get("programme_duration_seconds", 0)) != 600:
        raise ValueError("The main programme must be exactly 600 seconds.")
    if int(data.get("width", 0)) != 1280 or int(data.get("height", 0)) != 720:
        raise ValueError("The export must be 1280x720.")
    if int(data.get("fps", 0)) != 24:
        raise ValueError("The export must be 24 fps.")
    if data.get("creator_permission_confirmed_by_user") is not True:
        raise ValueError("User-reported permission for the fan-made source is not recorded.")
    clips = data.get("clips")
    if not isinstance(clips, list) or not clips:
        raise ValueError(
            "BLOCKED: no approved excerpts are in clip_manifest.json. "
            "Manually review source time ranges and add only safe, non-graphic clips."
        )

    timeline = sorted(clips, key=lambda item: float(item.get("timeline_start_seconds", -1)))
    cursor = 0.0
    exact_excerpt_uses: Counter[tuple[str, float, float]] = Counter()
    fanmade_duration = 0.0
    official_duration = 0.0

    for index, clip in enumerate(timeline, start=1):
        clip_id = str(clip.get("clip_id", "")).strip()
        asset = clip.get("asset")
        source_in = float(clip.get("source_in_seconds", -1))
        source_out = float(clip.get("source_out_seconds", -1))
        timeline_start = float(clip.get("timeline_start_seconds", -1))
        duration = source_out - source_in

        if not clip_id:
            raise ValueError(f"Clip {index} needs a unique clip_id.")
        if asset not in {"fanmade", "official"}:
            raise ValueError(f"Clip {clip_id}: asset must be 'fanmade' or 'official'.")
        if source_in < 0 or source_out <= source_in:
            raise ValueError(f"Clip {clip_id}: invalid source in/out points.")
        if abs(timeline_start - cursor) > 0.06:
            raise ValueError(
                f"Clip {clip_id}: timeline must be continuous; expected start {cursor:.3f}s, "
                f"got {timeline_start:.3f}s."
            )
        if clip.get("safe_reviewed") is not True:
            raise ValueError(f"Clip {clip_id}: manual safety review is required.")
        if clip.get("excludes_self_harm_and_suicide") is not True:
            raise ValueError(f"Clip {clip_id}: excerpt is not cleared for this safe edit.")
        if clip.get("excludes_graphic_violence") is not True:
            raise ValueError(f"Clip {clip_id}: excerpt is not cleared for this safe edit.")
        if clip.get("rights_reviewed") is not True:
            raise ValueError(f"Clip {clip_id}: rights review is required.")
        if not str(clip.get("commentary_note", "")).strip():
            raise ValueError(f"Clip {clip_id}: add a short editorial purpose/commentary note.")

        exact_excerpt_uses[(asset, round(source_in, 3), round(source_out, 3))] += 1
        if exact_excerpt_uses[(asset, round(source_in, 3), round(source_out, 3))] > 2:
            raise ValueError(f"Clip {clip_id}: the same exact source excerpt is used more than twice.")

        if asset == "fanmade":
            fanmade_duration += duration
        else:
            official_duration += duration
            if duration > 5.0:
                raise ValueError(f"Official comparison clip {clip_id} is longer than 5 seconds.")
            if clip.get("purpose") not in {"character_identification", "direct_commentary"}:
                raise ValueError(
                    f"Official clip {clip_id} must be used only for character identification or direct commentary."
                )
        cursor += duration

    if abs(cursor - 600.0) > 0.06:
        raise ValueError(f"Approved clip durations total {cursor:.3f}s, not 600.000s.")
    if fanmade_duration < 580.0:
        raise ValueError(
            f"Fan-made footage totals {fanmade_duration:.2f}s; at least 580s is required."
        )
    if official_duration > float(data.get("max_official_comparison_seconds", 20)):
        raise ValueError("Official Gumball comparison footage exceeds the configured short-excerpt limit.")
    return {**data, "clips": timeline, "_fanmade_duration": fanmade_duration, "_official_duration": official_duration}


def validate_media_paths(data: dict[str, Any], source_path: Path) -> dict[str, Path]:
    sources = {"fanmade": source_path}
    official_clips = [clip for clip in data["clips"] if clip["asset"] == "official"]
    if official_clips:
        official_path = ROOT / str(data.get("official_source_path", ""))
        if not official_path.is_file():
            raise FileNotFoundError(
                "Official comparison clips are listed, but the approved comparison source file "
                f"does not exist: {official_path}"
            )
        sources["official"] = official_path
    if not source_path.is_file():
        raise FileNotFoundError(f"Fan-made source video not found: {source_path}")
    return sources


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=False
    )
    if result.returncode:
        raise RuntimeError(f"Could not read audio duration for {path}: {result.stderr[-1000:]}")
    return float(json.loads(result.stdout)["format"]["duration"])


def render(
    data: dict[str, Any],
    sources: dict[str, Path],
    narration_path: Path,
    end_audio_path: Path,
    output_dir: Path,
) -> Path:
    for binary in ("ffmpeg", "ffprobe"):
        if not shutil.which(binary):
            raise RuntimeError(f"Required media tool is missing: {binary}")
    if not narration_path.is_file() or not end_audio_path.is_file():
        raise FileNotFoundError("Both Qwen3 narration WAV files must exist before rendering.")

    main_voice_seconds = probe_duration(narration_path)
    end_voice_seconds = probe_duration(end_audio_path)
    if not 570.0 <= main_voice_seconds <= 600.0:
        raise ValueError(
            f"Main Qwen3 narration is {main_voice_seconds:.1f}s. It must fit within 9:30–10:00; "
            "the renderer will not pad a short script with long silence or cut off an overlong script."
        )
    if not 14.0 <= end_voice_seconds <= 20.0:
        raise ValueError(
            f"End-screen Qwen3 narration is {end_voice_seconds:.1f}s. It must fit within 0:14–0:20."
        )

    width, height, fps = 1280, 720, 24
    output_dir.mkdir(parents=True, exist_ok=True)
    segments_dir = output_dir / "approved-segments"
    segments_dir.mkdir(exist_ok=True)
    segment_paths: list[Path] = []

    for index, clip in enumerate(data["clips"], start=1):
        src = sources[clip["asset"]]
        segment = segments_dir / f"{index:03d}-{clip['clip_id']}.mp4"
        duration = float(clip["source_out_seconds"]) - float(clip["source_in_seconds"])
        vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps={fps},format=yuv420p"
        )
        run([
            "ffmpeg", "-hide_banner", "-y", "-nostdin",
            "-ss", str(float(clip["source_in_seconds"])),
            "-i", str(src),
            "-t", f"{duration:.3f}",
            "-vf", vf,
            "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-r", str(fps), "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(segment)
        ])
        segment_paths.append(segment)

    concat_list = output_dir / "segments.txt"
    concat_list.write_text(
        "".join(f"file '{p.resolve().as_posix()}'\n" for p in segment_paths),
        encoding="utf-8"
    )
    picture = output_dir / "programme-picture.mp4"
    run([
        "ffmpeg", "-hide_banner", "-y", "-nostdin",
        "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-an", "-vf", f"fps={fps},format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
        "-r", str(fps), "-pix_fmt", "yuv420p",
        "-t", "600", "-movflags", "+faststart", str(picture)
    ])

    main_programme = output_dir / "main-programme-10min.mp4"
    run([
        "ffmpeg", "-hide_banner", "-y", "-nostdin",
        "-i", str(picture), "-i", str(narration_path),
        "-filter_complex", "[1:a]aresample=48000,apad,atrim=duration=600[a]",
        "-map", "0:v:0", "-map", "[a]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-t", "600", "-movflags", "+faststart", str(main_programme)
    ])

    # End screen uses a blurred frame from the last approved fan-made excerpt.
    last_fan = next(clip for clip in reversed(data["clips"]) if clip["asset"] == "fanmade")
    bg_source = sources["fanmade"]
    bg_time = max(float(last_fan["source_in_seconds"]), float(last_fan["source_out_seconds"]) - 0.35)
    background = output_dir / "end-screen-background.png"
    bg_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},gblur=sigma=24,"
        "eq=brightness=-0.12:contrast=0.92,"
        "drawbox=x=55:y=190:w=545:h=300:color=black@0.23:t=fill,"
        "drawbox=x=680:y=190:w=545:h=300:color=black@0.23:t=fill"
    )
    run([
        "ffmpeg", "-hide_banner", "-y", "-nostdin",
        "-ss", str(bg_time), "-i", str(bg_source),
        "-frames:v", "1", "-vf", bg_filter, str(background)
    ])

    end_screen = output_dir / "end-screen-20sec.mp4"
    end_vf = (
        "zoompan=z='min(zoom+0.00012,1.045)':d=480:s=1280x720:fps=24,"
        "format=yuv420p"
    )
    run([
        "ffmpeg", "-hide_banner", "-y", "-nostdin",
        "-loop", "1", "-framerate", str(fps), "-i", str(background),
        "-i", str(end_audio_path),
        "-filter_complex",
        "[1:a]aresample=48000,apad,atrim=duration=20[a]",
        "-vf", end_vf,
        "-map", "0:v:0", "-map", "[a]",
        "-t", "20", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-r", str(fps), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(end_screen)
    ])

    final_path = output_dir / "The-Grieving-Gumball-Documentary-720p.mp4"
    run([
        "ffmpeg", "-hide_banner", "-y", "-nostdin",
        "-i", str(main_programme), "-i", str(end_screen),
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v];[0:a][1:a]concat=n=2:v=0:a=1[a]",
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "19",
        "-r", str(fps), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(final_path)
    ])

    report = {
        "project": "the-grieving",
        "status": "RENDERED_PENDING_HUMAN_REVIEW",
        "programme_seconds": 600,
        "end_screen_seconds": 20,
        "total_seconds": 620,
        "resolution": "1280x720",
        "fps": 24,
        "narration_engine": "Qwen3",
        "main_narration_seconds": round(main_voice_seconds, 3),
        "end_screen_narration_seconds": round(end_voice_seconds, 3),
        "original_source_audio": "muted",
        "captions": False,
        "opening_title_cards": 0,
        "programme_custom_title_cards": 0,
        "end_screen_cards": 1,
        "fanmade_footage_seconds": round(data["_fanmade_duration"], 3),
        "official_comparison_seconds": round(data["_official_duration"], 3),
        "source_clip_count": len(data["clips"]),
        "clip_reuse_rule": "No exact source excerpt used more than twice",
        "end_screen_background": str(background),
        "output": str(final_path),
        "output_size_bytes": final_path.stat().st_size
    }
    (output_dir / "render-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return final_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--source-video", type=Path, default=ROOT / "build/the-grieving/fanmade-source.mp4")
    parser.add_argument("--narration", type=Path, default=ROOT / "build/the-grieving/narration-24k.wav")
    parser.add_argument("--end-screen-audio", type=Path, default=ROOT / "build/the-grieving/end-screen-narration-24k.wav")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "build/the-grieving/final")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()

    try:
        data = load_manifest(args.manifest)
        if args.validate_only:
            print(json.dumps({
                "status": "PASS",
                "approved_clip_count": len(data["clips"]),
                "fanmade_seconds": data["_fanmade_duration"],
                "official_comparison_seconds": data["_official_duration"],
                "programme_seconds": data["programme_duration_seconds"]
            }, indent=2))
            return 0
        sources = validate_media_paths(data, args.source_video)
        final_path = render(data, sources, args.narration, args.end_screen_audio, args.out_dir)
        print(f"Rendered candidate: {final_path}")
        return 0
    except Exception as error:
        print(f"BLOCKED: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
