# SealCam STM32 Serial Reference

## Observed implementation

The currently inspected implementation uses:

- UART: `9600`, `8N1`;
- Raspberry Pi to STM32 frame: `[CMD][LEN][PAYLOAD][CRC8]`;
- STM32 response: `[RESP][CRC8]`;
- CRC-8 initial value: `0xFF`;
- CRC polynomial: `0x31`;
- twelve firmware PWM channels, at approximately `2 kHz`.

Treat this as an observed snapshot, not an immutable specification. Re-read the current Python and firmware definitions before constructing or changing packets.

## Source locations

- Last-used lighting test: `SealCamPy/python/test_serial.py`
- Python serial implementation: `SealCamPy/python/serial_processor.py`
- Reported current STM32 project:
  `C:\Users\MLuzikov\STM32CubeIDE\workspace_1.17.0\SealCamPLCF401`

The STM32 path is outside this repository. Obtain the required filesystem approval before reading or changing it. Do not copy private or generated IDE data into the skill.

## Safe serial workflow

1. Inspect the current command IDs, payload sizes, CRC coverage, response values, and timeout behavior.
2. Enumerate serial devices and identify the STM32 by stable evidence; prefer `/dev/serial/by-id/` over guessing `/dev/ttyACM0`.
3. Confirm the port is not already owned by another process.
4. Establish communication with a read-only or harmless query when the protocol provides one.
5. Enter the confirmed manual bench mode before lighting tests.
6. Change one allowed lighting channel once.
7. Validate the response and physical result.
8. Return to the previously confirmed safe state on failure or at test completion.

Do not treat a successful write call as an acknowledgement. Distinguish transport success, valid CRC response, command acceptance, and physical output.

## Known mismatch to guard against

Firmware support for twelve PWM channels does not make all twelve physical channels available for experiments. Channels `3–10` remain blocked by the project hardware policy. UI ranges and firmware ranges may also differ; inspect both before choosing values.
