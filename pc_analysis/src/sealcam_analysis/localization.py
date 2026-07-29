from __future__ import annotations

from dataclasses import dataclass
from math import hypot

import cv2
import numpy as np


STATUS_OK = "OK"
STATUS_NO_BOTTLE = "NO_BOTTLE"
STATUS_LOCALIZATION_ERROR = "LOCALIZATION_ERROR"


@dataclass(frozen=True)
class LocalizationConfig:
    roi_center_x: float
    roi_center_y: float
    roi_radius_px: float
    inner_radius_px: float
    outer_radius_px: float
    radius_tolerance_px: float
    min_candidate_distance_px: float = 20.0
    min_edge_coverage: float = 0.30

    def __post_init__(self) -> None:
        positive = {
            "roi_radius_px": self.roi_radius_px,
            "inner_radius_px": self.inner_radius_px,
            "outer_radius_px": self.outer_radius_px,
            "min_candidate_distance_px": self.min_candidate_distance_px,
        }
        for name, value in positive.items():
            if value <= 0:
                raise ValueError(f"{name} must be positive")
        if self.inner_radius_px >= self.outer_radius_px:
            raise ValueError("inner_radius_px must be smaller than outer_radius_px")
        if self.radius_tolerance_px < 0:
            raise ValueError("radius_tolerance_px must not be negative")
        if self.outer_radius_px + self.radius_tolerance_px >= self.roi_radius_px:
            raise ValueError("outer bottle radius must fit inside roi_radius_px")
        if not 0.0 <= self.min_edge_coverage <= 1.0:
            raise ValueError("min_edge_coverage must be between 0 and 1")


@dataclass(frozen=True)
class LocalizationResult:
    status: str
    center_x: float | None
    center_y: float | None
    inner_radius_px: float | None
    outer_radius_px: float | None
    detected_radius_px: float | None
    edge_coverage: float
    confidence: float


@dataclass(frozen=True)
class _CircleCandidate:
    center_x: float
    center_y: float
    radius_px: float
    coverage: float
    support: float


def _empty_result(status: str = STATUS_NO_BOTTLE) -> LocalizationResult:
    return LocalizationResult(
        status=status,
        center_x=None,
        center_y=None,
        inner_radius_px=None,
        outer_radius_px=None,
        detected_radius_px=None,
        edge_coverage=0.0,
        confidence=0.0,
    )


def _validate_image(image_bgr: np.ndarray) -> None:
    if not isinstance(image_bgr, np.ndarray):
        raise TypeError("image_bgr must be a numpy array")
    if image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
        raise ValueError("image_bgr must have shape (height, width, 3)")
    if image_bgr.dtype != np.uint8:
        raise ValueError("image_bgr must use uint8 pixels")


def _build_signal(
    image_bgr: np.ndarray,
    config: LocalizationConfig,
) -> tuple[np.ndarray, np.ndarray]:
    height, width = image_bgr.shape[:2]
    roi_mask = np.zeros((height, width), dtype=np.uint8)
    cv2.circle(
        roi_mask,
        (round(config.roi_center_x), round(config.roi_center_y)),
        round(config.roi_radius_px),
        255,
        -1,
    )

    signal = image_bgr.max(axis=2).astype(np.uint8)
    signal = cv2.bitwise_and(signal, signal, mask=roi_mask)
    signal = cv2.GaussianBlur(signal, (7, 7), 1.5)
    return signal, roi_mask


def _gradient_magnitude(signal: np.ndarray) -> np.ndarray:
    grad_x = cv2.Sobel(signal, cv2.CV_32F, 1, 0, ksize=3)
    grad_y = cv2.Sobel(signal, cv2.CV_32F, 0, 1, ksize=3)
    return cv2.magnitude(grad_x, grad_y)


