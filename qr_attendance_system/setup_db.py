
from db import get_db


def create_tables():
    conn = get_db()

    try:
        with conn.cursor() as cur:

            # USERS TABLE
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id VARCHAR(20) PRIMARY KEY,
                    name VARCHAR(100) NOT NULL,
                    role VARCHAR(10) NOT NULL
                        CHECK (role IN ('teacher', 'student')),
                    password_hash TEXT NOT NULL,
                    class_id INTEGER,
                    failed_attempts INTEGER NOT NULL DEFAULT 0,
                    locked_until TIMESTAMP NULL,
                    created_at TIMESTAMP NOT NULL
                )
            """)

            # CLASSES TABLE
            cur.execute("""
                CREATE TABLE IF NOT EXISTS classes (
                    class_id SERIAL PRIMARY KEY,
                    class_name VARCHAR(50) NOT NULL UNIQUE,
                    teacher_id VARCHAR(20) NOT NULL
                        REFERENCES users(user_id),
                    latitude NUMERIC(10, 7) NOT NULL,
                    longitude NUMERIC(10, 7) NOT NULL,
                    radius_m INTEGER NOT NULL DEFAULT 50
                )
            """)

            # Add users -> classes foreign key safely
            cur.execute("""
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1
                        FROM pg_constraint
                        WHERE conname = 'fk_users_class'
                    ) THEN
                        ALTER TABLE users
                        ADD CONSTRAINT fk_users_class
                        FOREIGN KEY (class_id)
                        REFERENCES classes(class_id);
                    END IF;
                END
                $$;
            """)

            # DEVICE LOGINS TABLE
            cur.execute("""
                CREATE TABLE IF NOT EXISTS device_logins (
                    device_id VARCHAR(64) PRIMARY KEY,
                    active_user_id VARCHAR(20)
                        REFERENCES users(user_id),
                    last_logout_time TIMESTAMP NULL
                )
            """)

            # CLASS SESSIONS TABLE
            cur.execute("""
                CREATE TABLE IF NOT EXISTS class_sessions (
                    session_id SERIAL PRIMARY KEY,
                    class_id INTEGER NOT NULL
                        REFERENCES classes(class_id),
                    teacher_id VARCHAR(20) NOT NULL
                        REFERENCES users(user_id),
                    subject VARCHAR(100) NOT NULL,
                    started_at TIMESTAMP NOT NULL,
                    ended_at TIMESTAMP NULL
                )
            """)

            # QR TOKENS TABLE
            cur.execute("""
                CREATE TABLE IF NOT EXISTS qr_tokens (
                    token_id SERIAL PRIMARY KEY,
                    session_id INTEGER NOT NULL
                        REFERENCES class_sessions(session_id),
                    token VARCHAR(64) NOT NULL UNIQUE,
                    created_at TIMESTAMP NOT NULL,
                    expires_at TIMESTAMP NOT NULL
                )
            """)

            # ATTENDANCE TABLE
            cur.execute("""
                CREATE TABLE IF NOT EXISTS attendance (
                    attendance_id SERIAL PRIMARY KEY,
                    session_id INTEGER NOT NULL
                        REFERENCES class_sessions(session_id),
                    student_id VARCHAR(20) NOT NULL
                        REFERENCES users(user_id),
                    status VARCHAR(10) NOT NULL
                        CHECK (status IN ('present', 'absent')),
                    marked_by VARCHAR(10) NOT NULL
                        CHECK (marked_by IN ('QR', 'Teacher')),
                    marked_at TIMESTAMP NOT NULL,
                    latitude NUMERIC(10, 7),
                    longitude NUMERIC(10, 7),
                    CONSTRAINT unique_session_student
                        UNIQUE (session_id, student_id)
                )
            """)

            # ATTENDANCE EDITS TABLE
            cur.execute("""
                CREATE TABLE IF NOT EXISTS attendance_edits (
                    edit_id SERIAL PRIMARY KEY,
                    attendance_id INTEGER NOT NULL
                        REFERENCES attendance(attendance_id),
                    teacher_id VARCHAR(20) NOT NULL
                        REFERENCES users(user_id),
                    old_status VARCHAR(10) NOT NULL
                        CHECK (old_status IN ('present', 'absent')),
                    new_status VARCHAR(10) NOT NULL
                        CHECK (new_status IN ('present', 'absent')),
                    reason VARCHAR(255) NOT NULL,
                    edited_at TIMESTAMP NOT NULL
                )
            """)

            # Useful indexes
            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_sessions_teacher
                ON class_sessions(teacher_id)
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_sessions_class
                ON class_sessions(class_id)
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_attendance_student
                ON attendance(student_id)
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_qr_session
                ON qr_tokens(session_id)
            """)

        conn.commit()
        print("All PostgreSQL tables created successfully!")

    except Exception as e:
        conn.rollback()
        print("Database setup failed:", e)
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    create_tables()
