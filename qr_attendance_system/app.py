
import base64
import csv
import io
import math
import re
import secrets
from datetime import datetime, timedelta
from functools import wraps

import psycopg
import qrcode

from flask import (
    Flask, Response, abort, flash, jsonify, redirect,
    render_template, request, session, url_for
)

from werkzeug.security import (
    check_password_hash,
    generate_password_hash
)

import config
from db import execute, query


app = Flask(__name__)
app.secret_key = config.SECRET_KEY

ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,20}$")

IntegrityError = psycopg.IntegrityError


# ============================================================
# HELPERS
# ============================================================

def login_required(role):

    def decorator(f):

        @wraps(f)
        def wrapper(*args, **kwargs):

            if session.get("role") != role:
                return redirect(url_for(f"{role}_login"))

            return f(*args, **kwargs)

        return wrapper

    return decorator


def make_qr_data_uri(text):

    img = qrcode.make(text, box_size=10, border=2)

    buf = io.BytesIO()

    img.save(buf, format="PNG")

    return "data:image/png;base64," + base64.b64encode(
        buf.getvalue()
    ).decode()


def haversine_m(lat1, lon1, lat2, lon2):

    """Distance between two GPS points in metres."""

    R = 6371000

    p1 = math.radians(lat1)
    p2 = math.radians(lat2)

    dp = p2 - p1
    dl = math.radians(lon2 - lon1)

    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2)
        * math.sin(dl / 2) ** 2
    )

    return 2 * R * math.asin(math.sqrt(a))


def pct(present, total):

    return round(100 * present / total) if total else 0


@app.context_processor
def inject_globals():

    return dict(
        current_name=session.get("name"),
        current_role=session.get("role"),
        current_id=session.get("user_id"),
        today=datetime.now().strftime("%a, %d %b %Y"),
        min_pct=config.MIN_ATTENDANCE_PERCENT,
    )


# ============================================================
# PUBLIC PAGES: HOME AND SIGNUP
# ============================================================

