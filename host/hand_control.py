"""
Live control: reads all 5 fingers' curl from the webcam (using the same
landmark math as hand_tracking.py) and streams matching angles to the
Arduino in real time (using the same serial connection helper as
serial_link.py).

All 5 fingers are wired up now (main.cpp has NUM_FINGERS = 5), so this
tracks and sends all of them every frame, in the same thumb -> pinky order
the firmware expects.

Usage:
    python hand_control.py COM5
"""

import sys                # command-line arguments (the serial port)
import time                # timestamps, used to rate-limit how often we send over serial
import cv2                  # webcam capture + preview window
import mediapipe as mp      # hand landmark detection

from serial_link import connect                               # reuse the existing "open the Arduino port" logic
from hand_tracking import FINGER_ORDER, curl_angles            # reuse the existing curl-angle math + finger order

# Calibration: the raw bend-angle (in degrees, from hand_tracking.py's
# curl_angles) each finger reads at fully straight vs. fully curled. These
# are just starting guesses — run hand_tracking.py by itself first, watch
# each finger's printed number while you open and close your hand, and
# update the entries below to match what you actually see. The "index"
# entry is already tuned from earlier testing; the rest are untouched
# defaults and will likely need adjusting.
FINGER_CALIBRATION = {
    "thumb":  {"straight": 160.0, "curled": 130.0},
    "index":  {"straight": 180.0, "curled": 30.0},    # already tuned
    "middle": {"straight": 180.0, "curled": 30.0},
    "ring":   {"straight": 180.0, "curled": 30.0},
    "pinky":  {"straight": 180.0, "curled": 50.0},
}

# How much to smooth frame-to-frame jitter. 0 = no smoothing (raw, twitchy
# servo motion), closer to 1 = smoother but laggier. 0.3-0.4 is a reasonable
# starting point — raise it if a servo looks jittery, lower it if it feels
# sluggish to respond. Same value is used for all 5 fingers for now.
SMOOTHING = 0.3

# Don't flood the Arduino's serial buffer — only send a new command this
# often at most, even if the webcam is producing frames faster than this.
SEND_INTERVAL = 1.0 / 20  # 20 commands per second max


def map_curl_to_servo(raw_angle, straight, curled):
    """
    Converts a raw bend-angle reading into a servo angle using this
    project's convention: 0 = open, 180 = fully curled. (main.cpp's
    INVERT flag already handles flipping this to whatever direction each
    physical servo actually needs — this function only deals in the
    logical 0-180 range.)
    """
    raw_angle = max(min(raw_angle, straight), curled)   # clamp the reading into the calibrated range
    t = (straight - raw_angle) / (straight - curled)      # 0.0 at fully straight, 1.0 at fully curled
    return int(round(t * 180))                              # scale that fraction to the 0-180 servo range


def main():
    if len(sys.argv) != 2:                                  # script name + port = 2 args total
        print("Usage: python hand_control.py <port>  e.g. COM5 or /dev/ttyUSB0")
        sys.exit(1)                                           # stop if no port was given

    port = sys.argv[1]                                        # the port passed in on the command line
    ser = connect(port)                                       # open the serial connection to the Arduino
    print(f"Connected to {port}, waiting for READY...")
    print(ser.readline().decode("utf-8", errors="replace").strip())  # print the boot "READY" message

    mp_hands = mp.solutions.hands                              # shortcut to MediaPipe's hands module
    mp_drawing = mp.solutions.drawing_utils                     # shortcut to the landmark-drawing helper
    cap = cv2.VideoCapture(0)                                   # open the default webcam

    # One running smoothed angle per finger; None until each gets its first
    # real reading. Keyed by finger name so it stays lined up with
    # FINGER_ORDER regardless of dict ordering.
    smoothed = {finger: None for finger in FINGER_ORDER}
    last_send = 0.0    # timestamp of the last command sent, used to rate-limit sends

    # try/finally guarantees the camera, preview window, and serial port all
    # get released no matter how we exit — pressing 'q', Ctrl+C in the
    # terminal, or an unexpected error. Without this, Ctrl+C would leave the
    # webcam locked and the fingers stuck at whatever angles they last had.
    try:
        with mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.6, min_tracking_confidence=0.6) as hands:
            while cap.isOpened():                                    # loop until the webcam closes or we quit
                ok, frame = cap.read()                                 # grab one frame from the webcam
                if not ok:                                              # if the frame failed to read...
                    continue                                              # ...skip this iteration and try again

                frame = cv2.flip(frame, 1)                              # mirror the image so it feels natural
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)            # MediaPipe wants RGB, OpenCV gives BGR
                results = hands.process(rgb)                            # run hand detection on this frame

                if results.multi_hand_landmarks:                        # only true if a hand was actually found
                    hand_landmarks = results.multi_hand_landmarks[0]      # take the first (only) detected hand
                    mp_drawing.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)  # draw skeleton overlay

                    angles = curl_angles(hand_landmarks)                  # bend angle for all 5 fingers this frame

                    for finger in FINGER_ORDER:                           # update each finger's smoothed target
                        cal = FINGER_CALIBRATION[finger]                    # that finger's straight/curled calibration
                        target = map_curl_to_servo(angles[finger], cal["straight"], cal["curled"])  # -> 0-180
                        if smoothed[finger] is None:                        # first reading ever for this finger
                            smoothed[finger] = target                         # take it as-is, nothing to blend with
                        else:
                            smoothed[finger] = SMOOTHING * target + (1 - SMOOTHING) * smoothed[finger]  # blend

                    now = time.time()                                       # current time, for rate-limiting
                    if now - last_send >= SEND_INTERVAL:                    # only send if enough time has passed
                        # Build one combined line in the exact order the firmware expects (thumb -> pinky).
                        values = [int(round(smoothed[finger])) for finger in FINGER_ORDER]
                        line = ",".join(str(v) for v in values) + "\n"        # matches main.cpp's CSV format
                        ser.write(line.encode("utf-8"))                       # send it to the Arduino
                        reply = ser.readline().decode("utf-8", errors="replace").strip()  # read back OK/ERR
                        readout = "  ".join(f"{f}={v:3d}" for f, v in zip(FINGER_ORDER, values))  # for printing
                        print(f"{readout}  -> {reply}")                        # log what was sent and the reply
                        last_send = now                                        # remember when we last sent

                cv2.imshow("Hand control (press q to quit, or Ctrl+C in the terminal)", frame)  # show the camera feed
                if cv2.waitKey(1) & 0xFF == ord('q'):                        # check if 'q' was pressed this frame
                    break                                                      # exit the loop if so
    except KeyboardInterrupt:                     # catches Ctrl+C pressed in the terminal
        print("\nStopped with Ctrl+C.")
    finally:
        print("Returning fingers to rest position...")
        try:
            ser.write(b"0,0,0,0,0\n")               # ask the firmware to open all 5 fingers back up
            ser.readline()                            # give it a moment to reply/apply before we disconnect
        except Exception:
            pass                                       # don't let a cleanup hiccup hide the real problem
        cap.release()                # release the webcam so other programs can use it
        cv2.destroyAllWindows()      # close the preview window
        ser.close()                   # release the serial port


if __name__ == "__main__":        # only run main() when this file is executed directly
    main()
