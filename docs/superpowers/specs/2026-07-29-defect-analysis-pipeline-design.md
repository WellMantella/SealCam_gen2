# SealCam Defect Analysis Pipeline Design

## Scope

Define the PC-side defect-analysis contract that follows bottle localization.
This design covers data flow, detector zones, detector outputs, operator-adjustable
size filtering, and conflict resolution between detectors. It does not implement
the defect algorithms themselves.

## Capture and source data

The normal inspection input is one original color frame produced while the
concentric blue, green, and red light sources illuminate the same bottle.

The original full-resolution color frame is immutable and must be retained for:

- dataset construction and possible future ML/AI detectors;
- debugging and experiment reproduction;
- later display on the operator panel;
- later rendering of defect overlays.

The actual RGB/BGR channel order must be confirmed at the camera/library
boundary. Detector code must request a channel by name rather than embedding a
numeric array index throughout the codebase.

## Localization and coordinate system

Localization may continue to use the current scalar signal:

```python
localization_signal = color_frame.max(axis=2)
```

Localization returns the bottle center and a measured circular reference edge.
The measured reference radius is diagnostic evidence only. It must not clip or
position a defect-analysis zone.

All defect zones:

- are centered on the detected bottle center;
- use detector-specific absolute inner and outer radii in original-image pixels;
- cover the complete 360-degree annulus;
- may overlap zones belonging to other detectors;
- are clipped only to the image bounds and the configured optical-window ROI.

The first implementation does not use angular sectors, radii relative to the
measured reference edge, ellipse fitting, or tilt compensation.

## Detector definitions

The initial detector map is:

| Detector | Input channel | Priority | Meaning |
|---|---|---:|---|
| `underpress` | Blue | 0 | Underpress/chip-related evidence |
| `finish_anomaly` | Green | 1 | Filament-like formations, bubbles/inclusions, and batch/ash deposits |
| `overpress` | Red | 2 | Overpress-related red highlights |

Priority `0` is the highest priority. Increasing numbers mean decreasing
reporting priority.

`finish_anomaly` is intentionally a single reject category. Its different
physical manifestations do not need separate classification in the first
version. Optional human annotations may retain subtype hints such as
`filament`, `bubble`, or `batch_deposit` for later evaluation.

The `overpress` annulus may extend outward onto part of the flat finish surface.
Red is normally absent there, so the margin prevents a valid defect highlight
from falling just outside the analysis zone.

## Per-detector processing contract

Each detector consumes only its named scalar channel and its own annular mask:

```python
result = detector.analyze(
    intensity=selected_channel,
    center=bottle_center,
    zone=absolute_annular_zone,
)
```

The color frame remains available to orchestration and diagnostics but is not
passed as the detector's primary intensity input.

A detector is responsible for:

1. extracting candidate pixels inside its zone;
2. applying detector-specific smoothing, thresholding, and morphology;
3. producing a binary candidate mask;
4. finding connected components;
5. measuring at least the area, centroid, and bounding box of every component;
6. applying the configured minimum defect-area threshold.

The first size measure is connected-component area in pixels. Components are
evaluated independently:

```python
component_is_defect = component.area_px >= min_defect_area_px
```

Separated sub-threshold components are not summed in the first version.
Smoothing and morphology may cause nearby candidate pixels to become one
component, but the detailed grouping policy is deferred until experiments show
what is needed.

## Bottle profiles and operator adjustment

Every bottle profile stores detector-specific absolute zone radii and minimum
defect area through the same schema:

```python
@dataclass(frozen=True)
class DetectorProfile:
    r_min_px: int
    r_max_px: int
    min_defect_area_px: int

detector_profiles: dict[str, DetectorProfile]
```

The operator may adjust each minimum area for a new bottle format or process
correction. Pixel-area thresholds are valid only for the capture resolution,
optics, and geometry recorded by the profile. A geometry change requires profile
validation or retuning.

## Detector result

Raw detector output retains enough spatial evidence for filtering, debugging,
and later visualization:

```python
DetectorResult(
    detector_name="underpress",
    priority=0,
    detected=True,
    score=0.82,
    mask=defect_mask,
    components=[
        DefectComponent(
            area_px=146,
            centroid=(x, y),
            bounding_box=(x0, y0, width, height),
        ),
    ],
    largest_area_px=146,
    total_area_px=173,
)
```

`score` is detector-specific diagnostic evidence, not a calibrated probability.
`total_area_px` may be reported for diagnostics but does not control the first
version's reject decision.

## Spatial conflict resolution

All detectors run independently before priorities are applied. Priority changes
the explanation reported to the operator; it must not erase the raw detection
or turn a defective bottle into an accepted bottle.

Conflict resolution operates on defect components, not entire detector zones:

1. collect all above-threshold components from all detectors;
2. sort them by ascending numeric priority;
3. compare each lower-priority component with already accepted
   higher-priority components;
4. spatially expand component masks by a configurable overlap margin;
5. calculate overlap relative to the smaller component:

```python
overlap_ratio = intersection_area / min(area_a, area_b)
```

6. suppress the lower-priority reported label when the ratio reaches the
   configured overlap threshold;
7. retain both findings when their components do not occupy the same region.

Example: a rough underpress region may also appear green and trigger
`finish_anomaly`. When their expanded masks overlap sufficiently, the operator
sees `underpress`, while the green result remains in the raw diagnostic record
as a suppressed finding.

The initial order is:

```text
0 underpress
1 finish_anomaly
2 overpress
```

The overpress detector participates in the same structure even though no
red-channel conflict has yet been observed.

## Inspection result

The orchestration layer returns both unmodified evidence and the resolved
operator-facing result:

```python
@dataclass(frozen=True)
class InspectionResult:
    raw_findings: list[Finding]
    reported_findings: list[Finding]
    suppressed_findings: list[Finding]
    rejected: bool
```

`rejected` is true when at least one valid above-threshold raw finding exists.
Suppression affects only reported defect identity.

If localization fails, the inspection result must be an explicit inspection
error rather than `OK`.

## Diagnostics and future operator display

The current PC experiments must save derived masks and overlays separately from
the original color frame. A later operator panel may display either:

- the original color frame;
- the maximum-channel localization signal;
- a selected detector channel;
- any of the above with resolved defect overlays.

The UI itself is outside the current scope.

## Verification requirements

Synthetic tests for the shared pipeline must cover:

- named extraction of Blue, Green, and Red planes from a confirmed channel order;
- translation of absolute 360-degree annuli with a shifted bottle center;
- freely overlapping detector zones;
- clipping to the optical window without clipping to the measured reference edge;
- connected-component area filtering at, below, and above the configured limit;
- no summation of spatially separated sub-threshold components;
- preservation of raw findings after conflict resolution;
- suppression of overlapping lower-priority findings;
- reporting of non-overlapping findings from different detectors;
- `underpress` winning an overlapping conflict with `finish_anomaly`;
- an explicit inspection error after localization failure.

Real-image acceptance criteria will be defined separately for each detector
after its features and labeled examples are studied.

## Deferred work

- selection of detector-specific image-processing algorithms and thresholds;
- grouping rules for several nearby or scattered spots;
- physical-area calibration;
- ellipse-based tilt compensation;
- defect subtype classification;
- ML/AI detectors;
- operator-panel implementation;
- Raspberry Pi integration and timing;
- C++ migration.

## Project-local vision skill

Do not create a separate vision-lab skill yet. After one complete detector has
been tuned end to end, and before repeating the workflow for the second
detector, extract the stable dataset, experiment, reporting, and evaluation
workflow into a project-local skill named `sealcam-vision-lab`.
