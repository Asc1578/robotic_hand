"""
Minimal test harness for the hand firmware (src/main.cpp).

Sends a few test angle sets over serial and prints the Arduino's replies.
Run this first, before any vision code, to confirm the Arduino <-> Python
link works and each servo moves the way you expect.

Usage:
    python serial_link.py COM5            (Windows)
    python serial_link.py /dev/ttyUSB0    (Linux/Mac)
"""

import sys           # gives access to command-line arguments (sys.argv)
import time          # used for delays between commands
import serial        # pyserial — handles the actual serial port communication

BAUD_RATE = 9600      # must match Serial.begin(9600) in main.cpp exactly
# All 5 fingers wired up now, order: thumb, index, middle, ring, pinky
# (matches SERVO_PINS in main.cpp) — the firmware and this script both key
# off this single constant.
NUM_FINGERS = 5         # how many angle values each command line should contain


def connect(port: str) -> serial.Serial:
    ser = serial.Serial(port, BAUD_RATE, timeout=1)  # open the port; timeout=1 means reads give up after 1s
    time.sleep(2)  # Uno auto-resets when the serial port opens; wait it out
    ser.reset_input_buffer()  # discard any leftover/garbage bytes from that reset
    return ser  # hand back the open connection for use elsewhere


def send_angles(ser: serial.Serial, angles: list[int]) -> str:
    assert len(angles) == NUM_FINGERS, f"expected {NUM_FINGERS} angles, got {len(angles)}"  # catch mistakes early
    line = ",".join(str(a) for a in angles) + "\n"   # build "angle1,angle2,...\n" matching the Arduino parser
    ser.write(line.encode("utf-8"))                   # send those bytes out over serial
    return ser.readline().decode("utf-8", errors="replace").strip()  # read the OK/ERR reply line back


def main():
    if len(sys.argv) != 2:                             # script name + port argument = 2 total
        print("Usage: python serial_link.py <port>  e.g. COM5 or /dev/ttyUSB0")
        sys.exit(1)                                     # stop here if the port wasn't provided

    port = sys.argv[1]                                  # the port passed in on the command line
    ser = connect(port)                                 # open the serial connection
    print(f"Connected to {port}, waiting for READY...")
    print(ser.readline().decode("utf-8", errors="replace").strip())  # print the boot "READY" message

    REST = [0, 0, 0, 0, 0]  # all fingers open — used between each single-finger test below

    # Curls one finger at a time (with everyone else at rest) rather than
    # moving all 5 together, so you can visually match each servo to its
    # finger name and confirm it curls the right direction. If one moves
    # backwards, flip its entry in main.cpp's INVERT array and re-upload.
    test_sequences = [
        ("rest",   REST),
        ("thumb",  [180, 0, 0, 0, 0]),
        ("rest",   REST),
        ("index",  [0, 180, 0, 0, 0]),
        ("rest",   REST),
        ("middle", [0, 0, 180, 0, 0]),
        ("rest",   REST),
        ("ring",   [0, 0, 0, 180, 0]),
        ("rest",   REST),
        ("pinky",  [0, 0, 0, 0, 180]),
        ("rest",   REST),
    ]

    for label, angles in test_sequences:                 # step through each test position in order
        reply = send_angles(ser, angles)                 # send it and capture the Arduino's reply
        print(f"{label:6s} sent {angles} -> {reply}")     # show what was sent vs. what came back
        time.sleep(1.5)                                   # pause so you can watch the servo move before the next command

    ser.close()                                          # release the serial port when done


if __name__ == "__main__":                               # only run main() when this file is executed directly
    main()
