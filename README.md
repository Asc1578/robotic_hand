# Vision-Controlled Tendon-Driven Robotic Hand

A 3D-printed, five-finger robotic hand that mirrors your hand in real time from a webcam. A Python program tracks your fingers with MediaPipe, turns each finger's bend into a servo angle, and streams it over serial to an Arduino Uno that drives five tendon-pulling servos.

Designed and built solo over summer 2026.

![Demo: the hand mirroring finger movements tracked from a webcam](docs/media/demo.gif)

*The laptop shows the MediaPipe tracking and the hand follows in real time. [Full-quality video with sound](docs/media/demo.mp4)*

## How it works

```mermaid
flowchart LR
    A[Webcam] --> B[MediaPipe hand landmarks]
    B --> C[Curl angle per finger<br/>hand_tracking.py]
    C --> D[Calibrate + smooth<br/>map to 0-180°]
    D -->|"CSV over USB serial<br/>9600 baud, ≤20 Hz"| E[Arduino Uno<br/>main.cpp]
    E --> F[5× MG90S servos]
    F --> G[Capstan drums pull tendons<br/>to curl each finger]
```

1. **Tracking.** MediaPipe finds 21 landmarks on your hand. For each finger, the bend angle is measured at the middle knuckle from three landmarks (MCP, PIP, tip). About 180° means straight; smaller means curled.
2. **Mapping.** Each finger has its own straight/curled calibration, which maps the raw angle to a servo command from 0 (open) to 180 (fully curled).
3. **Smoothing.** An exponential moving average removes camera jitter, and commands are capped at 20 per second so the Uno's serial buffer doesn't overflow.
4. **Firmware.** The Uno parses each line, clamps every angle to that finger's safe range, flips it for servos mounted in reverse (`INVERT`), and replies with `OK` or `ERR`.

## Hardware

- Arduino Uno
- 5× MG90S servos, one per finger
- Tendon actuation with capstan drums on the servo horns. The drum gives the tendon enough travel to curl a finger fully within the servo's 180° sweep.
- Parts designed in Onshape and 3D-printed

| Finger | Thumb | Index | Middle | Ring | Pinky |
|---|---|---|---|---|---|
| Uno pin | 3 | 5 | 6 | 9 | 10 |

### Power

- **The servos run on a 4×AA pack (6 V), not the kit's 9 V battery.** A 9 V battery would have to go through the Uno's linear regulator, which burns off the extra voltage as heat and can't supply five servos moving at once. 6 V is within the MG90S's 4.8–6 V rating, so the pack powers them directly.
- **Servo power has its own rail, separate from the Uno's 5 V.** The servos' spiky current draw can't brown out the board, and the Uno stays powered over USB.
- **The battery and the Uno share a ground.** Without it, the PWM signal wires have no common reference and the servos behave erratically.
- **470 µF capacitors in parallel sit across the servo rail** where power enters it. They absorb the current spike each time servos start moving, so the voltage doesn't sag and cause jitter.

## Serial protocol

The host sends one line per update with five integers, ordered thumb → pinky:

```
<thumb>,<index>,<middle>,<ring>,<pinky>\n     e.g.  0,120,135,140,90
```

- `0` = open, `180` = fully curled (logical angles; the firmware handles servo direction)
- The firmware prints `READY` on boot, then replies `OK <line>` or `ERR <line>` to every command
- On exit the host sends `0,0,0,0,0` so the hand returns to open

## Repository layout

```
firmware/            PlatformIO project for the Uno
  platformio.ini
  src/main.cpp       serial parser + servo control
host/                Python side, runs on the laptop
  hand_tracking.py   webcam → per-finger curl angles (run alone to calibrate)
  hand_control.py    live control: tracking → serial → hand
  serial_link.py     serial helper + per-finger test sequence
  requirements.txt
docs/media/          photos and demo video
```

## Running it

**1. Flash the firmware** (needs [PlatformIO](https://platformio.org/)):

```bash
cd firmware
pio run -t upload
```

**2. Set up Python:**

```bash
cd host
pip install -r requirements.txt
```

**3. Test the serial link and servo directions** before any vision code:

```bash
python serial_link.py COM5          # or /dev/ttyUSB0 on Linux/macOS
```

This curls each finger by itself in order, thumb → pinky, returning to rest between each one, and prints the Arduino's `OK`/`ERR` reply. If a finger moves the wrong way, flip its entry in `INVERT` in `firmware/src/main.cpp` and re-flash.

**4. Calibrate.** Run `python hand_tracking.py`, open and close your hand, and note each finger's straight and curled readings. Put those numbers in `FINGER_CALIBRATION` in `hand_control.py`.

**5. Go live:**

```bash
python hand_control.py COM5
```

Press `q` in the preview window or Ctrl+C to stop. The hand opens before the port closes.

## Design decisions

- **Geometry, not a trained model.** Each finger's curl comes from a dot product of the landmark vectors at the middle knuckle. That needs no training data and is easy to debug.
- **Logical vs physical angles.** The servos ended up mounted in different orientations. Instead of remounting them, the firmware uses per-finger config arrays (pin, safe range, rest position, invert), so each finger's quirk is a one-line change.
- **Exponential smoothing instead of PID.** The servos already control their own position internally, so the only problem left was jitter from the camera. A moving average fixes that without the complexity of a full controller.
- **Commands are rate-limited separately from the camera frame rate.** Capping commands at 20 Hz keeps the Uno's serial input buffer from overflowing.
- **One cleanup path for every exit.** `q`, Ctrl+C and errors all open the fingers back up and release the camera and serial port.
- **mediapipe is pinned to `0.10.18`.** A later release dropped the `mp.solutions.hands` API this code depends on, and a protobuf clash with TensorFlow also had to be traced. Pinning the version keeps the pipeline stable.

## Tuning

| Setting | File | Effect |
|---|---|---|
| `FINGER_CALIBRATION` | `hand_control.py` | Per-finger raw angle at straight / curled |
| `SMOOTHING` | `hand_control.py` | 0 = raw and twitchy, closer to 1 = smooth but laggy (default 0.3) |
| `SEND_INTERVAL` | `hand_control.py` | Max command rate (default 20 Hz) |
| `MIN_ANGLE` / `MAX_ANGLE` | `main.cpp` | Safe travel per finger, so drums don't bind |
| `INVERT` | `main.cpp` | Per-finger servo direction |
