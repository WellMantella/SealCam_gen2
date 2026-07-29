# SealCam Hardware Reference

## Confirmed topology

- Compute and orchestration: Raspberry Pi 5.
- Camera: Raspberry Pi Global Shutter Camera using the IMX296 sensor.
- Captures are color, not monochrome.
- Real-time I/O and machine logic: STM32F401.
- STM32-connected functions include presence sensors, camera shutter, lighting, and blower/ejector logic.
- Current phase: manual bench setup of lighting without sensor-triggered reactions.

The PDF files in `документация/` describe the original SealCam machine. Use them for mechanics, operation, and maintenance context, but verify every electronics detail against the replacement Raspberry Pi and STM32 implementation.

## Lighting map

| Channel | Physical output | Policy |
|---:|---|---|
| 0 | Central blue panel | Allowed in bench mode |
| 1 | Additional blue flat ring | Allowed in bench mode |
| 2 | First and second green rings from the center, controlled together | Allowed in bench mode |
| 3–10 | Connected but not used | Blocked |
| 11 | Red lighting | Allowed in bench mode |

The physical meaning of PWM values is not yet confirmed. Before live control, establish:

- electrical off-state;
- whether a larger duty value means brighter or dimmer output;
- permitted numeric range;
- safe starting and recovery values;
- whether the external driver inverts or otherwise transforms the STM32 PWM.

Do not derive these facts solely from the GUI range or timer duty-cycle code.

## Bench-mode boundary

Bench mode means manual lighting adjustment without reactions to presence sensors. It does not authorize:

- automatic machine cycling;
- shutter actuation;
- blower/ejector actuation;
- STM32 flashing;
- persistent changes to startup state.

Request explicit permission before crossing any of these boundaries.

## Camera invariants

- Work with original color arrays.
- Verify channel order with a controlled color target or the current Picamera2/OpenCV boundary.
- Keep exposure, analogue gain, color gains, frame rate, and lighting in capture metadata.
- Preserve raw/original frames separately from masks, overlays, resized previews, and annotated results.
