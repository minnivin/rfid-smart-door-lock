# Wireless RFID Smart Door Lock

A Raspberry Pi door lock that opens with RFID cards, gives managers and employees different levels of access, checks every card against a cloud database over Wi-Fi, and shows each tap live on a web dashboard.

Built as the final team project for **WCM555 – Wireless Communication & Microcontrollers** at Seneca Polytechnic (Fall 2026).

<p align="center">
  <img src="images/circuit-top.png" alt="The finished circuit: Raspberry Pi, RC522 reader, two servos, RGB LED and buzzer on a breadboard" width="48%">
  <img src="images/demo.jpg" alt="An authorized tap: green LED on the board and the web dashboard showing Authorized user" width="34%">
</p>

## Features

- **Two access levels:** a MANAGER card opens both locks, an EMPLOYEE card opens only lock 1.
- **Unknown cards are refused:** the door stays locked, the red LED flashes and the buzzer sounds three times.
- **Cloud check on every tap:** the Pi sends the card's UID to a Supabase database over Wi-Fi and gets back *allowed* or *not allowed*.
- **Live web dashboard:** every tap appears instantly in the browser on any laptop or phone.
- **Block a lost card remotely:** switch it off in the database and it is refused on its next tap, with no change to the Pi's code.
- **Works offline:** if Wi-Fi drops, the lock falls back to the card list in the program.
- **Auto relock** after 5 seconds.

## How it works

![System block diagram](images/system-diagram.png)

1. A card is tapped on the **RC522** reader, and the Pi reads its UID over SPI.
2. The Pi looks up the card's role (MANAGER or EMPLOYEE).
3. The Pi calls the `check_card` function in **Supabase** over HTTPS. Supabase checks the card, logs the tap, and replies yes or no.
4. The Pi opens the right servo locks, or sounds the alarm.
5. The web page receives the new tap through **Supabase Realtime** and shows it live.

Data travels **both ways** over Wi-Fi: the card UID goes from the Pi to the cloud, and the access decision comes back to the Pi.

## Hardware

| Part | Purpose |
| --- | --- |
| Raspberry Pi 4 | Runs the program; built-in Wi-Fi |
| RC522 RFID reader (13.56 MHz) | Reads card UIDs over SPI |
| MIFARE Classic 1K cards and key fob | Manager fob, employee card, unregistered card |
| 2 × SG90 micro servo | Lock 1 and lock 2 |
| RGB LED + resistors | Red = locked or denied, green = unlocked |
| Buzzer + transistor | Beep on access, alarm on a denied card |
| GPIO extension board, breadboard, jumper wires | Connections |

### Wiring

| Device | Pin | Raspberry Pi GPIO (physical pin) |
| --- | --- | --- |
| RC522 | SDA / SCK / MOSI / MISO / RST | GPIO 8 (24) / 11 (23) / 10 (19) / 9 (21) / 25 (22) |
| RC522 | 3.3 V / GND | 3.3 V (1) / GND (6) |
| Servo 1 (lock 1) | Signal | GPIO 26 (37) |
| Servo 2 (lock 2) | Signal | GPIO 21 (40) |
| Servos | Power / ground | 5 V / GND |
| RGB LED | Green / red | GPIO 6 (31) / GPIO 5 (29) |
| Buzzer | Input | GPIO 18 (12) |

> The RC522 must be powered from **3.3 V**, never 5 V.

![Wiring diagram](images/wiring-diagram.png)

## Software

| File | What it does |
| --- | --- |
| `door_lock.py` | Python program on the Pi: reads cards, checks Supabase, drives the servos, LED and buzzer |
| `supabase/schema.sql` | Creates the `authorized_cards` and `scans` tables, the `check_card` function and the security rules |
| `web/index.html` | Live dashboard: big granted/denied status, recent taps, and a box to test a card UID |

**Built with:** Python 3, `RPi.GPIO`, `mfrc522`, Supabase (PostgreSQL, Row Level Security, Realtime), HTML/CSS/JavaScript with `supabase-js`.

Row Level Security keeps the list of valid cards private: the public key in the code can only call `check_card` and read the tap log.

![Live tap log on the web dashboard](images/web-log.png)

## Setup

### 1. Raspberry Pi

```bash
# Enable SPI: Interface Options -> SPI -> Yes, then reboot
sudo raspi-config
sudo reboot

# Install packages and create a virtual environment
sudo apt update
sudo apt install -y python3-venv python3-pip python3-dev python3-rpi.gpio python3-spidev
mkdir -p ~/rfid-door-lock && cd ~/rfid-door-lock
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install mfrc522
```

Copy `door_lock.py` into `~/rfid-door-lock`.

### 2. Supabase

1. Create a free project at [supabase.com](https://supabase.com).
2. Open **SQL Editor → New query**, paste the whole of `supabase/schema.sql`, and click **Run**.
3. In **Project Settings → API**, copy the project URL and the **publishable** key into `SUPABASE_URL` and `SUPABASE_KEY` in both `door_lock.py` and `web/index.html`.
4. Add your own card UIDs to `CARD_ROLES` in `door_lock.py` and to the `authorized_cards` table.

> Only ever use the publishable (anon) key. Never put the `service_role` / secret key in this code.

### 3. Run

```bash
cd ~/rfid-door-lock
source .venv/bin/activate
python door_lock.py
```

Open `web/index.html` in a browser on any device with internet access. Stop the lock with **Ctrl+C**.

## Challenges

- **A servo burned out** during testing while both servos drew power from the Pi. We replaced it, and the lesson was that servos should have their own 5 V supply.
- **Servo jitter:** `pigpio` (hardware-timed pulses) isn't available on the current Raspberry Pi OS, so we tuned `RPi.GPIO` timing instead and switch the PWM signal off after each move.
- **Roles written on the cards as text** were easy to change or copy, so roles are decided by each card's UID and confirmed by the database.

## Future improvements

- Lock/unlock buttons on the web dashboard for remote access
- Add or block cards from the dashboard after signing in
- Separate 5 V supply for the servos
- A real 12 V solenoid lock driven through a relay
- An enclosure mounted on a real door

## Team

| Member | Contribution |
| --- | --- |
| Aithel Sumaya | Built the hardware: wired the RC522 reader, servos, RGB LED and buzzer to the Raspberry Pi |
| Saw Eaindray Thant | Wrote the Python code that controls the hardware (card reader, servos, RGB LED and buzzer), and adjusted and fixed the hardware during testing |
| Vivian Loi | Built the Supabase database (card list, tap log and card check function) and the live web dashboard |
| Veer Jatin Narotam | Tested and verified the complete system |
