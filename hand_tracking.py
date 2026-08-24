"""
Hand-tracking prototype: reads your webcam, detects a hand with MediaPipe,
and prints how curled each finger is. No serial/Arduino code here yet --
this step is just about getting reliable curl numbers from the camera
before we touch the hardware again.

Run it, hold your hand up to the webcam, and watch the printed values
change as you open and close your fingers. Press 'q' in the preview
window to quit.

Usage:
    python hand_tracking.py
"""

import math              # for computing angles between landmark vectors
import cv2                # OpenCV - webcam capture + drawing/preview window
import mediapipe as mp    # MediaPipe - the actual hand landmark detector

# MediaPipe's hand landmark indices, grouped into (MCP, PIP, TIP) triplets
# per finger. These three points are enough to measure how bent a finger
# is; we don't need the extra DIP joint for this.
FINGER_LANDMARKS = {
    "thumb":  (2, 3, 4),     # thumb has no true PIP - this is the closest 3-point approximation
    "index":  (5, 6, 8),
    "middle": (9, 10, 12),
    "ring":   (13, 14, 16),
    "pinky":  (17, 18, 20),
}

# Order must match the firmware's finger order (thumb, index, middle, ring, pinky)
FINGER_ORDER = ["thumb", "index", "middle", "ring", "pinky"]


def angle_between(a, b, c):
    """
    Returns the angle at point b, formed by the segments b->a and b->c,
    in degrees. ~180 means the three points are roughly in a straight
    line (finger extended); smaller angles mean point b (the knuckle)
    is bent, i.e. the finger is curling.
    """
    ax, ay = a.x - b.x, a.y - b.y                             # vector from b to a
    cx, cy = c.x - b.x, c.y - b.y                             # vector from b to c
    dot = ax * cx + ay * cy                                    # dot product of the two vectors
    mag_a = math.hypot(ax, ay)                                  # length of vector b->a
    mag_c = math.hypot(cx, cy)                                  # length of vector b->c
    if mag_a == 0 or mag_c == 0:                                 # avoid divide-by-zero on a degenerate frame
        return 180.0                                              # treat as "straight" if we can't measure
    cos_angle = max(-1.0, min(1.0, dot / (mag_a * mag_c)))       # clamp to [-1, 1] for floating-point safety
    return math.degrees(math.acos(cos_angle))                    # convert radians -> degrees


def curl_angles(hand_landmarks):
    """
    Given one detected hand's 21 landmarks, returns a dict of
    finger_name -> bend angle in degrees (bigger = straighter).
    """
    lm = hand_landmarks.landmark                                 # list of 21 (x, y, z) points, normalized 0-1
    angles = {}                                                    # will hold finger_name -> angle
    for finger, (mcp_i, pip_i, tip_i) in FINGER_LANDMARKS.items():  # loop over each finger's 3 landmark indices
        angles[finger] = angle_between(lm[mcp_i], lm[pip_i], lm[tip_i])  # compute and store its bend angle
    return angles


def main():
    mp_hands = mp.solutions.hands                                 # shortcut to MediaPipe's hands module
    mp_drawing = mp.solutions.drawing_utils                        # shortcut to the landmark-drawing helper

    cap = cv2.VideoCapture(0)                                      # open the default webcam (device 0)

    # max_num_hands=1: only track one hand for now, simpler to reason about
    with mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.6, min_tracking_confidence=0.6) as hands:
        while cap.isOpened():                                       # loop until the webcam closes or we quit
            ok, frame = cap.read()                                   # grab one frame from the webcam
            if not ok:                                                # if the frame failed to read...
                continue                                               # ...skip this iteration and try again

            frame = cv2.flip(frame, 1)                                # mirror the image so it feels natural
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)              # MediaPipe wants RGB, OpenCV gives BGR
            results = hands.process(rgb)                              # run hand detection on this frame

            if results.multi_hand_landmarks:                          # only true if a hand was actually found
                hand_landmarks = results.multi_hand_landmarks[0]        # take the first (only) detected hand
                mp_drawing.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)  # draw skeleton overlay

                angles = curl_angles(hand_landmarks)                     # compute bend angle for each finger
                readout = "  ".join(f"{f}:{angles[f]:5.1f}" for f in FINGER_ORDER)  # format one readable line
                print(readout)                                            # print the live angles to the terminal

            cv2.imshow("Hand tracking (press q to quit)", frame)          # show the camera feed with overlay
            if cv2.waitKey(1) & 0xFF == ord('q'):                        # check if 'q' was pressed this frame
                break                                                      # exit the loop if so

    cap.release()                # release the webcam so other programs can use it
    cv2.destroyAllWindows()      # close the preview window


if __name__ == "__main__":       # only run main() when this file is executed directly
    main()