@app.route("/")
def home():

    role = session.get("role")

    if role:
        return redirect(url_for(f"{role}_dashboard"))

    return render_template("landing.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():

    classes = query("""
        SELECT
            c.class_id,
            c.class_name,
            t.name AS teacher_name
        FROM classes c
        JOIN users t ON t.user_id = c.teacher_id
        ORDER BY c.class_name
    """)

    form = {}

    if request.method == "POST":

        form = request.form

        role = form.get("role", "")
        name = form.get("name", "").strip()
        user_id = form.get("user_id", "").strip()
        password = form.get("password", "")
        class_id = form.get("class_id", type=int)

        valid_class_ids = {
            c["class_id"] for c in classes
        }

        error = None

        if role not in ("teacher", "student"):

            error = "Please choose Teacher or Student."

        elif not name or len(name) > 100:

            error = "Please enter your name."

        elif not ID_PATTERN.match(user_id):

            error = (
                "ID must be 3-20 characters: "
                "letters, numbers, dot, dash or underscore."
            )

        elif len(password) < 6:

            error = "Password must be at least 6 characters."

        elif password != form.get("confirm", ""):

            error = "Passwords do not match."

        elif role == "student" and class_id not in valid_class_ids:

            error = (
                "Please select your class. "
                "Ask your teacher to create it first."
            )

        elif query(
            "SELECT 1 AS x FROM users WHERE user_id=%s",
            (user_id,),
            one=True
        ):

            error = "This ID is already registered."

        if error:

            flash(error, "error")

        else:

            try:

                execute("""
                    INSERT INTO users
                    (
                        user_id,
                        name,
                        role,
                        password_hash,
                        class_id,
                        created_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (
                    user_id,
                    name,
                    role,
                    generate_password_hash(password),
                    class_id if role == "student" else None,
                    datetime.now()
                ))

            except IntegrityError:

                flash(
                    "This ID is already registered.",
                    "error"
                )

            else:

                flash(
                    "Account created. Please log in.",
                    "success"
                )

                return redirect(url_for(f"{role}_login"))

    return render_template(
        "signup.html",
        classes=classes,
        form=form
    )


# ============================================================
# LOGIN
# ============================================================

def try_login(expected_role):

    user_id = request.form.get(
        "user_id", ""
    ).strip()

    password = request.form.get(
        "password", ""
    )

    device_id = request.form.get(
        "device_id", ""
    ).strip()

    now = datetime.now()

    generic = "Invalid ID or password."

    if not user_id or not password:

        return "Please enter your ID and password."

    if expected_role == "student" and not device_id:

        return (
            "Device check failed. "
            "Turn on JavaScript and reload."
        )

    user = query(
        """
        SELECT *
        FROM users
        WHERE user_id=%s AND role=%s
        """,
        (user_id, expected_role),
        one=True
    )

    if not user:

        return generic

    if user["locked_until"] and user["locked_until"] > now:

        secs = int(
            (user["locked_until"] - now).total_seconds()
        )

        return (
            f"Account locked. Try again in "
            f"{secs // 60 + 1} minute(s)."
        )

    if not check_password_hash(
        user["password_hash"],
        password
    ):

        attempts = user["failed_attempts"] + 1

        if attempts >= config.MAX_FAILED_ATTEMPTS:

            execute("""
                UPDATE users
                SET failed_attempts=0,
                    locked_until=%s
                WHERE user_id=%s
            """, (
                now + timedelta(
                    minutes=config.LOCK_MINUTES
                ),
                user["user_id"]
            ))

        else:

            execute("""
                UPDATE users
                SET failed_attempts=%s
                WHERE user_id=%s
            """, (
                attempts,
                user["user_id"]
            ))

        return generic

    if expected_role == "student":

        dev = query(
            """
            SELECT *
            FROM device_logins
            WHERE device_id=%s
            """,
            (device_id,),
            one=True
        )

        if dev:

            if (
                dev["active_user_id"]
                and dev["active_user_id"] != user["user_id"]
            ):

                return (
                    "Another account is already logged in "
                    "on this device."
                )

            if (
                not dev["active_user_id"]
                and dev["last_logout_time"]
            ):

                wait_until = (
                    dev["last_logout_time"]
                    + timedelta(
                        minutes=config.RELOGIN_WAIT_MINUTES
                    )
                )

                if now < wait_until:

                    secs = int(
                        (wait_until - now).total_seconds()
                    )

                    return (
                        f"Please wait {secs // 60}m "
                        f"{secs % 60}s before logging in."
                    )

            execute("""
                UPDATE device_logins
                SET active_user_id=%s
                WHERE device_id=%s
            """, (
                user["user_id"],
                device_id
            ))

        else:

            execute("""
                INSERT INTO device_logins
                (
                    device_id,
                    active_user_id
                )
                VALUES (%s, %s)
            """, (
                device_id,
                user["user_id"]
            ))

    execute("""
        UPDATE users
        SET failed_attempts=0,
            locked_until=NULL
        WHERE user_id=%s
    """, (user["user_id"],))

    session.clear()

    session["user_id"] = user["user_id"]
    session["name"] = user["name"]
    session["role"] = user["role"]
    session["device_id"] = device_id

    return None


def handle_login(role):

    if session.get("role") == role:

        return redirect(
            url_for(f"{role}_dashboard")
        )

    error = None

    if request.method == "POST":

        error = try_login(role)

        if not error:

            return redirect(
                url_for(f"{role}_dashboard")
            )

    return render_template(
        "login.html",
        role=role,
        error=error
    )


@app.route("/teacher/login", methods=["GET", "POST"])
def teacher_login():

    return handle_login("teacher")


@app.route("/student/login", methods=["GET", "POST"])
def student_login():

    return handle_login("student")


@app.route("/logout")
def logout():

    role = session.get("role")
    device_id = session.get("device_id")

    if role == "student" and device_id:

        execute("""
            UPDATE device_logins
            SET active_user_id=NULL,
                last_logout_time=%s
            WHERE device_id=%s
        """, (
            datetime.now(),
            device_id
        ))

    session.clear()

    return redirect(
        url_for(f"{role}_login")
        if role else url_for("home")
    )


# ============================================================
# TEACHER HELPERS
# ============================================================

def student_stats_for_teacher(teacher_id):

    rows = query("""
        SELECT
            u.user_id,
            u.name,
            c.class_name,

            (
                SELECT COUNT(*)
                FROM class_sessions s
                WHERE s.class_id = u.class_id
                AND s.started_at >= u.created_at
            ) AS total,

            (
                SELECT COUNT(*)
                FROM attendance a
                WHERE a.student_id = u.user_id
                AND a.status = 'present'
            ) AS present

        FROM users u
        JOIN classes c ON c.class_id = u.class_id

        WHERE c.teacher_id = %s
        AND u.role = 'student'

        ORDER BY c.class_name, u.user_id
    """, (teacher_id,))

    for r in rows:

        r["total"] = int(r["total"])

        r["present"] = min(
            int(r["present"]),
            r["total"]
        )

        r["percent"] = pct(
            r["present"],
            r["total"]
        )

        r["low"] = (
            r["total"] > 0
            and r["percent"] < config.MIN_ATTENDANCE_PERCENT
        )

    return rows


def sessions_for_teacher(teacher_id, limit=None):

    sql = """
        SELECT
            s.session_id,
            c.class_name,
            s.subject,
            s.started_at,
            s.ended_at,

            (
                SELECT COUNT(*)
                FROM attendance a
                WHERE a.session_id = s.session_id
                AND a.status = 'present'
            ) AS present,

            (
                SELECT COUNT(*)
                FROM users u
                WHERE u.role = 'student'
                AND u.class_id = s.class_id
                AND u.created_at <= s.started_at
            ) AS total

        FROM class_sessions s
        JOIN classes c ON c.class_id = s.class_id

        WHERE s.teacher_id = %s
        ORDER BY s.session_id DESC
    """

    if limit:

        sql += f" LIMIT {int(limit)}"

    rows = query(sql, (teacher_id,))

    for r in rows:

        r["present"] = int(r["present"])

        r["total"] = max(
            int(r["total"]),
            r["present"]
        )

    return rows


def get_teacher_session(sid):

    return query("""
        SELECT
            s.*,
            c.class_name
        FROM class_sessions s
        JOIN classes c ON c.class_id = s.class_id
        WHERE s.session_id=%s
        AND s.teacher_id=%s
    """, (
        sid,
        session["user_id"]
    ), one=True)


# ============================================================
# TEACHER DASHBOARD
# ============================================================

@app.route("/teacher/dashboard")
@login_required("teacher")
def teacher_dashboard():

    tid = session["user_id"]

    n_classes = query(
        """
        SELECT COUNT(*) AS c
        FROM classes
        WHERE teacher_id=%s
        """,
        (tid,),
        one=True
    )["c"]

    n_sessions = query(
        """
        SELECT COUNT(*) AS c
        FROM class_sessions
        WHERE teacher_id=%s
        """,
        (tid,),
        one=True
    )["c"]

    students = student_stats_for_teacher(tid)

    avg = pct(
        sum(s["present"] for s in students),
        sum(s["total"] for s in students)
    )

    low = [
        s for s in students
        if s["low"]
    ]

    active = query("""
        SELECT session_id
        FROM class_sessions
        WHERE teacher_id=%s
        AND ended_at IS NULL
        ORDER BY session_id DESC
        LIMIT 1
    """, (tid,), one=True)

    return render_template(
        "teacher/dashboard.html",
        n_classes=n_classes,
        n_students=len(students),
        n_sessions=n_sessions,
        avg=avg,
        low=low,
        active=active,
        recent=sessions_for_teacher(tid, 5)
    )


# ============================================================
# TEACHER CLASSES
# ============================================================

@app.route("/teacher/classes", methods=["GET", "POST"])
@login_required("teacher")
def teacher_classes():

    tid = session["user_id"]

    if request.method == "POST":

        name = request.form.get(
            "class_name", ""
        ).strip()

        lat = request.form.get(
            "latitude", type=float
        )

        lng = request.form.get(
            "longitude", type=float
        )

        radius = request.form.get(
            "radius_m",
            default=50,
            type=int
        )

        if not name or len(name) > 50:

            flash(
                "Enter a class name (up to 50 characters).",
                "error"
            )

        elif (
            lat is None
            or lng is None
            or not (-90 <= lat <= 90)
            or not (-180 <= lng <= 180)
        ):

            flash(
                "Enter a valid latitude and longitude.",
                "error"
            )

        elif not (10 <= radius <= 5000):

            flash(
                "Radius must be between 10 and 5000 metres.",
                "error"
            )

        else:

            try:

                execute("""
                    INSERT INTO classes
                    (
                        class_name,
                        teacher_id,
                        latitude,
                        longitude,
                        radius_m
                    )
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    name,
                    tid,
                    lat,
                    lng,
                    radius
                ))

                flash(
                    f"Class {name} created.",
                    "success"
                )

            except IntegrityError:

                flash(
                    "A class with this name already exists.",
                    "error"
                )

        return redirect(
            url_for("teacher_classes")
        )

    classes = query("""
        SELECT
            c.class_id,
            c.class_name,
            c.latitude,
            c.longitude,
            c.radius_m,

            (
                SELECT COUNT(*)
                FROM users u
                WHERE u.class_id = c.class_id
                AND u.role = 'student'
            ) AS students

        FROM classes c
        WHERE c.teacher_id=%s
        ORDER BY c.class_name
    """, (tid,))

    return render_template(
        "teacher/classes.html",
        classes=classes
    )


