---
name: sealcam-workbench
description: Use when working in the SealCam repository with Raspberry Pi 5 camera capture, STM32 serial control, bench lighting, SSH diagnostics, firmware inspection, or hardware-backed defect-detection experiments.
---

# SealCam Workbench

## Overview

Work from confirmed project facts and treat unknown live-hardware parameters as unsafe. Separate read-only inspection, reversible bench tests, and state-changing firmware or actuator operations.

## Workflow

1. Identify whether the task is local inspection, remote inspection, bench operation, firmware work, or image-processing research.
2. Load only the relevant reference:
   - Read [references/hardware.md](references/hardware.md) for machine topology, camera facts, bench mode, and lighting channels.
   - Read [references/serial-protocol.md](references/serial-protocol.md) before UART, PWM, STM32, sensor, shutter, or blower work.
   - Read [references/remote-layout.md](references/remote-layout.md) before SSH access or choosing local and remote source paths.
3. Confirm every value that addresses live hardware: SSH target, remote directory, serial device, channel, command, PWM meaning, and recovery state.
4. Execute the smallest reversible step. Change one variable at a time and retain command output.
5. Verify the observable result and record camera, lighting, and software parameters with each useful frame.

## Live-Hardware Contract

- Keep the machine in manual bench mode unless the user explicitly authorizes automatic sensor reactions.
- Use lighting channels `0`, `1`, `2`, and `11` only. Treat channels `3` through `10` as blocked even if firmware accepts them.
- Treat PWM direction, valid range, safe starting value, and electrical off-state as unverified until established from current code and an electrical or optical test. A numerically small or familiar value is not automatically safe.
- Do not invent an SSH host, user, remote path, serial device, camera device, or command acknowledgement.
- Do not flash the STM32, enable automatic sensor logic, fire a shutter output, operate the blower/ejector, or persist live configuration without explicit user authorization for that action.
- Send one serial state change at a time. Require a valid response or direct measurement before reporting success.
- Preserve original color captures. Save derived images separately and keep enough metadata to reproduce the capture.

## Camera and Experiment Contract

- Treat Raspberry Pi Global Shutter Camera frames as color data.
- Confirm the array's actual channel order at the library boundary. Do not infer RGB/BGR order from the format name alone.
- Save the original full-resolution array, not a scaled GUI preview.
- For algorithm experiments, freeze camera exposure, analogue gain, color gains, lighting channels, lighting values, lens geometry, and specimen position when comparing results.
- Prototype defect detection in Python first. Recommend C++ migration only after accuracy, robustness, and timing measurements identify a real need.

## Quick Reference

| Task | Required evidence before acting |
|---|---|
| SSH inspection | Confirmed alias or host and user |
| Lighting change | Bench mode, allowed channel, verified PWM semantics, recovery value |
| Camera capture | Confirmed remote path, camera enumeration, color order, original-frame save path |
| Serial command | Current command definition, port, baud/framing, CRC, acknowledgement |
| Firmware change | Current source tree, target MCU/build configuration, backup and explicit flash approval |
| Vision comparison | Fixed capture parameters plus labeled expected result |

## Example

If asked to set channel `5` to `100` and immediately capture a frame:

1. State that channel `5` is blocked by the physical channel map.
2. Do not substitute another channel or reinterpret `100`.
3. Confirm the SSH target, serial device, an allowed channel, PWM semantics, and recovery value.
4. Then perform one reversible lighting change and save an original color frame with its metadata.

## Common Mistakes

- Treating a command accepted by software as proof that the physical output is intended or safe.
- Assuming the Raspberry Pi's hostname, login, project directory, or `/dev/tty*` path.
- Using the old machine manual as the source of truth for replacement electronics.
- Saving a widget screenshot or scaled preview instead of the camera array.
- Changing exposure, gains, lighting, and algorithm thresholds in the same comparison.
- Porting exploratory Python to C++ before establishing measurable acceptance criteria.
