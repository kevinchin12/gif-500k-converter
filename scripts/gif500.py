#!/usr/bin/env python3
"""Batch convert short videos to compact looping GIFs."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv"}


@dataclass(frozen=True)
class Profile:
    fps: int
    colors: int


PROFILE_SETS = {
    "balanced": [
        Profile(8, 96),
        Profile(8, 80),
        Profile(8, 64),
        Profile(8, 48),
        Profile(7, 64),
        Profile(7, 48),
        Profile(6, 96),
        Profile(6, 80),
        Profile(6, 64),
        Profile(6, 48),
        Profile(5, 96),
        Profile(5, 80),
        Profile(5, 64),
        Profile(5, 48),
        Profile(8, 40),
        Profile(8, 32),
    ],
    "color": [
        Profile(8, 128),
        Profile(7, 128),
        Profile(6, 128),
        Profile(5, 128),
        Profile(8, 96),
        Profile(7, 96),
        Profile(6, 96),
        Profile(5, 96),
        Profile(8, 80),
        Profile(7, 80),
        Profile(6, 80),
        Profile(5, 80),
        Profile(8, 64),
        Profile(7, 64),
        Profile(6, 64),
        Profile(5, 64),
        Profile(8, 48),
        Profile(7, 48),
        Profile(6, 48),
        Profile(5, 48),
    ],
    "smooth": [
        Profile(12, 64),
        Profile(12, 48),
        Profile(10, 80),
        Profile(10, 64),
        Profile(10, 48),
        Profile(8, 96),
        Profile(8, 80),
        Profile(8, 64),
        Profile(8, 48),
        Profile(8, 40),
        Profile(8, 32),
        Profile(7, 64),
        Profile(6, 80),
        Profile(6, 64),
        Profile(6, 48),
    ],
}


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, check=False)


def require_tool(name: str) -> None:
    if shutil.which(name) is None:
        raise SystemExit(f"Missing dependency: {name}. Install ffmpeg first.")


def video_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise SystemExit(f"Input not found: {path}")
    return sorted(
        p for p in path.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS
    )


def ffprobe(path: Path) -> dict:
    proc = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate",
            "-show_entries",
            "format=duration,size",
            "-of",
            "json",
            str(path),
        ]
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    stream = data.get("streams", [{}])[0]
    fmt = data.get("format", {})
    return {
        "width": int(stream.get("width", 0)),
        "height": int(stream.get("height", 0)),
        "rate": stream.get("r_frame_rate", ""),
        "duration": float(fmt.get("duration", 0.0)),
        "size": int(fmt.get("size", 0)),
    }


def safe_stem(path: Path) -> str:
    stem = path.stem.replace(" ", "_").replace("/", "_")
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in stem)


def scale_filter(size: int, square: bool) -> str:
    if square:
        return f"scale={size}:{size}:flags=lanczos"
    return f"scale={size}:-2:flags=lanczos"


def timing_filter(mode: str, duration: float | None, source_duration: float) -> str:
    if mode == "speed":
        if not duration or duration <= 0:
            raise ValueError("--duration must be positive for --mode speed")
        if source_duration <= 0:
            raise ValueError("Cannot time-compress video with unknown duration")
        factor = duration / source_duration
        return f"setpts={factor:.8f}*PTS,"
    return ""


def make_filter(
    *,
    mode: str,
    duration: float | None,
    source_duration: float,
    fps: int,
    colors: int,
    size: int,
    square: bool,
    dither: str,
) -> str:
    timing = timing_filter(mode, duration, source_duration)
    return (
        f"{timing}fps={fps},{scale_filter(size, square)},split[s0][s1];"
        f"[s0]palettegen=max_colors={colors}:stats_mode=full[p];"
        f"[s1][p]paletteuse=dither={dither}:diff_mode=rectangle"
    )


def convert_candidate(
    *,
    src: Path,
    dst: Path,
    mode: str,
    duration: float | None,
    source_duration: float,
    profile: Profile,
    size: int,
    square: bool,
    dither: str,
) -> None:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    if mode == "trim":
        cmd += ["-ss", "0", "-t", str(duration)]
    cmd += ["-i", str(src)]
    cmd += [
        "-filter_complex",
        make_filter(
            mode=mode,
            duration=duration,
            source_duration=source_duration,
            fps=profile.fps,
            colors=profile.colors,
            size=size,
            square=square,
            dither=dither,
        ),
    ]
    if mode == "speed":
        cmd += ["-t", str(duration)]
    cmd += ["-an", "-loop", "0", str(dst)]
    proc = run(cmd)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {src}: {proc.stderr.strip()}")


def make_intermediate(
    *,
    src: Path,
    dst: Path,
    duration: float,
    source_duration: float,
) -> None:
    factor = duration / source_duration
    proc = run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(src),
            "-vf",
            f"setpts={factor:.8f}*PTS",
            "-an",
            "-r",
            "24",
            "-t",
            str(duration),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "18",
            "-preset",
            "veryfast",
            str(dst),
        ]
    )
    if proc.returncode != 0:
        raise RuntimeError(f"intermediate ffmpeg failed for {src}: {proc.stderr.strip()}")


def maybe_gifsicle(path: Path, lossy: int | None) -> None:
    if lossy is None or shutil.which("gifsicle") is None:
        return
    tmp = path.with_suffix(".optimized.gif")
    proc = run(["gifsicle", "-O3", f"--lossy={lossy}", str(path), "-o", str(tmp)])
    if proc.returncode == 0 and tmp.exists():
        tmp.replace(path)
    elif tmp.exists():
        tmp.unlink()


def size_kb(path: Path) -> int:
    return (path.stat().st_size + 1023) // 1024


def process_video(args: argparse.Namespace, src: Path, report_rows: list[dict]) -> None:
    info = ffprobe(src)
    target_bytes = args.target_kb * 1024
    profiles = PROFILE_SETS[args.strategy]
    stem = safe_stem(src)
    best_path: Path | None = None
    best_bytes: int | None = None
    chosen: tuple[Path, Profile, bool] | None = None

    if args.keep_intermediate and args.mode == "speed":
        intermediate_dir = args.output / "_intermediate_3s"
        intermediate_dir.mkdir(parents=True, exist_ok=True)
        intermediate = intermediate_dir / f"{stem}_{args.duration:g}s.mp4"
        make_intermediate(
            src=src,
            dst=intermediate,
            duration=args.duration,
            source_duration=info["duration"],
        )

    for profile in profiles:
        name = (
            f"{stem}_{args.mode}_{args.duration:g}s_{args.size}p_"
            f"{profile.fps}fps_{profile.colors}c.gif"
        )
        candidate = args.output / name
        convert_candidate(
            src=src,
            dst=candidate,
            mode=args.mode,
            duration=args.duration,
            source_duration=info["duration"],
            profile=profile,
            size=args.size,
            square=args.square,
            dither=args.dither,
        )
        maybe_gifsicle(candidate, args.gifsicle_lossy)
        candidate_bytes = candidate.stat().st_size

        if best_bytes is None or candidate_bytes < best_bytes:
            best_path = candidate
            best_bytes = candidate_bytes

        passed = candidate_bytes <= target_bytes
        report_rows.append(
            {
                "source": str(src),
                "candidate": str(candidate),
                "mode": args.mode,
                "duration": args.duration,
                "size": args.size,
                "square": args.square,
                "fps": profile.fps,
                "colors": profile.colors,
                "kb": size_kb(candidate),
                "status": "OK" if passed else "OVER",
            }
        )

        if passed:
            chosen = (candidate, profile, True)
            break

        if not args.keep_candidates:
            candidate.unlink(missing_ok=True)

    if chosen is None:
        assert best_path is not None
        chosen_profile = Profile(0, 0)
        chosen = (best_path, chosen_profile, False)

    final_src, profile, passed = chosen
    suffix = "ok" if passed else "smallest-over"
    final = args.output / f"{stem}_FINAL_{suffix}.gif"
    if final_src != final:
        shutil.copy2(final_src, final)

    print(
        f"{src.name}: {size_kb(final)}KB -> {final.name}"
        + ("" if passed else " (over target)")
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert video files to compact looping GIFs under a target size."
    )
    parser.add_argument("input", type=Path, help="Video file or folder of videos.")
    parser.add_argument("--output", type=Path, default=Path("gif-output"))
    parser.add_argument("--target-kb", type=int, default=500)
    parser.add_argument("--mode", choices=["trim", "speed", "full"], default="speed")
    parser.add_argument("--duration", type=float, default=3.0)
    parser.add_argument("--size", type=int, default=240)
    parser.add_argument("--square", action="store_true", help="Force square output.")
    parser.add_argument(
        "--strategy", choices=sorted(PROFILE_SETS.keys()), default="balanced"
    )
    parser.add_argument("--dither", default="sierra2_4a")
    parser.add_argument(
        "--gifsicle-lossy",
        type=int,
        default=None,
        help="Optional gifsicle lossy value if gifsicle is installed.",
    )
    parser.add_argument("--keep-candidates", action="store_true")
    parser.add_argument("--keep-intermediate", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    require_tool("ffmpeg")
    require_tool("ffprobe")
    args.output.mkdir(parents=True, exist_ok=True)

    files = video_files(args.input)
    if not files:
        raise SystemExit("No video files found.")

    report_rows: list[dict] = []
    for src in files:
        process_video(args, src, report_rows)

    report = args.output / "conversion-report.csv"
    with report.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "source",
                "candidate",
                "mode",
                "duration",
                "size",
                "square",
                "fps",
                "colors",
                "kb",
                "status",
            ],
        )
        writer.writeheader()
        writer.writerows(report_rows)
    print(f"Report: {report}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
