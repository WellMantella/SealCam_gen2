from __future__ import annotations

import argparse
import fnmatch
import json
from dataclasses import asdict
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np

from .localization import (
    STATUS_LOCALIZATION_ERROR,
    STATUS_OK,
    LocalizationConfig,
    LocalizationResult,
    localize_bottle,
)


SUPPORTED_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Locate SealCam bottle circles in original images.",
    )
    parser.add_argument("input", type=Path, help="Image file or directory")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--roi-center-x", type=float, required=True)
    parser.add_argument("--roi-center-y", type=float, required=True)
    parser.add_argument("--roi-radius", type=float, required=True)
    parser.add_argument("--inner-radius", type=float, required=True)
    parser.add_argument("--outer-radius", type=float, required=True)
    parser.add_argument("--radius-tolerance", type=float, required=True)
    parser.add_argument("--min-candidate-distance", type=float, default=20.0)
    parser.add_argument("--min-edge-coverage", type=float, default=0.30)
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="GLOB",
        help="Skip matching file names; may be repeated",
    )
    return parser.parse_args(argv)


def _is_marked_path(path: Path) -> bool:
    return any(part.lower() == "marked" for part in path.parts)


def _is_excluded(path: Path, patterns: Sequence[str]) -> bool:
    return any(fnmatch.fnmatch(path.name, pattern) for pattern in patterns)


def _iter_images(
    input_path: Path,
    exclude_patterns: Sequence[str] = (),
) -> list[Path]:
    if input_path.is_file():
        if input_path.suffix.lower() not in SUPPORTED_SUFFIXES:
            raise ValueError(f"Unsupported image extension: {input_path.suffix}")
        if _is_marked_path(input_path):
            raise ValueError("Images inside a marked directory are annotations only")
        if _is_excluded(input_path, exclude_patterns):
            return []
        return [input_path]
    if not input_path.is_dir():
        raise FileNotFoundError(f"Input does not exist: {input_path}")

    images = []
    for path in input_path.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        relative_parts = path.relative_to(input_path).parts[:-1]
        if any(part.lower() == "marked" for part in relative_parts):
            continue
        if _is_excluded(path, exclude_patterns):
            continue
        images.append(path)
    return sorted(images, key=lambda path: str(path).casefold())


def _diagnostic_path(
    output_directory: Path,
    input_path: Path,
    image_path: Path,
) -> Path:
    relative = (
        image_path.relative_to(input_path)
        if input_path.is_dir()
        else Path(image_path.name)
    )
    extension_label = relative.suffix.lower().lstrip(".") or "image"
    return (
        output_directory
        / relative.parent
        / f"{relative.stem}_{extension_label}_localized.png"
    )


def _read_image(path: Path) -> np.ndarray | None:
    encoded = np.fromfile(path, dtype=np.uint8)
    if encoded.size == 0:
        return None
    return cv2.imdecode(encoded, cv2.IMREAD_COLOR)


def _write_image(path: Path, image: np.ndarray) -> None:
    suffix = path.suffix or ".png"
    ok, encoded = cv2.imencode(suffix, image)
    if not ok:
        raise RuntimeError(f"Could not encode diagnostic image: {path}")
    encoded.tofile(path)


def _failure_result() -> LocalizationResult:
    return LocalizationResult(
        status=STATUS_LOCALIZATION_ERROR,
        center_x=None,
        center_y=None,
        inner_radius_px=None,
        outer_radius_px=None,
        detected_radius_px=None,
        edge_coverage=0.0,
        confidence=0.0,
    )


def _draw_diagnostic(
    image: np.ndarray,
    config: LocalizationConfig,
    result: LocalizationResult,
) -> np.ndarray:
    diagnostic = image.copy()
    roi_center = (round(config.roi_center_x), round(config.roi_center_y))
    cv2.circle(
        diagnostic,
        roi_center,
        round(config.roi_radius_px),
        (255, 128, 0),
        2,
        cv2.LINE_AA,
    )

    status_color = (0, 220, 0) if result.status == STATUS_OK else (0, 0, 255)
    if result.status == STATUS_OK:
        center = (round(result.center_x), round(result.center_y))
        cv2.drawMarker(
            diagnostic,
            center,
            (255, 255, 255),
            cv2.MARKER_CROSS,
            24,
            2,
            cv2.LINE_AA,
        )
        cv2.circle(
            diagnostic,
            center,
            round(result.inner_radius_px),
            (0, 255, 255),
            2,
            cv2.LINE_AA,
        )
        cv2.circle(
            diagnostic,
            center,
            round(result.outer_radius_px),
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )
        cv2.circle(
            diagnostic,
            center,
            round(result.detected_radius_px),
            (255, 0, 255),
            1,
            cv2.LINE_AA,
        )

    label = f"{result.status} confidence={result.confidence:.3f}"
    cv2.putText(
        diagnostic,
        label,
        (20, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        status_color,
        2,
        cv2.LINE_AA,
    )
    return diagnostic


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    config = LocalizationConfig(
        roi_center_x=args.roi_center_x,
        roi_center_y=args.roi_center_y,
        roi_radius_px=args.roi_radius,
        inner_radius_px=args.inner_radius,
        outer_radius_px=args.outer_radius,
        radius_tolerance_px=args.radius_tolerance,
        min_candidate_distance_px=args.min_candidate_distance,
        min_edge_coverage=args.min_edge_coverage,
    )
    images = _iter_images(args.input, args.exclude)
    args.output.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, object]] = []
    for image_path in images:
        image = _read_image(image_path)
        if image is None:
            result = _failure_result()
            placeholder_height = max(240, round(config.roi_center_y * 2))
            placeholder_width = max(640, round(config.roi_center_x * 2))
            placeholder = np.zeros(
                (placeholder_height, placeholder_width, 3),
                dtype=np.uint8,
            )
            diagnostic = _draw_diagnostic(placeholder, config, result)
        else:
            result = localize_bottle(image, config)
            diagnostic = _draw_diagnostic(image, config, result)

        diagnostic_path = _diagnostic_path(args.output, args.input, image_path)
        diagnostic_path.parent.mkdir(parents=True, exist_ok=True)
        _write_image(diagnostic_path, diagnostic)
        record = {
            "file": str(image_path),
            **asdict(result),
            "config": asdict(config),
        }
        records.append(record)

    results_path = args.output / "results.json"
    results_path.write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
