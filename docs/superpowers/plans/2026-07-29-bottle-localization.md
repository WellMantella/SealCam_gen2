# Bottle Localization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a tested PC-side Python tool that finds the movable bottle center from one support edge and places configured inner/outer analysis radii inside the fixed circular optical window.

**Architecture:** Keep localization as a pure NumPy/OpenCV function under `pc_analysis/src/sealcam_analysis/`. Add a thin CLI that loads original images, writes JSON, and creates diagnostic overlays without modifying inputs.

**Tech Stack:** Python 3.11, NumPy, OpenCV headless, pytest.

## Global Constraints

- Use only original inputs from `images/`; ignore `images/marked/` as algorithm input.
- Exclude the two red-light-only reference frames from localization acceptance.
- Keep coordinates in original-image pixels and never resize inputs.
- Treat the diffuser as the configurable optical-window ROI, not a bottle contour.
- This directory is not a Git repository; commit steps are intentionally omitted until the user authorizes Git initialization.
- Do not implement ellipse fitting, tilt estimation, or defect classification in this stage.

---

### Task 1: Isolated PC package and synthetic localization contract

**Files:**
- Create: `pc_analysis/pyproject.toml`
- Create: `pc_analysis/src/sealcam_analysis/__init__.py`
- Create: `pc_analysis/tests/test_localization.py`

**Interfaces:**
- Consumes: NumPy arrays representing original BGR frames.
- Produces: failing tests for `LocalizationConfig`, `LocalizationResult`, and `localize_bottle`.

- [x] **Step 1: Create the package configuration**

Define Python `>=3.11`, runtime dependencies `numpy` and `opencv-python-headless`, development dependency `pytest`, and pytest `pythonpath = ["src"]`.

- [x] **Step 2: Create the virtual environment**

Run:

```powershell
python -m venv pc_analysis\.venv
pc_analysis\.venv\Scripts\python.exe -m pip install --upgrade pip
pc_analysis\.venv\Scripts\python.exe -m pip install -e "pc_analysis[dev]"
```

- [x] **Step 3: Write synthetic tests before production code**

Create a `900×1100` black BGR image containing a bright blue optical-window circle and one shifted bottle support circle. The configured inner analysis boundary must not require a matching physical edge. Include assertions that:

```python
assert result.status == "OK"
assert abs(result.center_x - expected_x) <= 3
assert abs(result.center_y - expected_y) <= 3
assert result.inner_radius_px == inner_radius
assert result.outer_radius_px == outer_radius
assert abs(result.detected_radius_px - outer_radius) <= 5
```

Add separate tests for a missing 45-degree arc, an empty window, and invalid radius ordering.

- [x] **Step 4: Run tests and verify the expected import failure**

Run:

```powershell
pc_analysis\.venv\Scripts\python.exe -m pytest pc_analysis\tests\test_localization.py -q
```

Expected: failure because `sealcam_analysis.localization` does not exist.

### Task 2: Pure bottle-localization module

**Files:**
- Create: `pc_analysis/src/sealcam_analysis/localization.py`
- Test: `pc_analysis/tests/test_localization.py`

**Interfaces:**
- Consumes: `image_bgr: np.ndarray` and `LocalizationConfig`.
- Produces: `LocalizationResult` through `localize_bottle(image_bgr, config)`.

- [x] **Step 1: Add validated immutable dataclasses**

`LocalizationConfig.__post_init__` rejects non-positive radii, an inner radius greater than or equal to the outer radius, negative tolerance, and bottle circles that cannot fit inside the optical ROI.

- [x] **Step 2: Build the masked localization signal**

Use:

```python
signal = image_bgr.max(axis=2).astype(np.uint8)
```

Mask it with the configured circular ROI, blur it, and calculate Sobel gradient magnitude for candidate scoring.

- [x] **Step 3: Detect constrained circle candidates**

Run `cv2.HoughCircles` once in the configured outer-radius band. Reject centers outside the optical ROI.

- [x] **Step 4: Score candidates**

Sample the gradient on each candidate circumference, calculate edge coverage, and select using coverage, support, and expected-radius agreement. Return `NO_BOTTLE` when no acceptable candidate exists.

- [x] **Step 5: Run synthetic tests until green**

Run:

```powershell
pc_analysis\.venv\Scripts\python.exe -m pytest pc_analysis\tests\test_localization.py -q
```

Expected: all localization tests pass.

### Task 3: Batch CLI and diagnostic output

**Files:**
- Create: `pc_analysis/src/sealcam_analysis/cli.py`
- Create: `pc_analysis/tests/test_cli.py`
- Modify: `pc_analysis/pyproject.toml`

**Interfaces:**
- Consumes: image path or directory plus explicit ROI/radius arguments.
- Produces: `results.json` and one diagnostic PNG per original input.

- [x] **Step 1: Write a failing CLI test**

Invoke `main([...])` on a temporary synthetic PNG and assert that the JSON record and overlay exist while the input hash is unchanged.

- [x] **Step 2: Run the CLI test and verify failure**

Run:

```powershell
pc_analysis\.venv\Scripts\python.exe -m pytest pc_analysis\tests\test_cli.py -q
```

Expected: failure because `sealcam_analysis.cli` does not exist.

- [x] **Step 3: Implement the CLI**

Add the `sealcam-localize` entry point and arguments:

```text
input
--output
--roi-center-x
--roi-center-y
--roi-radius
--inner-radius
--outer-radius
--radius-tolerance
--exclude
```

Skip nested `marked` directories and reject an explicitly supplied marked input. Preserve relative output paths, record the complete configuration in JSON, and allow red-only references to be excluded by a filename glob. Draw the optical ROI in blue, the configured inner/outer boundaries in yellow/green, the measured support circle in magenta, the center as a cross, and failures in red.

- [x] **Step 4: Run the full suite**

Run:

```powershell
pc_analysis\.venv\Scripts\python.exe -m pytest pc_analysis\tests -q
```

Expected: all tests pass.

### Task 4: Tune and inspect current images

**Files:**
- Derived output only: `pc_analysis/output/localization-color-single-edge/`

**Interfaces:**
- Consumes: the seven composite-color original PNG files from `images/`; red-only references are excluded.
- Produces: batch JSON and overlays for human review.

- [x] **Step 1: Run the CLI with the current bottle-format parameters**

Use nominal radii based on the prior prototype (`inner≈255`, `outer≈300`) and tune only explicit CLI values. Do not bake image-specific centers into the algorithm.

- [x] **Step 2: Inspect every overlay**

Confirm that the detected center follows bottle displacement and neither circle locks onto the bright diffuser.

- [x] **Step 3: Record actual results**

Report success/failure per file, center/radii ranges, confidence range, and any image requiring parameter adjustment.

- [x] **Step 4: Run the full suite once more**

Run:

```powershell
pc_analysis\.venv\Scripts\python.exe -m pytest pc_analysis\tests -q
```

Expected: all tests pass after real-image tuning.