@app.route(
    "/teacher/classes/<int:cid>/location",
    methods=["POST"]
)
@login_required("teacher")
def update_location(cid):

    lat = request.form.get(
        "latitude", type=float
    )

    lng = request.form.get(
        "longitude", type=float
    )

    radius = request.form.get(
        "radius_m",
        default=50,
        type=int
    )

    owns = query(
        """
        SELECT class_id
        FROM classes
        WHERE class_id=%s
        AND teacher_id=%s
        """,
        (cid, session["user_id"]),
        one=True
    )

    if not owns:

        abort(404)

    if (
        lat is None
        or lng is None
        or not (-90 <= lat <= 90)
        or not (-180 <= lng <= 180)
        or not (10 <= radius <= 5000)
    ):

        flash(
            "Invalid location or radius.",
            "error"
        )

    else:

        execute("""
            UPDATE classes
            SET latitude=%s,
                longitude=%s,
                radius_m=%s
            WHERE class_id=%s
        """, (
            lat,
            lng,
            radius,
            cid
        ))

        flash(
            "Class location updated.",
            "success"
        )

    return redirect(
        url_for("teacher_classes")
    )


# ============================================================
# TEACHER ATTENDANCE
# ============================================================

@app.route("/teacher/attendance")
@login_required("teacher")
def take_attendance():

    tid = session["user_id"]

    active = query("""
        SELECT
            s.session_id,
            s.subject,
            s.started_at,
            c.class_name

        FROM class_sessions s
        JOIN classes c ON c.class_id = s.class_id

        WHERE s.teacher_id=%s
        AND s.ended_at IS NULL

        ORDER BY s.session_id DESC
        LIMIT 1
    """, (tid,), one=True)

    classes = query("""
        SELECT
            class_id,
            class_name
        FROM classes
        WHERE teacher_id=%s
        ORDER BY class_name
    """, (tid,))

    return render_template(
        "teacher/take_attendance.html",
        active=active,
        classes=classes
    )


