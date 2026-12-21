# ---------- DATABASE (change DB_PASSWORD to your MySQL root password) ----------
DB_HOST = "localhost"
DB_USER = "root"
DB_PASSWORD = "zaina@3631"
DB_NAME = "qr_attendance"

# ---------- SECURITY ----------
SECRET_KEY = "change-this-to-any-long-random-text"
# Teachers must type this code on the sign-up page (so students cannot become teachers)
TEACHER_SIGNUP_CODE = "TEACH123"

# ---------- ATTENDANCE RULES ----------
QR_VALID_SECONDS = 90          # QR is valid for 1.5 minutes
RELOGIN_WAIT_MINUTES = 5       # students: wait after logout before logging in again
MAX_FAILED_ATTEMPTS = 5        # wrong passwords before the account is locked
LOCK_MINUTES = 5
MAX_GPS_ACCURACY_M = 100       # reject very weak GPS readings (PC testing: use 5000)
MIN_ATTENDANCE_PERCENT = 75    # below this a student is shown as "low attendance"

# ---------- HTTPS (needed for phone camera + GPS) ----------
# Set True, run: pip install cryptography, then open https://<your-pc-ip>:5000 on the phone
USE_HTTPS = False
