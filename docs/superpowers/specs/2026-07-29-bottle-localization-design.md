# Bottle Localization Design

## Scope

Build a PC-only offline tool that localizes a bottle finish in original composite color images from `images/`. Do not read algorithm input from `images/marked/`; those files are human-readable ground-truth illustrations only. The two red-light-only frames are reference material for the future overpress detector and are excluded from localization acceptance.

This first stage detects one physical support circle, returns its center, and places two configured circular analysis boundaries around that center. It does not classify defects or estimate tilt. Later stages may replace the circular result with a constrained ellipse while preserving the same ROI and result interfaces.

## Coordinate model

Use two independent coordinate systems:

- The optical window is a fixed configurable circle: `roi_center_x`, `roi_center_y`, `roi_radius_px`.
- The bottle has a movable center inside the window.
- `inner_radius_px` and `outer_radius_px` are fixed analysis-zone boundaries translated to the detected center.
- The localization search uses the outer radius plus `radius_tolerance_px` as the expected band for one physical support edge.

The bright blue diffuser is the optical-window boundary. Mask all pixels outside the window and do not select that boundary as a bottle candidate.

## Localization

1. Load the original image as BGR without resizing it.
2. Build a localization signal from the maximum B, G, and R value at each pixel.
3. Mask the signal to the configured optical-window circle.
4. Detect support-circle candidates only in the configured outer-radius band.
5. Score candidates using gradient support sampled around their circumference.
6. Choose the candidate using circumference coverage, gradient support, and agreement with the expected radius.
7. Return its center and measured support radius together with the two unchanged configured analysis radii.

Missing arcs caused by a defect must lower coverage locally without shifting the result to the diffuser boundary.

Detecting two independent circles is deliberately avoided. With nominal values `inner=255`, `outer=300`, and tolerance `30`, the search bands overlap and one physical edge can otherwise be reported as both boundaries.

## Interfaces

```python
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
```

Public function:

```python
def localize_bottle(
    image_bgr: numpy.ndarray,
    config: LocalizationConfig,
) -> LocalizationResult:
    ...
```

Statuses for this stage are `OK`, `NO_BOTTLE`, and `LOCALIZATION_ERROR`.

## CLI

The command-line tool accepts one file or a directory, explicit ROI and radius parameters, repeatable `--exclude` filename globs, and an output directory. For every input it writes:

- one JSON record with the complete configuration, configured analysis geometry, measured support radius, coverage, and confidence;
- one diagnostic PNG containing the optical ROI, detected center, configured inner/outer circles, measured support circle, and status.

It never overwrites the input. For directory input, diagnostic files preserve relative subdirectories and include the source extension in the output name, so equal file stems cannot overwrite one another. Inputs inside a directory named `marked` are skipped, and an explicitly supplied marked image is rejected.

## Verification

Synthetic tests must cover:

- a shifted support circle inside a bright blue window, without requiring an inner physical edge;
- a missing arc that represents a local defect;
- an empty optical window;
- overlapping nominal radius bands that must not turn one edge into two measured boundaries;
- invalid configuration where the inner radius is not smaller than the outer radius.

Acceptance on real images:

- the seven composite color files are processed without using `images/marked/` or the two red-only references;
- annotated outputs let the user verify circle placement;
- reported dimensions remain in original-image coordinates.

## Deferred work

- robust ellipse and tilt estimation;
- elliptical polar unwrapping;
- defect classification;
- Raspberry Pi camera integration;
- C++ migration.
