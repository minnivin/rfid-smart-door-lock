#!/usr/bin/env python3
"""
WCM555 - RFID Smart Door Lock (door unit, local version)

Tap a card on the RC522:
  - MANAGER card  -> BOTH servos unlock (full access), green LED, short beep
  - EMPLOYEE card -> only SERVO 1 unlocks (limited access), green LED, short beep
  The door relocks automatically after a few seconds.
  - Unknown card  -> door stays locked, red LED flashes, 3 alarm beeps
  Red LED = door locked, green LED = door unlocked.

Run from the project folder with the virtual environment active:
    source .venv/bin/activate
    python door_lock.py
"""

import time
from datetime import datetime

# --- Added for Supabase: standard library only, nothing new to install ---
import json
import urllib.error
import urllib.request

import RPi.GPIO as GPIO
from mfrc522 import SimpleMFRC522

# ---------------------------------------------------------------------------
# Pin numbers
# The mfrc522 library puts RPi.GPIO in BOARD mode (physical pin numbers),
# so every pin below is a PHYSICAL pin number. The GPIO name is in the comment.
# ---------------------------------------------------------------------------
SERVO1_PIN = 37     # GPIO 26 (servo 1)
SERVO2_PIN = 40     # GPIO 21 (servo 2)
GREEN_PIN = 31      # GPIO 6  (RGB LED green leg)
RED_PIN = 29        # GPIO 5  (RGB LED red leg)
BUZZER_PIN = 12     # GPIO 18

# ---------------------------------------------------------------------------
# Settings you may need to adjust
# ---------------------------------------------------------------------------
VALID_ROLES = {"EMPLOYEE", "MANAGER"}
# Each servo has its own angles, in case they are mounted differently
SERVO1_LOCKED = 0       # servo 1 angle when locked
SERVO1_UNLOCKED = 90    # servo 1 angle when unlocked
SERVO2_LOCKED = 0       # servo 2 angle when locked
SERVO2_UNLOCKED = 90    # servo 2 angle when unlocked
UNLOCK_TIME = 5         # seconds the door stays open before relocking
BUZZER_FREQ = 1000      # Hz, tone of the buzzer

# ---------------------------------------------------------------------------
# Added: Supabase settings (Supabase -> Connect, or Project Settings -> API Keys)
# The card must ALSO be in the authorized_cards table to open the door.
# If Supabase can't be reached, the door falls back to CARD_ROLES only.
# Set SUPABASE_URL = "" to turn the database check off.
# ---------------------------------------------------------------------------
SUPABASE_URL = "https://owadebbgkwlvkftonhxk.supabase.co"
SUPABASE_KEY = "sb_publishable_O5xY2zeVKktQkv19jmPZTA__MlZFFAo"  # public key: can only call check_card

# Added: each card's role, by UID (the UID is shown on the web page and printed on every tap).
# The role comes from this list, not from the text stored on the card, and is printed as "Role:".
# A card that isn't listed here is treated as unknown and is refused.
CARD_ROLES = {
    "776B064D": "MANAGER",    # blue fob  -> both servos
    "AC6E3234": "EMPLOYEE",   # white card -> access (green + beep), no servo
}


# ---------------------------------------------------------------------------
# Hardware helpers
# ---------------------------------------------------------------------------
def setup_outputs():
    """Set up the LED, buzzer and servo pins. Call AFTER creating the reader."""
    global servo1, servo2, buzzer
    GPIO.setwarnings(False)
    GPIO.setup(GREEN_PIN, GPIO.OUT, initial=GPIO.LOW)
    GPIO.setup(RED_PIN, GPIO.OUT, initial=GPIO.LOW)
    GPIO.setup(BUZZER_PIN, GPIO.OUT, initial=GPIO.LOW)
    GPIO.setup(SERVO1_PIN, GPIO.OUT)
    GPIO.setup(SERVO2_PIN, GPIO.OUT)

    servo1 = GPIO.PWM(SERVO1_PIN, 50)        # servos use a 50 Hz signal
    servo2 = GPIO.PWM(SERVO2_PIN, 50)
    servo1.start(0)
    servo2.start(0)
    buzzer = GPIO.PWM(BUZZER_PIN, BUZZER_FREQ)


def move_servo(servo, angle):
    """Turn one servo to an angle between 0 and 180 degrees.
    The servos move one after the other so they don't draw
    too much current from the Pi at the same moment."""
    duty = 2.5 + (angle / 180) * 10          # 2.5% = 0 deg, 12.5% = 180 deg
    servo.ChangeDutyCycle(duty)
    time.sleep(0.5)                          # give the servo time to move
    servo.ChangeDutyCycle(0)                 # stop the signal to avoid jitter


