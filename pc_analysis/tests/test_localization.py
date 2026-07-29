from __future__ import annotations

import cv2
import numpy as np
import pytest

from sealcam_analysis.localization import LocalizationConfig, localize_bottle


IMAGE_HEIGHT = 900
IMAGE_WIDTH = 1100
WINDOW_CENTER = (550, 450)
WINDOW_RADIUS = 400
BOTTLE_CENTER = (485, 470)
INNER_RADIUS = 170
OUTER_RADIUS = 220


def make_test_image(*, missing_arc_degrees: int = 0, bottle: bool = True) -> np.ndarray:
    image = np.zeros((IMAGE_HEIGHT, IMAGE_WIDTH, 3), dtype=np.uint8)

    # The blue diffuser is deliberately brighter than the bottle, but its
    # boundary lies outside the configured optical ROI.
    cv2.circle(image, WINDOW_CENTER, WINDOW_RADIUS, (255, 0, 0), 24)

    if bottle:
        start_angle = missing_arc_degrees
        cv2.ellipse(
            image,
            BOTTLE_CENTER,
            (OUTER_RADIUS, OUTER_RADIUS),
            0,
            start_angle,
            360,
            (150, 80, 20),
            8,
        )
    return image


def make_config() -> LocalizationConfig:
    return LocalizationConfig(
        roi_center_x=WINDOW_CENTER[0],
        roi_center_y=WINDOW_CENTER[1],
        roi_radius_px=370,
        inner_radius_px=INNER_RADIUS,
        outer_radius_px=OUTER_RADIUS,
        radius_tolerance_px=12,
        min_candidate_distance_px=12,
        min_edge_coverage=0.25,
    )


def assert_expected_geometry(result) -> None:
    assert result.status == "OK"
    assert result.center_x == pytest.approx(BOTTLE_CENTER[0], abs=3)
    assert result.center_y == pytest.approx(BOTTLE_CENTER[1], abs=3)
    assert result.inner_radius_px == INNER_RADIUS
    assert result.outer_radius_px == OUTER_RADIUS
    assert result.detected_radius_px == pytest.approx(OUTER_RADIUS, abs=5)


def test_localizes_shifted_bottle_inside_brighter_window() -> None:
    result = localize_bottle(make_test_image(), make_config())

    assert_expected_geometry(result)
    assert result.confidence > 0.25


def test_localizes_bottle_with_missing_defect_arc() -> None:
    result = localize_bottle(
        make_test_image(missing_arc_degrees=45),
        make_config(),
    )

    assert_expected_geometry(result)


def test_returns_no_bottle_for_empty_window() -> None:
    result = localize_bottle(
        make_test_image(bottle=False),
        make_config(),
    )

    assert result.status == "NO_BOTTLE"
    assert result.center_x is None
    assert result.center_y is None
    assert result.detected_radius_px is None
    assert result.confidence == 0.0


def test_uses_one_detected_edge_with_overlapping_configured_radius_bands() -> None:
    image = np.zeros((IMAGE_HEIGHT, IMAGE_WIDTH, 3), dtype=np.uint8)
    cv2.circle(image, WINDOW_CENTER, WINDOW_RADIUS, (255, 0, 0), 24)
    cv2.circle(image, BOTTLE_CENTER, 280, (180, 60, 20), 8)
    config = LocalizationConfig(
        roi_center_x=WINDOW_CENTER[0],
        roi_center_y=WINDOW_CENTER[1],
        roi_radius_px=370,
        inner_radius_px=255,
        outer_radius_px=300,
        radius_tolerance_px=30,
        min_candidate_distance_px=12,
        min_edge_coverage=0.25,
    )

    result = localize_bottle(image, config)

    assert result.status == "OK"
    assert result.center_x == pytest.approx(BOTTLE_CENTER[0], abs=3)
    assert result.center_y == pytest.approx(BOTTLE_CENTER[1], abs=3)
    assert result.inner_radius_px == 255
    assert result.outer_radius_px == 300
    assert result.detected_radius_px == pytest.approx(280, abs=5)


def test_rejects_reversed_bottle_radii() -> None:
    with pytest.raises(ValueError, match="inner_radius_px"):
        LocalizationConfig(
            roi_center_x=WINDOW_CENTER[0],
            roi_center_y=WINDOW_CENTER[1],
            roi_radius_px=370,
            inner_radius_px=220,
            outer_radius_px=170,
            radius_tolerance_px=12,
        )
