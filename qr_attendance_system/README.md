# AttendSys QR - Smart QR Attendance System

Flask (Python) + MySQL + HTML/CSS/JS. Teacher and student sign up, log in, and get their own dashboard.

## 1. One-time setup (Windows, VS Code)

1. Install Python 3.10+ (tick "Add python.exe to PATH") and MySQL Server 8 (remember the root password).
2. Open this folder in VS Code. Open the terminal (Ctrl+`) and run:

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

If PowerShell blocks activation, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

3. Open `config.py` and set `DB_PASSWORD` to your MySQL root password.
   Change `SECRET_KEY` and `TEACHER_SIGNUP_CODE` too (teachers type this code when signing up).
4. Create the database and tables (type YES when asked):

```
python setup_db.py
```

## 2. Run

```
python app.py
```

Open http://127.0.0.1:5000

## 3. First-time flow

1. **Teacher**: Sign up (choose Teacher, enter the registration code) -> Teacher login -> **My Classes** -> create a class
   (stand in the classroom and press "Use my current location", or type latitude/longitude from Google Maps).
2. **Students**: Sign up (choose Student, pick the class) -> Student login.
3. **Teacher**: Take Attendance -> pick class and subject -> QR appears (valid 90 seconds, press New QR for another).
4. **Student**: Scan QR -> allow camera and location -> attendance marked.
5. **Teacher**: End session -> review and correct attendance (a reason is required, every change is logged).

## 4. Rules built in

- Passwords are stored as hashes, never as plain text. 5 wrong passwords lock the account for 5 minutes.
- QR token is random and expires after 90 seconds; only one live QR per session.
- Geofence: the student must be inside the class radius (Haversine distance) and GPS accuracy must be good.
- Students: one account per device, and a 5-minute wait after logout. Teachers: no restriction.
- One attendance record per student per session (database UNIQUE key).
- Teacher edits (present/absent) need a reason and are saved in the change history; students see the reason.
- Attendance below 75% (change in `config.py`) is flagged for teacher and student.

## 5. Testing on a phone (camera + GPS need HTTPS)

Phones allow camera and GPS only on HTTPS pages.

1. `pip install cryptography`
2. In `config.py` set `USE_HTTPS = True`
3. Run `python app.py`, find your PC's Wi-Fi IP (`ipconfig`), and open `https://<that-ip>:5000` on the phone
   (same Wi-Fi). Accept the browser's certificate warning.
4. If Windows Firewall asks, allow Python on private networks.

The camera scanner library loads from the internet (unpkg). The "upload QR image" box on the scan page is for
testing without a camera; delete that block from `templates/student/scan.html` before the final demo if you like.

## 6. PC testing without GPS

A PC has no GPS, so its location can be inaccurate. For PC-only testing set `MAX_GPS_ACCURACY_M = 5000` in
`config.py` and a big radius on the class; set them back (100 and 50) for the real demo on a phone.

## 7. Troubleshooting

- `ModuleNotFoundError`: the venv is not active. Run `venv\Scripts\activate`, then `pip install -r requirements.txt`.
- `Access denied for user 'root'`: wrong `DB_PASSWORD` in `config.py`.
- `Can't connect to MySQL server`: start the MySQL80 service (Windows Services).
- Student stuck on "Another account is already logged in on this device" (e.g. browser closed without logout):
  run `DELETE FROM device_logins;` in MySQL Workbench.
- Want a fresh start: run `python setup_db.py` again (deletes all data).

## Project files

```
app.py          all routes (sign up, login, teacher, student)
config.py       settings (DB password, QR time, wait time ...)
db.py           database helper
setup_db.py     creates database and tables
templates/      HTML pages (teacher/, student/)
static/         css and js
```
