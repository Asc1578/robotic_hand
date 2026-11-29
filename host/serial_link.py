"""
Serial link to the Arduino Uno running firmware/src/main.cpp.

Two jobs:
  1. connect(port) -- opens the port; imported by hand_control.py.
  2. Run it directly for a manual test console: type angle lines like
     "0,90,0,0,0" (thumb -> pinky, 0 = open, 180 = curled) and watch each
     finger move. Handy for checking the INVERT flags in main.cpp one finger
     at a time.

Usage:
    python serial_link.py COM5        (Windows)
    python serial_link.py /dev/ttyUSB0 (Linux/macOS)
"""

import sys
import time
import serial  # pyserial

BAUD = 9600  # must match Serial.begin() in main.cpp


def connect(port, baud=BAUD, timeout=2.0):
    """
    Opens the serial port and returns the pyserial object.
    Opening the port resets an Uno, so the firmware's "READY" line arrives
    about a second later; the timeout leaves room for that.
    """
    ser = serial.Serial(port, baud, timeout=timeout)
    time.sleep(0.1)          # let the port settle after the reset pulse
    ser.reset_input_buffer()  # drop any boot noise before READY
    return ser


def main():
    if len(sys.argv) != 2:
        print("Usage: python serial_link.py <port>  e.g. COM5 or /dev/ttyUSB0")
        sys.exit(1)

    ser = connect(sys.argv[1])
    print(ser.readline().decode("utf-8", errors="replace").strip() or "(no READY yet)")
    print("Type 5 comma-separated angles (thumb,index,middle,ring,pinky), or q to quit.")

    try:
        while True:
            line = input("> ").strip()
            if line.lower() == "q":
                break
            if not line:
                continue
            ser.write((line + "\n").encode("utf-8"))
            print(ser.readline().decode("utf-8", errors="replace").strip())
    except KeyboardInterrupt:
        pass
    finally:
        ser.write(b"0,0,0,0,0\n")  # open all fingers before disconnecting
        ser.readline()
        ser.close()


if __name__ == "__main__":
    main()