@app.route("/teacher/session/start", methods=["POST"])
@login_required("teacher")
def start_session():

    tid = session["user_id"]

    class_id = request.form.get(
        "class_id", type=int
    )

    subject = request.form.get(
        "subject", ""
    ).strip()

    if not class_id or not subject or len(subject) > 100:

        flash(
            "Choose a class and enter the subject.",
            "error"
        )

        return redirect(
            url_for("take_attendance")
        )

    owns = query(
        """
        SELECT class_id
        FROM classes
        WHERE class_id=%s
        AND teacher_id=%s
        """,
        (class_id, tid),
        one=True
    )

    if not owns:

        flash(
            "Class not found.",
            "error"
        )

        return redirect(
            url_for("take_attendance")
        )

    now = datetime.now()

    execute("""
        UPDATE class_sessions
        SET ended_at=%s
        WHERE teacher_id=%s
        AND ended_at IS NULL
    """, (
        now,
        tid
    ))

    execute("""
        INSERT INTO class_sessions
        (
            class_id,
            teacher_id,
            subject,
            started_at
        )
        VALUES (%s, %s, %s, %s)
    """, (
        class_id,
        tid,
        subject,
        now
    ))

    return redirect(
        url_for("take_attendance")
    )


@app.route(
    "/teacher/session/<int:sid>/qr",
    methods=["POST"]
)
@login_required("teacher")
def new_qr(sid):

    s = query("""
        SELECT session_id
        FROM class_sessions
        WHERE session_id=%s
        AND teacher_id=%s
        AND ended_at IS NULL
    """, (
        sid,
        session["user_id"]
    ), one=True)

    if not s:

        return jsonify(
            error="Session not found or already ended"
        ), 404

    now = datetime.now()

    token = secrets.token_urlsafe(24)

    execute("""
        UPDATE qr_tokens
        SET expires_at=%s
        WHERE session_id=%s
        AND expires_at>%s
    """, (
        now,
        sid,
        now
    ))

    execute("""
        INSERT INTO qr_tokens
        (
            session_id,
            token,
            created_at,
            expires_at
        )
        VALUES (%s, %s, %s, %s)
    """, (
        sid,
        token,
        now,
        now + timedelta(
            seconds=config.QR_VALID_SECONDS
        )
    ))

    return jsonify(
        qr=make_qr_data_uri(token),
        seconds=config.QR_VALID_SECONDS
    )


