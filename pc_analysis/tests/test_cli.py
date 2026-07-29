from __future__ import annotations

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from sealcam_analysis.cli import main


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_input(path: Path) -> None:
    image = np.zeros((700, 900, 3), dtype=np.uint8)
    cv2.circle(image, (450, 350), 315, (255, 0, 0), 20)
    cv2.circle(image, (420, 365), 175, (180, 50, 20), 8)
    cv2.circle(image, (420, 365), 135, (30, 30, 220), 8)
    assert cv2.imwrite(str(path), image)


def test_cli_writes_json_and_overlay_without_modifying_input(tmp_path: Path) -> None:
    input_path = tmp_path / "sample.png"
    output_path = tmp_path / "output"
    make_input(input_path)
    original_hash = sha256(input_path)

    exit_code = main(
        [
            str(input_path),
            "--output",
            str(output_path),
            "--roi-center-x",
            "450",
            "--roi-center-y",
            "350",
            "--roi-radius",
            "290",
            "--inner-radius",
            "135",
            "--outer-radius",
            "175",
            "--radius-tolerance",
            "10",
        ]
    )

    assert exit_code == 0
    assert sha256(input_path) == original_hash
    assert (output_path / "sample_png_localized.png").is_file()

    records = json.loads((output_path / "results.json").read_text(encoding="utf-8"))
    assert len(records) == 1
    assert records[0]["file"] == str(input_path)
    assert records[0]["status"] == "OK"
    assert records[0]["inner_radius_px"] == 135
    assert records[0]["outer_radius_px"] == 175
    assert records[0]["detected_radius_px"] == pytest.approx(175, abs=6)
    assert records[0]["config"]["roi_center_x"] == 450
    assert records[0]["config"]["radius_tolerance_px"] == 10


def test_cli_skips_marked_subdirectory(tmp_path: Path) -> None:
    input_directory = tmp_path / "images"
    marked_directory = input_directory / "marked"
    output_path = tmp_path / "output"
    marked_directory.mkdir(parents=True)
    make_input(input_directory / "original.png")
    make_input(marked_directory / "annotated.png")

    exit_code = main(
        [
            str(input_directory),
            "--output",
            str(output_path),
            "--roi-center-x",
            "450",
            "--roi-center-y",
            "350",
            "--roi-radius",
            "290",
            "--inner-radius",
            "135",
            "--outer-radius",
            "175",
            "--radius-tolerance",
            "10",
        ]
    )

    assert exit_code == 0
    records = json.loads((output_path / "results.json").read_text(encoding="utf-8"))
    assert [Path(record["file"]).name for record in records] == ["original.png"]


def test_cli_rejects_explicit_marked_input(tmp_path: Path) -> None:
    marked_directory = tmp_path / "images" / "marked"
    marked_directory.mkdir(parents=True)
    input_path = marked_directory / "annotated.png"
    make_input(input_path)

    with pytest.raises(ValueError, match="marked"):
        main(
            [
                str(input_path),
                "--output",
                str(tmp_path / "output"),
                "--roi-center-x",
                "450",
                "--roi-center-y",
                "350",
                "--roi-radius",
                "290",
                "--inner-radius",
                "135",
                "--outer-radius",
                "175",
                "--radius-tolerance",
                "10",
            ]
        )


def test_cli_excludes_matching_files_and_preserves_relative_paths(
    tmp_path: Path,
) -> None:
    input_directory = tmp_path / "images"
    first = input_directory / "batch_a" / "sample.png"
    second = input_directory / "batch_b" / "sample.png"
    red_reference = input_directory / "red_reference.png"
    for path in (first, second, red_reference):
        path.parent.mkdir(parents=True, exist_ok=True)
        make_input(path)
    output_path = tmp_path / "output"

    exit_code = main(
        [
            str(input_directory),
            "--output",
            str(output_path),
            "--roi-center-x",
            "450",
            "--roi-center-y",
            "350",
            "--roi-radius",
            "290",
            "--inner-radius",
            "135",
            "--outer-radius",
            "175",
            "--radius-tolerance",
            "10",
            "--exclude",
            "red_*.png",
        ]
    )

    assert exit_code == 0
    records = json.loads((output_path / "results.json").read_text(encoding="utf-8"))
    assert len(records) == 2
    assert (output_path / "batch_a" / "sample_png_localized.png").is_file()
    assert (output_path / "batch_b" / "sample_png_localized.png").is_file()


def test_cli_keeps_same_stem_with_different_extensions(tmp_path: Path) -> None:
    input_directory = tmp_path / "images"
    input_directory.mkdir()
    make_input(input_directory / "sample.png")
    make_input(input_directory / "sample.jpg")
    output_path = tmp_path / "output"

    exit_code = main(
        [
            str(input_directory),
            "--output",
            str(output_path),
            "--roi-center-x",
            "450",
            "--roi-center-y",
            "350",
            "--roi-radius",
            "290",
            "--inner-radius",
            "135",
            "--outer-radius",
            "175",
            "--radius-tolerance",
            "10",
        ]
    )

    assert exit_code == 0
    assert (output_path / "sample_png_localized.png").is_file()
    assert (output_path / "sample_jpg_localized.png").is_file()


def test_cli_draws_status_on_unreadable_image(tmp_path: Path) -> None:
    input_path = tmp_path / "broken.png"
    input_path.write_bytes(b"not a PNG")
    output_path = tmp_path / "output"

    exit_code = main(
        [
            str(input_path),
            "--output",
            str(output_path),
            "--roi-center-x",
            "320",
            "--roi-center-y",
            "120",
            "--roi-radius",
            "100",
            "--inner-radius",
            "60",
            "--outer-radius",
            "80",
            "--radius-tolerance",
            "10",
        ]
    )

    assert exit_code == 0
    diagnostic = cv2.imread(str(output_path / "broken_png_localized.png"))
    assert diagnostic is not None
    assert np.count_nonzero(diagnostic) > 0
