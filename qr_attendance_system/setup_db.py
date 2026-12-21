"""Creates the database and all tables. Run once:  python setup_db.py"""
import mysql.connector
import config

TABLES = [
    """CREATE TABLE users (
        user_id VARCHAR(20) PRIMARY KEY,
        name VARCHAR(100) NOT NULL,
        role ENUM('teacher','student') NOT NULL,
        password_hash VARCHAR(255) NOT NULL,
        class_id INT NULL,
        failed_attempts INT NOT NULL DEFAULT 0,
        locked_until DATETIME NULL,
        created_at DATETIME NOT NULL
    )""",
    """CREATE TABLE classes (
        class_id INT AUTO_INCREMENT PRIMARY KEY,
        class_name VARCHAR(50) NOT NULL UNIQUE,
        teacher_id VARCHAR(20) NOT NULL,
        latitude DECIMAL(10,7) NOT NULL,
        longitude DECIMAL(10,7) NOT NULL,
        radius_m INT NOT NULL DEFAULT 50,
        FOREIGN KEY (teacher_id) REFERENCES users(user_id)
    )""",
    """ALTER TABLE users ADD CONSTRAINT fk_users_class
        FOREIGN KEY (class_id) REFERENCES classes(class_id)""",
    """CREATE TABLE device_logins (
        device_id VARCHAR(64) PRIMARY KEY,
        active_user_id VARCHAR(20) NULL,
        last_logout_time DATETIME NULL
    )""",
    """CREATE TABLE class_sessions (
        session_id INT AUTO_INCREMENT PRIMARY KEY,
        class_id INT NOT NULL,
        teacher_id VARCHAR(20) NOT NULL,
        subject VARCHAR(100) NOT NULL,
        started_at DATETIME NOT NULL,
        ended_at DATETIME NULL,
        FOREIGN KEY (class_id) REFERENCES classes(class_id),
        FOREIGN KEY (teacher_id) REFERENCES users(user_id)
    )""",
    """CREATE TABLE qr_tokens (
        token_id INT AUTO_INCREMENT PRIMARY KEY,
        session_id INT NOT NULL,
        token VARCHAR(64) NOT NULL UNIQUE,
        created_at DATETIME NOT NULL,
        expires_at DATETIME NOT NULL,
        FOREIGN KEY (session_id) REFERENCES class_sessions(session_id)
    )""",
    """CREATE TABLE attendance (
        attendance_id INT AUTO_INCREMENT PRIMARY KEY,
        session_id INT NOT NULL,
        student_id VARCHAR(20) NOT NULL,
        status ENUM('present','absent') NOT NULL DEFAULT 'present',
        marked_by ENUM('QR','Teacher') NOT NULL DEFAULT 'QR',
        marked_at DATETIME NOT NULL,
        latitude DECIMAL(10,7) NULL,
        longitude DECIMAL(10,7) NULL,
        UNIQUE KEY one_per_session (session_id, student_id),
        FOREIGN KEY (session_id) REFERENCES class_sessions(session_id),
        FOREIGN KEY (student_id) REFERENCES users(user_id)
    )""",
    """CREATE TABLE attendance_edits (
        edit_id INT AUTO_INCREMENT PRIMARY KEY,
        attendance_id INT NOT NULL,
        teacher_id VARCHAR(20) NOT NULL,
        old_status VARCHAR(10) NOT NULL,
        new_status VARCHAR(10) NOT NULL,
        reason VARCHAR(255) NOT NULL,
        edited_at DATETIME NOT NULL,
        FOREIGN KEY (attendance_id) REFERENCES attendance(attendance_id),
        FOREIGN KEY (teacher_id) REFERENCES users(user_id)
    )""",
]


def main():
    print(f"This will DELETE the database '{config.DB_NAME}' (if it exists) and create it fresh.")
    if input("Type YES to continue: ").strip() != "YES":
        print("Cancelled.")
        return
    conn = mysql.connector.connect(host=config.DB_HOST, user=config.DB_USER,
                                   password=config.DB_PASSWORD)
    cur = conn.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS {config.DB_NAME}")
    cur.execute(f"CREATE DATABASE {config.DB_NAME}")
    cur.execute(f"USE {config.DB_NAME}")
    for sql in TABLES:
        cur.execute(sql)
    conn.commit()
    cur.close()
    conn.close()
    print("Database and tables created successfully.")


if __name__ == "__main__":
    main()