@app.route("/teacher/session/<int:sid>/status")
@login_required("teacher")
def session_status(sid):

    s = query("""
        SELECT
            session_id,
            class_id,
            started_at,
            ended_at

        FROM class_sessions

        WHERE session_id=%s
        AND teacher_id=%s
    """, (
        sid,
        session["user_id"]
    ), one=True)

    if not s:

        return jsonify(
            error="Session not found"
        ), 404

    present = query("""
        SELECT
            u.user_id,
            u.name,
            a.marked_at

        FROM attendance a
        JOIN users u ON u.user_id = a.student_id

        WHERE a.session_id=%s
        AND a.status='present'

        ORDER BY a.marked_at DESC
    """, (sid,))

    total = query("""
        SELECT COUNT(*) AS c
        FROM users
        WHERE role='student'
        AND class_id=%s
        AND created_at<=%s
    """, (
        s["class_id"],
        s["started_at"]
    ), one=True)["c"]

    tok = query("""
        SELECT expires_at
        FROM qr_tokens
        WHERE session_id=%s
        ORDER BY token_id DESC
        LIMIT 1
    """, (sid,), one=True)

    remaining = 0

    if tok:

        remaining = max(
            0,
            int(
                (
                    tok["expires_at"] - datetime.now()
                ).total_seconds()
            )
        )

    return jsonify(
        present=len(present),
        total=max(int(total), len(present)),
        remaining=remaining,
        ended=s["ended_at"] is not None,
        students=[
            {
                "id": p["user_id"],
                "name": p["name"],
                "time": p["marked_at"].strftime("%H:%M:%S")
            }
            for p in present
        ]
    )


