# SealCam Local and Remote Layout

## Confirmed local paths

| Purpose | Path |
|---|---|
| Original machine manuals | `документация/*.pdf` |
| Last-used camera scripts | `SealCamPy/8bittesting/` |
| Last-used lighting test | `SealCamPy/python/test_serial.py` |
| Python serial helper | `SealCamPy/python/serial_processor.py` |
| Reported STM32 workspace | `C:\Users\MLuzikov\STM32CubeIDE\workspace_1.17.0\SealCamPLCF401` |

Do not silently replace these with older experimental directories.

## Values not yet confirmed

- Raspberry Pi SSH alias or IP address;
- SSH username and authentication method;
- remote project directory;
- remote Python environment;
- serial device path;
- installed Picamera2, rpicam-apps, OpenCV, and related versions;
- command used to start the active camera test;
- destination for original captures and experiment metadata.

Resolve these values through the user or read-only discovery. Do not guess defaults such as `pi@raspberrypi.local`, `~/SealCam`, or `/dev/ttyACM0`.

## SSH setup

Keep credentials and private keys outside the repository. Prefer a user-owned `~/.ssh/config` entry such as:

```sshconfig
Host sealcam-pi
    HostName <confirmed-address>
    User <confirmed-user>
    IdentityFile <user-owned-private-key>
```

Store only the alias `sealcam-pi` in project instructions after it is confirmed. Never store passwords, tokens, private keys, or complete sensitive SSH configuration in this skill.

## First read-only remote survey

After the SSH target is confirmed, collect only what the task needs. Useful read-only checks include:

```sh
pwd
uname -a
cat /etc/os-release
python3 --version
find /dev/serial/by-id -maxdepth 1 -type l -print
rpicam-hello --list-cameras
```

Use the installed legacy camera command only if the current system lacks `rpicam-hello`. Record confirmed paths and versions before running project code. Do not start services, edit startup files, install packages, or access live hardware as part of discovery.