def _circle_support(
    gradient: np.ndarray,
    center_x: float,
    center_y: float,
    radius: float,
    edge_threshold: float,
    samples: int = 360,
) -> tuple[float, float]:
    angles = np.linspace(0.0, 2.0 * np.pi, samples, endpoint=False)
    values = np.zeros(samples, dtype=np.float32)
    height, width = gradient.shape

    for radial_offset in (-2.0, -1.0, 0.0, 1.0, 2.0):
        sample_radius = radius + radial_offset
        xs = np.rint(center_x + sample_radius * np.cos(angles)).astype(np.int32)
        ys = np.rint(center_y + sample_radius * np.sin(angles)).astype(np.int32)
        valid = (xs >= 0) & (xs < width) & (ys >= 0) & (ys < height)
        current = np.zeros(samples, dtype=np.float32)
        current[valid] = gradient[ys[valid], xs[valid]]
        values = np.maximum(values, current)

    coverage = float(np.count_nonzero(values >= edge_threshold) / samples)
    scale = max(float(np.percentile(values, 90)), 1.0)
    support = float(np.clip(values.mean() / scale, 0.0, 1.0))
    return coverage, support


def _circle_fits_roi(
    center_x: float,
    center_y: float,
    radius: float,
    config: LocalizationConfig,
) -> bool:
    offset = hypot(
        center_x - config.roi_center_x,
        center_y - config.roi_center_y,
    )
    return offset + radius <= config.roi_radius_px


def _detect_candidates(
    signal: np.ndarray,
    gradient: np.ndarray,
    roi_mask: np.ndarray,
    expected_radius: float,
    config: LocalizationConfig,
) -> list[_CircleCandidate]:
    minimum = max(1, round(expected_radius - config.radius_tolerance_px))
    maximum = max(minimum + 1, round(expected_radius + config.radius_tolerance_px))

    circles = cv2.HoughCircles(
        signal,
        cv2.HOUGH_GRADIENT,
        dp=1.0,
        minDist=max(8.0, config.min_candidate_distance_px),
        param1=80.0,
        param2=18.0,
        minRadius=minimum,
        maxRadius=maximum,
    )
    if circles is None:
        return []

    roi_gradients = gradient[roi_mask > 0]
    nonzero = roi_gradients[roi_gradients > 0]
    if nonzero.size == 0:
        return []
    edge_threshold = max(20.0, float(np.percentile(nonzero, 70)))

    candidates: list[_CircleCandidate] = []
    for center_x, center_y, radius in circles[0]:
        if not _circle_fits_roi(
            float(center_x),
            float(center_y),
            float(radius),
            config,
        ):
            continue
        coverage, support = _circle_support(
            gradient,
            float(center_x),
            float(center_y),
            float(radius),
            edge_threshold,
        )
        if coverage < config.min_edge_coverage:
            continue
        candidates.append(
            _CircleCandidate(
                center_x=float(center_x),
                center_y=float(center_y),
                radius_px=float(radius),
                coverage=coverage,
                support=support,
            )
        )

    return candidates


def _choose_candidate(
    candidates: list[_CircleCandidate],
    config: LocalizationConfig,
) -> _CircleCandidate | None:
    best: _CircleCandidate | None = None
    best_score = float("-inf")

    tolerance = max(config.radius_tolerance_px, 1.0)
    for candidate in candidates:
        radius_agreement = 1.0 - min(
            abs(candidate.radius_px - config.outer_radius_px) / tolerance,
            1.0,
        )
        score = candidate.coverage + candidate.support + 0.25 * radius_agreement
        if score > best_score:
            best_score = score
            best = candidate

    return best


def localize_bottle(
    image_bgr: np.ndarray,
    config: LocalizationConfig,
) -> LocalizationResult:
    _validate_image(image_bgr)

    signal, roi_mask = _build_signal(image_bgr, config)
    gradient = _gradient_magnitude(signal)
    candidates = _detect_candidates(
        signal,
        gradient,
        roi_mask,
        config.outer_radius_px,
        config,
    )
    candidate = _choose_candidate(candidates, config)
    if candidate is None:
        return _empty_result()

    tolerance = max(config.radius_tolerance_px, 1.0)
    radius_agreement = 1.0 - min(
        abs(candidate.radius_px - config.outer_radius_px) / tolerance,
        1.0,
    )
    confidence = float(
        np.clip(
            (candidate.coverage + candidate.support + radius_agreement) / 3.0,
            0.0,
            1.0,
        )
    )

    return LocalizationResult(
        status=STATUS_OK,
        center_x=candidate.center_x,
        center_y=candidate.center_y,
        inner_radius_px=config.inner_radius_px,
        outer_radius_px=config.outer_radius_px,
        detected_radius_px=candidate.radius_px,
        edge_coverage=candidate.coverage,
        confidence=confidence,
    )