@app.route(
    "/teacher/session/<int:sid>/end",
    methods=["POST"]
)
@login_required("teacher")
def end_session(sid):

    if not get_teacher_session(sid):

        abort(404)

    execute("""
        UPDATE class_sessions
        SET ended_at=%s
        WHERE session_id=%s
        AND ended_at IS NULL
    """, (
        datetime.now(),
        sid
    ))

    flash(
        "Attendance session ended. "
        "You can review or correct it below.",
        "success"
    )

    return redirect(
        url_for("edit_attendance", sid=sid)
    )


# ============================================================
# TEACHER RECORDS AND EDIT ATTENDANCE
# ============================================================

@app.route("/teacher/records")
@login_required("teacher")
def teacher_records():

    return render_template(
        "teacher/records.html",
        sessions=sessions_for_teacher(
            session["user_id"]
        )
    )


@app.route("/teacher/records/<int:sid>")
@login_required("teacher")
def edit_attendance(sid):

    s = get_teacher_session(sid)

    if not s:

        abort(404)

    until = s["ended_at"] or datetime.now()

    students = [
        u for u in query("""
            SELECT
                user_id,
                name,
                created_at
            FROM users
            WHERE role='student'
            AND class_id=%s
            ORDER BY user_id
        """, (s["class_id"],))
        if u["created_at"] <= until
    ]

    marks = {
        a["student_id"]: a
        for a in query("""
            SELECT
                attendance_id,
                student_id,
                status,
                marked_by,
                marked_at
            FROM attendance
            WHERE session_id=%s
        """, (sid,))
    }

    for u in students:

        a = marks.get(u["user_id"])

        u["status"] = (
            a["status"] if a else "absent"
        )

        u["marked_by"] = (
            a["marked_by"] if a else "No scan"
        )

    log = query("""
        SELECT
            e.edited_at,
            u.name,
            u.user_id,
            e.old_status,
            e.new_status,
            e.reason

        FROM attendance_edits e

        JOIN attendance a
        ON a.attendance_id = e.attendance_id

        JOIN users u
        ON u.user_id = a.student_id

        WHERE a.session_id=%s
        ORDER BY e.edit_id DESC
    """, (sid,))

    present = sum(
        1 for u in students
        if u["status"] == "present"
    )

    return render_template(
        "teacher/edit_attendance.html",
        s=s,
        students=students,
        log=log,
        present=present
    )