def beep(duration=0.15):
    """Sound the buzzer once."""
    buzzer.start(50)
    time.sleep(duration)
    buzzer.stop()


def show_locked():
    """Red LED on = door is locked."""
    GPIO.output(GREEN_PIN, GPIO.LOW)
    GPIO.output(RED_PIN, GPIO.HIGH)


def show_unlocked():
    """Green LED on = door is unlocked."""
    GPIO.output(RED_PIN, GPIO.LOW)
    GPIO.output(GREEN_PIN, GPIO.HIGH)


def lock():
    """Lock everything: both servos go back to the locked angle."""
    move_servo(servo1, SERVO1_LOCKED)
    move_servo(servo2, SERVO2_LOCKED)
    show_locked()


def unlock(role):
    """Unlock based on the card's role.
    MANAGER  -> both servos open
    EMPLOYEE -> only servo 1 opens
    """
    if role == "MANAGER":                    # Changed: only the manager moves servo 1 now
        move_servo(servo1, SERVO1_UNLOCKED)
        move_servo(servo2, SERVO2_UNLOCKED)


# ---------------------------------------------------------------------------
# Added: Supabase helpers
# ---------------------------------------------------------------------------
def card_id_to_uid(card_id):
    """Turn the number from reader.read() into the hex UID stored in Supabase.
    SimpleMFRC522 builds card_id from 5 bytes: the 4 UID bytes plus a check byte
    (BCC). As 10 hex digits, the first 8 are the UID, e.g. 'AC6E3234'."""
    return f"{card_id:010X}"[:8]


def check_card_online(uid):
    """Ask Supabase whether this UID is authorized. Supabase also logs the tap
    in the scans table, which makes it appear live on index.html.
    Returns True or False, or None if Supabase is turned off or didn't answer."""
    if not SUPABASE_URL:
        return None
    headers = {"apikey": SUPABASE_KEY, "Content-Type": "application/json"}
    if not SUPABASE_KEY.startswith("sb_"):
        headers["Authorization"] = f"Bearer {SUPABASE_KEY}"   # older anon keys (JWTs)
    request = urllib.request.Request(
        f"{SUPABASE_URL.rstrip('/')}/rest/v1/rpc/check_card",
        data=json.dumps({"p_uid": uid}).encode(),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            return json.load(response) is True   # check_card returns true or false
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        print(f"Supabase not reachable ({error}) - using the card's role only")
        return None


# ---------------------------------------------------------------------------
# Access decisions
# ---------------------------------------------------------------------------
def clean_text(value):
    """Remove padding from the text stored on the card."""
    return (value or "").replace("\x00", "").strip().upper()


def access_granted(role):
    show_unlocked()
    beep()
    unlock(role)
    if role == "MANAGER":
        print(f"Manager access granted - BOTH locks open for {UNLOCK_TIME} s")
    else:
        print(f"Employee access granted - no servo (manager only), {UNLOCK_TIME} s")  # Changed: message
    time.sleep(UNLOCK_TIME)
    lock()
    print("Door locked again")


def access_denied():
    """Unknown card: door stays locked, red LED flashes with 3 alarm beeps."""
    print("ACCESS DENIED - unknown card, door stays locked")
    for _ in range(3):
        GPIO.output(RED_PIN, GPIO.LOW)
        time.sleep(0.1)
        GPIO.output(RED_PIN, GPIO.HIGH)
        beep(0.2)
        time.sleep(0.1)
    show_locked()


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
def main():
    reader = SimpleMFRC522()   # must come first: it sets BOARD pin mode
    setup_outputs()
    lock()                     # start with the door locked

    print("Smart door lock ready. Tap a card.")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            card_id, raw_text = reader.read()     # waits until a card is tapped
            role = CARD_ROLES.get(card_id_to_uid(card_id), "")   # Changed: role comes from the card's UID (CARD_ROLES), not the text on the card
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            print("-" * 40)
            print(f"Time:    {now}")
            print(f"Card ID: {card_id}")
            print(f"Role:    {role if role else '<blank>'}")

            # Added: check the card in Supabase (None = offline, so only the role counts)
            uid = card_id_to_uid(card_id)
            in_database = check_card_online(uid)
            print(f"UID:     {uid}")
            print(f"Database: {'not checked' if in_database is None else 'authorized' if in_database else 'not authorized'}")

            if role in VALID_ROLES and in_database is not False:   # Added: "and in_database is not False"
                access_granted(role)
            else:
                access_denied()

            print("Waiting for next card...\n")
            time.sleep(1)      # stops the same card being read twice

    except KeyboardInterrupt:
        print("\nDoor lock stopped.")
    finally:
        servo1.stop()
        servo2.stop()
        buzzer.stop()
        GPIO.cleanup()


if __name__ == "__main__":
    main()
