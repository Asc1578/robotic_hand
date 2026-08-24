#include <Arduino.h>   // core Arduino functions (Serial, pinMode, delay, etc.)
#include <Servo.h>      // Servo library — generates the PWM pulses servos expect

// ---- Configuration ----
// All 5 fingers wired up now, order: thumb, index, middle, ring, pinky.
const uint8_t NUM_FINGERS = 5;                          // how many servos/fingers are active
const uint8_t SERVO_PINS[NUM_FINGERS] = {3, 5, 6, 9, 10}; // signal pin per finger, thumb -> pinky

// Safe angle limits per finger. Full curl needs the full 180 deg sweep, so
// leave this at 0-180 but watch for each servo horn/drum hitting the bracket
// at either extreme — back off that finger's numbers if it binds before 0 or 180.
const int MIN_ANGLE[NUM_FINGERS] = {0, 0, 0, 0, 0};        // lowest angle each finger is allowed to go to
const int MAX_ANGLE[NUM_FINGERS] = {180, 180, 180, 180, 180}; // highest angle each finger is allowed to go to

// Rest position sent on boot (fingers fully open/uncurled).
const int REST_ANGLE[NUM_FINGERS] = {0, 0, 0, 0, 0};   // angle applied to each finger once at startup

// Some servos end up mounted so their physical rotation is backwards
// relative to what we want "0 = open, 180 = curled" to mean. Rather than
// rewiring/remounting, flip it per finger here: true means that finger's
// servo physically curls at 0 and opens at 180, so we invert before writing.
// The pin-9 servo (ring, in this pin layout) was already tested and found to
// need false — the other four haven't been tested yet. After wiring, run
// serial_link.py, watch each finger individually, and flip any entry here
// that moves the wrong direction.
const bool INVERT[NUM_FINGERS] = {true, false, true, false, false};

Servo fingers[NUM_FINGERS];  // one Servo controller object per finger, indexed same as the arrays above
String inputLine = "";       // buffer that accumulates incoming serial characters until a newline

// Writes each angle in `angles` to its matching servo. Angles coming in
// are always logical (0 = open, 180 = fully curled) regardless of how the
// servo happens to be mounted; this clamps to that finger's safe range,
// then flips it per INVERT before actually writing to the servo.
void applyAngles(const int angles[]) {
  for (uint8_t i = 0; i < NUM_FINGERS; i++) {        // loop over every active finger
    int a = constrain(angles[i], MIN_ANGLE[i], MAX_ANGLE[i]); // clip the requested logical angle into the safe range
    int physical = INVERT[i] ? (180 - a) : a;        // flip to the servo's actual physical angle if needed
    fingers[i].write(physical);                      // command the servo to move to that physical angle
  }
}

// Parses a line like "10,45,90,60,30" into angles[].
// Returns true only if exactly NUM_FINGERS valid integers were found.
bool parseLine(const String &line, int angles[]) {
  int start = 0;                                     // index in `line` where the current number begins
  for (uint8_t i = 0; i < NUM_FINGERS; i++) {         // one iteration per expected number
    int comma = line.indexOf(',', start);             // find the next comma after `start` (-1 if none)
    bool isLast = (i == NUM_FINGERS - 1);              // true only on the final expected value
    if (!isLast && comma == -1) return false;         // ran out of commas before we had enough numbers -> bad line
    String token = isLast ? line.substring(start) : line.substring(start, comma); // grab this number's text
    token.trim();                                      // strip stray spaces/whitespace around the number
    if (token.length() == 0) return false;             // empty value (e.g. "10,,30") -> bad line
    angles[i] = token.toInt();                          // convert the text to an integer and store it
    start = comma + 1;                                  // move past this comma to start the next number
  }
  return true;                                          // got exactly NUM_FINGERS valid numbers
}

// Runs once when the Arduino powers on or is reset.
void setup() {
  Serial.begin(9600);                                  // open serial communication at 9600 baud (must match Python side)
  for (uint8_t i = 0; i < NUM_FINGERS; i++) {           // for every active finger...
    fingers[i].attach(SERVO_PINS[i]);                   // ...tell the Servo object which pin drives it
  }
  int rest[NUM_FINGERS];                                // temporary array to hold the startup angles
  memcpy(rest, REST_ANGLE, sizeof(rest));               // copy REST_ANGLE values into that temp array
  applyAngles(rest);                                    // move all fingers to their rest position
  delay(500);                                           // give the servo(s) time to physically reach rest
  Serial.println("READY");                              // tell Python the board finished booting and is listening
}

// Runs continuously after setup() finishes.
void loop() {
  while (Serial.available() > 0) {                      // while there's at least one unread incoming byte
    char c = Serial.read();                              // read the next byte as a character
    if (c == '\n') {                                     // newline means "end of one command line"
      inputLine.trim();                                  // remove any trailing \r or stray whitespace
      if (inputLine.length() > 0) {                       // ignore blank lines
        int angles[NUM_FINGERS];                          // will hold the parsed angle(s) from this line
        if (parseLine(inputLine, angles)) {                // try to parse; only proceed if it succeeded
          applyAngles(angles);                             // move the servo(s) to the parsed angle(s)
          Serial.print("OK ");                             // acknowledge success back over serial...
          Serial.println(inputLine);                       // ...echoing exactly what was received
        } else {
          Serial.print("ERR ");                            // flag that this line couldn't be parsed...
          Serial.println(inputLine);                       // ...and echo it back so you can see what was wrong
        }
      }
      inputLine = "";                                      // clear the buffer to start collecting the next line
    } else if (c != '\r') {                                // ignore carriage-return characters (Windows line endings)
      inputLine += c;                                      // otherwise, append this character to the buffer
    }
  }
}