@app.route(
    "/teacher/records/<int:sid>/edit",
    methods=["POST"]
)
@login_required("teacher")
def save_edit(sid):

    s = get_teacher_session(sid)

    if not s:

        abort(404)

    back = redirect(
        url_for("edit_attendance", sid=sid)
    )

    student_id = request.form.get(
        "student_id", ""
    )

    new_status = request.form.get(
        "new_status", ""
    )

    reason = request.form.get(
        "reason", ""
    ).strip()

    if new_status not in ("present", "absent"):

        flash(
            "Invalid status.",
            "error"
        )

        return back

    if not reason:

        flash(
            "Please give a reason for the change.",
            "error"
        )

        return back

    stu = query("""
        SELECT user_id
        FROM users
        WHERE user_id=%s
        AND role='student'
        AND class_id=%s
    """, (
        student_id,
        s["class_id"]
    ), one=True)

    if not stu:

        flash(
            "Student not found in this class.",
            "error"
        )

        return back

    now = datetime.now()

    a = query("""
        SELECT
            attendance_id,
            status
        FROM attendance
        WHERE session_id=%s
        AND student_id=%s
    """, (
        sid,
        student_id
    ), one=True)

    if a:

        if a["status"] == new_status:

            flash(
                "No change: the student already has that status.",
                "error"
            )

            return back

        old_status = a["status"]

        attendance_id = a["attendance_id"]

        execute("""
            UPDATE attendance
            SET status=%s,
                marked_by='Teacher',
                marked_at=%s
            WHERE attendance_id=%s
        """, (
            new_status,
            now,
            attendance_id
        ))

    else:

        if new_status == "absent":

            flash(
                "No change: the student is already absent.",
                "error"
            )

            return back

        old_status = "absent"

        attendance_id = execute("""
            INSERT INTO attendance
            (
                session_id,
                student_id,
                status,
                marked_by,
                marked_at
            )
            VALUES (%s, %s, 'present', 'Teacher', %s)
            RETURNING attendance_id
        """, (
            sid,
            student_id,
            now
        ))

    execute("""
        INSERT INTO attendance_edits
        (
            attendance_id,
            teacher_id,
            old_status,
            new_status,
            reason,
            edited_at
        )
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (
        attendance_id,
        session["user_id"],
        old_status,
        new_status,
        reason[:255],
        now
    ))

    flash(
        f"{student_id} marked {new_status}.",
        "success"
    )

    return back


# ============================================================
# TEACHER STUDENTS REPORT AND CSV
# ============================================================

@app.route("/teacher/students")
@login_required("teacher")
def teacher_students():

    return render_template(
        "teacher/students.html",
        students=student_stats_for_teacher(
            session["user_id"]
        )
    )


@app.route("/teacher/students.csv")
@login_required("teacher")
def students_csv():

    out = io.StringIO()

    w = csv.writer(out)

    w.writerow([
        "Student ID",
        "Name",
        "Class",
        "Present",
        "Total classes",
        "Percent"
    ])

    for s in student_stats_for_teacher(
        session["user_id"]
    ):

        w.writerow([
            s["user_id"],
            s["name"],
            s["class_name"],
            s["present"],
            s["total"],
            s["percent"]
        ])

    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
            "attachment; filename=attendance_summary.csv"
        }
    )


# ============================================================
# STUDENT HELPERS
# ============================================================

def student_records(student_id):

    me = query("""
        SELECT
            user_id,
            name,
            class_id,
            created_at

        FROM users
        WHERE user_id=%s
    """, (student_id,), one=True)

    if not me or not me["class_id"]:

        return me, []

    rows = query("""
        SELECT
            s.session_id,
            s.subject,
            s.started_at,
            a.status,
            a.marked_by,

            (
                SELECT e.reason
                FROM attendance_edits e
                WHERE e.attendance_id = a.attendance_id
                ORDER BY e.edit_id DESC
                LIMIT 1
            ) AS reason

        FROM class_sessions s

        LEFT JOIN attendance a
        ON a.session_id = s.session_id
        AND a.student_id = %s

        WHERE s.class_id = %s
        AND s.started_at >= %s

        ORDER BY s.started_at DESC
    """, (
        student_id,
        me["class_id"],
        me["created_at"]
    ))

    for r in rows:

        r["status"] = r["status"] or "absent"

    return me, rows


# ============================================================
# STUDENT DASHBOARD
# ============================================================

@app.route("/student/dashboard")
@login_required("student")
def student_dashboard():

    me, records = student_records(
        session["user_id"]
    )

    cls = None

    if me and me["class_id"]:

        cls = query("""
            SELECT
                c.class_name,
                t.name AS teacher_name

            FROM classes c

            JOIN users t
            ON t.user_id = c.teacher_id

            WHERE c.class_id=%s
        """, (
            me["class_id"],
        ), one=True)

    total = len(records)

    present = sum(
        1 for r in records
        if r["status"] == "present"
    )

    today = datetime.now().date()

    today_count = sum(
        1 for r in records
        if r["started_at"].date() == today
    )

    percent = pct(present, total)

    return render_template(
        "student/dashboard.html",
        cls=cls,
        total=total,
        present=present,
        absent=total - present,
        percent=percent,
        today_count=today_count,
        low=(
            total > 0
            and percent < config.MIN_ATTENDANCE_PERCENT
        ),
        recent=records[:5]
    )


# ============================================================
# STUDENT QR SCAN
# ============================================================

@app.route("/student/scan")
@login_required("student")
def student_scan():

    return render_template("student/scan.html")


@app.route("/student/mark", methods=["POST"])
@login_required("student")
def mark_attendance():

    token = request.form.get(
        "token", ""
    ).strip()

    lat = request.form.get(
        "lat", type=float
    )

    lng = request.form.get(
        "lng", type=float
    )

    accuracy = request.form.get(
        "accuracy", type=float
    )

    def fail(msg):

        return jsonify(
            ok=False,
            message=msg
        ), 400

    if not token:

        return fail("Invalid QR code.")

    if lat is None or lng is None:

        return fail(
            "Location not available. "
            "Turn on GPS and allow location access."
        )

    if (
        accuracy is not None
        and accuracy > config.MAX_GPS_ACCURACY_M
    ):

        return fail(
            f"GPS signal too weak (accuracy {int(accuracy)} m). "
            "Move near a window and try again."
        )

    now = datetime.now()

    t = query("""
        SELECT
            t.expires_at,
            s.session_id,
            s.class_id,
            s.ended_at,
            c.latitude,
            c.longitude,
            c.radius_m

        FROM qr_tokens t

        JOIN class_sessions s
        ON s.session_id = t.session_id

        JOIN classes c
        ON c.class_id = s.class_id

        WHERE t.token=%s
    """, (token,), one=True)

    if not t:

        return fail("Invalid QR code.")

    if t["ended_at"]:

        return fail(
            "This attendance session has ended."
        )

    if t["expires_at"] <= now:

        return fail(
            "QR code expired. "
            "Ask your teacher to show a new one."
        )

    me = query(
        """
        SELECT class_id
        FROM users
        WHERE user_id=%s
        """,
        (session["user_id"],),
        one=True
    )

    if not me or me["class_id"] != t["class_id"]:

        return fail(
            "This QR is not for your class."
        )

    dist = haversine_m(
        lat,
        lng,
        float(t["latitude"]),
        float(t["longitude"])
    )

    if dist > t["radius_m"]:

        return fail(
            f"You are {int(dist)} m from the classroom. "
            f"You must be within {t['radius_m']} m."
        )

    try:

        execute("""
            INSERT INTO attendance
            (
                session_id,
                student_id,
                status,
                marked_by,
                marked_at,
                latitude,
                longitude
            )
            VALUES (%s, %s, 'present', 'QR', %s, %s, %s)
        """, (
            t["session_id"],
            session["user_id"],
            now,
            lat,
            lng
        ))

    except IntegrityError:

        return fail(
            "Your attendance for this session "
            "is already recorded."
        )

    return jsonify(
        ok=True,
        message="Attendance marked successfully!"
    )


# ============================================================
# STUDENT ATTENDANCE
# ============================================================

@app.route("/student/attendance")
@login_required("student")
def student_attendance():

    me, records = student_records(
        session["user_id"]
    )

    subjects = {}

    for r in records:

        d = subjects.setdefault(
            r["subject"],
            {
                "subject": r["subject"],
                "present": 0,
                "total": 0
            }
        )

        d["total"] += 1

        if r["status"] == "present":

            d["present"] += 1

    for d in subjects.values():

        d["percent"] = pct(
            d["present"],
            d["total"]
        )

        d["low"] = (
            d["percent"] < config.MIN_ATTENDANCE_PERCENT
        )

    return render_template(
        "student/attendance.html",
        records=records,
        subjects=sorted(
            subjects.values(),
            key=lambda d: d["subject"]
        )
    )


# ============================================================
# RUN APPLICATION
# ============================================================

if __name__ == "__main__":

    ssl_ctx = (
        "adhoc"
        if config.USE_HTTPS
        else None
    )

    app.run(
        debug=True,
        host="0.0.0.0",
        port=5000,
        ssl_context=ssl_ctx
    )
