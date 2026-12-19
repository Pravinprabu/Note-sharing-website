import hashlib
import os
import random
import re
import time
from datetime import datetime, timedelta
from urllib.parse import quote

import bcrypt
import jwt
import requests
from dotenv import load_dotenv
from flask import Flask, Response, abort, jsonify, request, stream_with_context
from flask_cors import CORS
from werkzeug.utils import secure_filename

from db import CHUNK_SIZE, close_db, create_connection, get_db, init_schema, new_id

load_dotenv()

app = Flask(__name__)
CORS(app)
app.teardown_appcontext(close_db)

JWT_SECRET = os.getenv("JWT_SECRET", "super_secret_key")
CLEANUP_SECRET = os.getenv("CLEANUP_SECRET", "").strip()

EMAILJS_SERVICE_ID = os.getenv("EMAILJS_SERVICE_ID", "service_swnkpo6")
EMAILJS_TEMPLATE_ID = os.getenv("EMAILJS_TEMPLATE_ID", "template_llo5jua")
EMAILJS_PUBLIC_KEY = os.getenv("EMAILJS_PUBLIC_KEY", "b4A-HfBLGaxF8Qnta")
EMAILJS_PRIVATE_KEY = os.getenv("EMAILJS_PRIVATE_KEY", "eRtqKzpDqa0sknHDDUhYY")

SEMESTER_TO_YEAR = {
    "Sem 1": "1st Year",
    "Sem 2": "1st Year",
    "Sem 3": "2nd Year",
    "Sem 4": "2nd Year",
    "Sem 5": "3rd Year",
    "Sem 6": "3rd Year",
    "Sem 7": "4th Year",
    "Sem 8": "4th Year",
}

CLEANUP_INTERVAL_SECONDS = 6 * 3600
_last_cleanup_ts = 0.0

# Ensure schema exists when app starts
try:
    init_schema()
except Exception as startup_err:
    print(f"[Startup Schema Notice] {startup_err}")


def verify_token(token):
    if not token:
        return None
    if token.startswith("Bearer "):
        token = token.split(" ")[1]
    try:
        decoded = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        return decoded["user_id"]
    except Exception:
        return None


def escape_like(value):
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def normalize_semester(raw):
    if not raw:
        return ""
    match = re.search(r"([1-8])", str(raw))
    if not match:
        return ""
    return f"Sem {match.group(1)}"


def normalize_regulation(raw):
    if not raw:
        return ""
    match = re.search(r"(20\d{2})", str(raw))
    if not match:
        return ""
    year_num = int(match.group(1))
    if year_num < 2020 or year_num > 2099:
        return ""
    return str(year_num)


def compute_reg_expiry(reg_str):
    reg_year = int(reg_str)
    # Keep each 2-year regulation live for 5 years (through Dec 31 of reg_year + 5)
    # so both batches and arrear students can access notes before auto-termination.
    return datetime(reg_year + 5, 12, 31, 23, 59, 59)


def serialize_note(note):
    out = dict(note)
    if "id" in out and "_id" not in out:
        out["_id"] = str(out.pop("id"))
    else:
        out["_id"] = str(out.get("_id", ""))
    if "upload_date" in out and isinstance(out["upload_date"], datetime):
        out["upload_date"] = out["upload_date"].isoformat()
    if "expires_at" in out and isinstance(out["expires_at"], datetime):
        out["expires_at"] = out["expires_at"].isoformat()
    out["downloads"] = int(out.get("downloads", 0) or 0)
    out["average_rating"] = round(float(out.get("average_rating", 0) or 0), 1)
    out["rating_count"] = int(out.get("rating_count", 0) or 0)
    out["department"] = out.get("department") or ""
    out["subject"] = out.get("subject") or ""
    out["year"] = out.get("year") or ""
    out["semester"] = out.get("semester") or ""
    out["regulation"] = out.get("regulation") or ""
    return out


def sort_clause(sort_by):
    if sort_by == "popular":
        return "ORDER BY downloads DESC, upload_date DESC"
    if sort_by == "rated":
        return "ORDER BY average_rating DESC, downloads DESC"
    return "ORDER BY upload_date DESC"


def cleanup_expired_notes(limit=25):
    """Purge expired notes and their binary chunks while preserving archived contributor stats."""
    conn = get_db()
    deleted_count = 0
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, file_id, uploader_id, downloads
            FROM notes
            WHERE expires_at <= UTC_TIMESTAMP()
            LIMIT %s
            """,
            (int(limit),),
        )
        expired_rows = cur.fetchall()

    for row in expired_rows:
        note_id = row["id"]
        file_id = row.get("file_id")
        uploader_id = row.get("uploader_id")
        downloads = int(row.get("downloads", 0) or 0)
        try:
            with conn.cursor() as cur:
                if uploader_id:
                    cur.execute(
                        """
                        UPDATE users
                        SET archived_uploads = archived_uploads + 1,
                            archived_downloads = archived_downloads + %s
                        WHERE id = %s
                        """,
                        (downloads, uploader_id),
                    )
                cur.execute("DELETE FROM saved_notes WHERE note_id = %s", (note_id,))
                cur.execute("DELETE FROM note_ratings WHERE note_id = %s", (note_id,))
                cur.execute("DELETE FROM notes WHERE id = %s", (note_id,))
                if file_id:
                    cur.execute("DELETE FROM file_chunks WHERE file_id = %s", (file_id,))
                    cur.execute("DELETE FROM files WHERE id = %s", (file_id,))
            conn.commit()
            deleted_count += 1
        except Exception as cleanup_err:
            conn.rollback()
            print(f"[Cleanup Notice] Failed purging expired note {note_id}: {cleanup_err}")

    return deleted_count


def maybe_cleanup_expired_notes():
    """Throttled automatic purge so expired regulation files free TiDB space automatically."""
    global _last_cleanup_ts
    now = time.time()
    if now - _last_cleanup_ts < CLEANUP_INTERVAL_SECONDS:
        return
    _last_cleanup_ts = now
    try:
        cleanup_expired_notes(limit=20)
    except Exception as err:
        print(f"[Throttled Cleanup Notice] {err}")


@app.route("/")
def home():
    return "Flask backend running! Note Sharing API."


@app.route("/api/admin/cleanup-expired", methods=["POST"])
def admin_cleanup_expired():
    provided = request.headers.get("X-Cleanup-Secret", "") or request.args.get("secret", "")
    if not CLEANUP_SECRET or provided != CLEANUP_SECRET:
        return jsonify({"message": "Forbidden"}), 403
    deleted = cleanup_expired_notes(limit=100)
    return jsonify({"message": "Cleanup complete", "deleted_notes": deleted}), 200


# ----------------- AUTHENTICATION -----------------

@app.route("/auth/signup", methods=["POST"])
def signup():
    data = request.json or {}
    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    department = data.get("department", "").strip()

    if not name or not email or not password or not department:
        return jsonify({"message": "Missing required fields"}), 400

    if not re.match(r"^[a-z0-9._%+-]+@rmkec\.ac\.in$", email):
        return jsonify({"message": "Please register using a valid college email (@rmkec.ac.in)"}), 400

    if len(password) < 6:
        return jsonify({"message": "Password must be at least 6 characters long"}), 400

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM users WHERE LOWER(email) = %s LIMIT 1", (email,))
        if cur.fetchone():
            return jsonify({"message": "User already exists with this email"}), 400

        hashed_password = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
        user_id = new_id()
        cur.execute(
            """
            INSERT INTO users (id, name, email, department, password_hash, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (user_id, name, email, department, hashed_password, datetime.utcnow()),
        )
    conn.commit()

    return jsonify({
        "message": "User created successfully",
        "user_id": user_id,
    }), 201


@app.route("/auth/login", methods=["POST"])
def login():
    data = request.json or {}
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"message": "Email and password are required"}), 400

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, name, email, department, password_hash
            FROM users
            WHERE LOWER(email) = %s
            LIMIT 1
            """,
            (email,),
        )
        user = cur.fetchone()
        if not user:
            return jsonify({"message": "Invalid credentials"}), 401

        stored_hash = bytes(user["password_hash"])
        if not bcrypt.checkpw(password.encode("utf-8"), stored_hash):
            return jsonify({"message": "Invalid credentials"}), 401

        user_id_str = str(user["id"])
        cur.execute("SELECT following_id FROM user_follows WHERE follower_id = %s", (user_id_str,))
        following = [row["following_id"] for row in cur.fetchall()]

        cur.execute("SELECT note_id FROM saved_notes WHERE user_id = %s", (user_id_str,))
        saved_notes = [row["note_id"] for row in cur.fetchall()]

    token = jwt.encode(
        {
            "user_id": user_id_str,
            "name": user["name"],
            "exp": datetime.utcnow() + timedelta(days=7),
        },
        JWT_SECRET,
        algorithm="HS256",
    )

    return jsonify({
        "token": token,
        "user": {
            "id": user_id_str,
            "name": user["name"],
            "email": user["email"],
            "department": user.get("department") or "",
            "following": following,
            "saved_notes": saved_notes,
        },
    }), 200


# ----------------- FORGOT & RESET PASSWORD (EMAILJS) -----------------

@app.route("/auth/forgot-password", methods=["POST"])
def forgot_password():
    data = request.json or {}
    email = data.get("email", "").strip().lower()

    if not email:
        return jsonify({"message": "Please provide your college email address."}), 400

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, name, email FROM users WHERE LOWER(email) = %s LIMIT 1",
            (email,),
        )
        user = cur.fetchone()
        if not user:
            return jsonify({"message": "No registered account found with this email."}), 404

        otp = str(random.randint(100000, 999999))
        expires_at = datetime.utcnow() + timedelta(minutes=10)

        cur.execute(
            """
            INSERT INTO password_resets (email, otp, expires_at)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE
              otp = VALUES(otp),
              expires_at = VALUES(expires_at)
            """,
            (user["email"].lower(), otp, expires_at),
        )
    conn.commit()

    user_name = user.get("name", "Student")
    valid_till_str = (datetime.utcnow() + timedelta(minutes=15) + timedelta(hours=5, minutes=30)).strftime("%I:%M %p IST")
    emailjs_payload = {
        "service_id": EMAILJS_SERVICE_ID,
        "template_id": EMAILJS_TEMPLATE_ID,
        "user_id": EMAILJS_PUBLIC_KEY,
        "accessToken": EMAILJS_PRIVATE_KEY,
        "template_params": {
            "to_email": user["email"],
            "email": user["email"],
            "recipient": user["email"],
            "to_name": user_name,
            "name": user_name,
            "user_name": user_name,
            "otp": otp,
            "OTP": otp,
            "otp_code": otp,
            "OTP_CODE": otp,
            "code": otp,
            "CODE": otp,
            "passcode": otp,
            "PASSCODE": otp,
            "token": otp,
            "TOKEN": otp,
            "auth_code": otp,
            "AUTH_CODE": otp,
            "one_time_password": otp,
            "password": otp,
            "valid_till": valid_till_str,
            "time": valid_till_str,
            "expiry_time": valid_till_str,
            "company_name": "RMKEC Notes",
            "message": f"Your password reset OTP is {otp}.",
        },
    }

    try:
        res = requests.post(
            "https://api.emailjs.com/api/v1.0/email/send",
            json=emailjs_payload,
            headers={"Content-Type": "application/json"},
            timeout=10,
        )
        if res.status_code == 200:
            return jsonify({"message": "A 6-digit OTP has been sent to your email. Please check your inbox (and spam folder)."}), 200
        print(f"[EmailJS Error] Status {res.status_code}: {res.text}")
        return jsonify({"message": "Failed to send email. Please check your EmailJS settings or try again."}), 500
    except Exception as e:
        print(f"[EmailJS Exception] {str(e)}")
        return jsonify({"message": "Error connecting to email service. Please try again later."}), 500


@app.route("/auth/reset-password", methods=["POST"])
def reset_password():
    data = request.json or {}
    email = data.get("email", "").strip().lower()
    otp = str(data.get("otp", "")).strip()
    new_password = data.get("new_password", "")

    if not email or not otp or not new_password:
        return jsonify({"message": "Email, OTP, and new password are all required."}), 400

    if len(new_password) < 6:
        return jsonify({"message": "New password must be at least 6 characters long."}), 400

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT email, otp, expires_at FROM password_resets WHERE LOWER(email) = %s LIMIT 1",
            (email,),
        )
        record = cur.fetchone()
        if not record:
            return jsonify({"message": "No active reset request found for this email. Please request a new OTP."}), 400

        if datetime.utcnow() > (record.get("expires_at") or datetime.min):
            cur.execute("DELETE FROM password_resets WHERE email = %s", (record["email"],))
            conn.commit()
            return jsonify({"message": "The OTP has expired. Please request a new one."}), 400

        if str(record.get("otp", "")).strip() != otp:
            return jsonify({"message": "Invalid OTP. Please check the 6-digit code sent to your email."}), 400

        hashed_password = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt())
        cur.execute(
            "UPDATE users SET password_hash = %s WHERE LOWER(email) = %s",
            (hashed_password, email),
        )
        cur.execute("DELETE FROM password_resets WHERE email = %s", (record["email"],))
    conn.commit()

    return jsonify({"message": "Password reset successfully! You can now log in with your new password."}), 200


# ----------------- USER PROFILE & SOCIAL -----------------

@app.route("/api/users/me", methods=["GET"])
def get_current_user():
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, name, email, department, archived_uploads, archived_downloads
            FROM users
            WHERE id = %s
            LIMIT 1
            """,
            (user_id,),
        )
        user = cur.fetchone()
        if not user:
            return jsonify({"message": "User not found"}), 404

        cur.execute("SELECT follower_id FROM user_follows WHERE following_id = %s", (user_id,))
        followers = [row["follower_id"] for row in cur.fetchall()]

        cur.execute("SELECT following_id FROM user_follows WHERE follower_id = %s", (user_id,))
        following = [row["following_id"] for row in cur.fetchall()]

        cur.execute(
            """
            SELECT sn.note_id
            FROM saved_notes sn
            INNER JOIN notes n ON sn.note_id = n.id
            WHERE sn.user_id = %s AND n.expires_at > UTC_TIMESTAMP()
            """,
            (user_id,),
        )
        saved_notes = [row["note_id"] for row in cur.fetchall()]

        cur.execute(
            """
            SELECT
              COUNT(*) AS uploads_count,
              COALESCE(SUM(downloads), 0) AS total_downloads,
              COALESCE(ROUND(AVG(CASE WHEN average_rating > 0 THEN average_rating END), 1), 0.0) AS avg_rating
            FROM notes
            WHERE uploader_id = %s AND expires_at > UTC_TIMESTAMP()
            """,
            (user_id,),
        )
        stats = cur.fetchone() or {}

    active_uploads = int(stats.get("uploads_count", 0) or 0)
    active_downloads = int(stats.get("total_downloads", 0) or 0)
    archived_uploads = int(user.get("archived_uploads", 0) or 0)
    archived_downloads = int(user.get("archived_downloads", 0) or 0)

    return jsonify({
        "id": str(user["id"]),
        "name": user["name"],
        "email": user["email"],
        "department": user.get("department") or "",
        "followers_count": len(followers),
        "following_count": len(following),
        "followers": followers,
        "following": following,
        "saved_notes": saved_notes,
        "uploads_count": active_uploads + archived_uploads,
        "total_downloads": active_downloads + archived_downloads,
        "avg_rating": float(stats.get("avg_rating", 0.0) or 0.0),
    }), 200


@app.route("/api/users/<user_id>", methods=["GET"])
def get_user_profile(user_id):
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, name, department, archived_uploads, archived_downloads FROM users WHERE id = %s LIMIT 1",
            (user_id,),
        )
        user = cur.fetchone()
        if not user:
            return jsonify({"message": "User not found"}), 404

        cur.execute("SELECT COUNT(*) AS cnt FROM user_follows WHERE following_id = %s", (user_id,))
        followers_count = int((cur.fetchone() or {}).get("cnt", 0))

        cur.execute("SELECT COUNT(*) AS cnt FROM user_follows WHERE follower_id = %s", (user_id,))
        following_count = int((cur.fetchone() or {}).get("cnt", 0))

        cur.execute(
            """
            SELECT
              COUNT(*) AS uploads_count,
              COALESCE(SUM(downloads), 0) AS total_downloads,
              COALESCE(ROUND(AVG(CASE WHEN average_rating > 0 THEN average_rating END), 1), 0.0) AS avg_rating
            FROM notes
            WHERE uploader_id = %s AND expires_at > UTC_TIMESTAMP()
            """,
            (user_id,),
        )
        stats = cur.fetchone() or {}

    return jsonify({
        "id": str(user["id"]),
        "name": user["name"],
        "department": user.get("department") or "",
        "followers_count": followers_count,
        "following_count": following_count,
        "uploads_count": int(stats.get("uploads_count", 0) or 0) + int(user.get("archived_uploads", 0) or 0),
        "total_downloads": int(stats.get("total_downloads", 0) or 0) + int(user.get("archived_downloads", 0) or 0),
        "avg_rating": float(stats.get("avg_rating", 0.0) or 0.0),
    }), 200


@app.route("/api/users/<target_user_id>/follow", methods=["POST"])
def toggle_follow(target_user_id):
    token = request.headers.get("Authorization")
    current_user_id = verify_token(token)
    if not current_user_id:
        return jsonify({"message": "Unauthorized"}), 401

    if current_user_id == target_user_id:
        return jsonify({"message": "You cannot follow yourself"}), 400

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT id, name FROM users WHERE id = %s LIMIT 1", (target_user_id,))
        target_user = cur.fetchone()
        cur.execute("SELECT id FROM users WHERE id = %s LIMIT 1", (current_user_id,))
        current_user = cur.fetchone()

        if not target_user or not current_user:
            return jsonify({"message": "User not found"}), 404

        cur.execute(
            "SELECT 1 FROM user_follows WHERE follower_id = %s AND following_id = %s LIMIT 1",
            (current_user_id, target_user_id),
        )
        exists = cur.fetchone()

        if exists:
            cur.execute(
                "DELETE FROM user_follows WHERE follower_id = %s AND following_id = %s",
                (current_user_id, target_user_id),
            )
            is_following = False
            message = f"Unfollowed {target_user['name']}"
        else:
            cur.execute(
                "INSERT IGNORE INTO user_follows (follower_id, following_id) VALUES (%s, %s)",
                (current_user_id, target_user_id),
            )
            is_following = True
            message = f"Now following {target_user['name']}"
    conn.commit()

    return jsonify({
        "message": message,
        "is_following": is_following,
    }), 200


# ----------------- NOTE UPLOAD & FILE MANAGEMENT -----------------

@app.route("/api/upload", methods=["POST"])
def upload_file():
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT id, name FROM users WHERE id = %s LIMIT 1", (user_id,))
        user = cur.fetchone()
    if not user:
        return jsonify({"message": "User not found"}), 404

    if "file" not in request.files:
        return jsonify({"message": "No file attached"}), 400

    file = request.files["file"]
    title = request.form.get("title", "").strip()
    department = request.form.get("dept", request.form.get("department", "")).strip()
    subject = request.form.get("subject", "").strip()
    year = request.form.get("year", request.form.get("year_of_study", "")).strip()
    semester = normalize_semester(request.form.get("semester", request.form.get("sem", "")))
    regulation = normalize_regulation(request.form.get("regulation", request.form.get("reg", "")))

    if not semester or semester not in SEMESTER_TO_YEAR:
        return jsonify({"message": "Please select a valid semester (Sem 1 to Sem 8)."}), 400

    if not regulation:
        return jsonify({"message": "Please select a valid regulation year (e.g. 2024 or 2026)."}), 400

    # Derive canonical year from semester and enforce 1st Year Science & Humanities rule
    expected_year = SEMESTER_TO_YEAR[semester]
    if year and year != expected_year:
        return jsonify({"message": f"{semester} belongs to {expected_year}."}), 400
    year = expected_year

    if year == "1st Year" or department.lower() == "science and humanities":
        if semester not in ("Sem 1", "Sem 2"):
            return jsonify({"message": "Science and Humanities covers 1st Year (Sem 1 & Sem 2) only."}), 400
        department = "Science and Humanities"
        year = "1st Year"

    if not title or not year or not department or not subject:
        return jsonify({"message": "Title, year, semester, regulation, department, and subject are all required."}), 400

    if file.filename == "":
        return jsonify({"message": "No selected file"}), 400

    file.seek(0, os.SEEK_END)
    file_length = file.tell()
    file.seek(0, os.SEEK_SET)

    if file_length > 20 * 1024 * 1024:
        return jsonify({"message": "File exceeds 20MB limit. Please compress it or use ZIP files."}), 400

    filename_lower = file.filename.lower()
    if not filename_lower.endswith((".pdf", ".zip")):
        return jsonify({"message": "Only PDF and ZIP files are allowed"}), 400

    username_safe = secure_filename(user["name"])
    original_filename = secure_filename(file.filename)
    new_filename = f"{username_safe}_{datetime.now().strftime('%Y%m%d%H%M%S')}_{original_filename}"
    content_type = file.content_type or "application/octet-stream"

    file_id = new_id()
    note_id = new_id()
    now = datetime.utcnow()
    expires_at = compute_reg_expiry(regulation)

    hasher = hashlib.sha256()
    total_len = 0
    chunk_index = 0

    try:
        while True:
            chunk = file.stream.read(CHUNK_SIZE)
            if not chunk:
                break
            hasher.update(chunk)
            total_len += len(chunk)
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO file_chunks (file_id, chunk_index, data) VALUES (%s, %s, %s)",
                    (file_id, chunk_index, chunk),
                )
            conn.commit()
            chunk_index += 1

        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO files (id, filename, content_type, length, chunk_size, sha256, upload_date)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (file_id, new_filename, content_type, total_len, CHUNK_SIZE, hasher.hexdigest(), now),
            )
            cur.execute(
                """
                INSERT INTO notes (
                  id, title, department, subject, year, semester, regulation,
                  filename, original_filename, file_id, uploader_id, uploader_name,
                  upload_date, expires_at, downloads, average_rating, rating_count
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, 0.0, 0)
                """,
                (
                    note_id,
                    title,
                    department,
                    subject,
                    year,
                    semester,
                    regulation,
                    new_filename,
                    original_filename,
                    file_id,
                    user_id,
                    user["name"],
                    now,
                    expires_at,
                ),
            )
        conn.commit()
    except Exception as err:
        try:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM file_chunks WHERE file_id = %s", (file_id,))
                cur.execute("DELETE FROM files WHERE id = %s", (file_id,))
            conn.commit()
        except Exception:
            pass
        return jsonify({"message": f"Error uploading file: {str(err)}"}), 500

    note = {
        "id": note_id,
        "title": title,
        "department": department,
        "subject": subject,
        "year": year,
        "semester": semester,
        "regulation": regulation,
        "filename": new_filename,
        "original_filename": original_filename,
        "file_id": file_id,
        "uploader_id": user_id,
        "uploader_name": user["name"],
        "upload_date": now,
        "expires_at": expires_at,
        "downloads": 0,
        "average_rating": 0.0,
        "rating_count": 0,
    }
    return jsonify({"message": "Notes uploaded successfully!", "note": serialize_note(note)}), 201


@app.route("/api/files/<file_id>", methods=["GET"])
def get_file(file_id):
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, filename, content_type, length FROM files WHERE id = %s LIMIT 1",
            (file_id,),
        )
        file_meta = cur.fetchone()
        if not file_meta:
            abort(404, description="File not found")

        cur.execute("SELECT expires_at FROM notes WHERE file_id = %s LIMIT 1", (file_id,))
        note_row = cur.fetchone()
        if note_row and note_row.get("expires_at") and note_row["expires_at"] <= datetime.utcnow():
            abort(410, description="This regulation note has expired and been terminated.")

        action = request.args.get("action", "download").strip().lower()
        as_attachment = (action != "view")

        if as_attachment:
            cur.execute("UPDATE notes SET downloads = downloads + 1 WHERE file_id = %s", (file_id,))
            conn.commit()

    def generate_chunks():
        stream_conn = create_connection(autocommit=True)
        try:
            chunk_idx = 0
            while True:
                with stream_conn.cursor() as cur:
                    cur.execute(
                        "SELECT data FROM file_chunks WHERE file_id = %s AND chunk_index = %s LIMIT 1",
                        (file_id, chunk_idx),
                    )
                    row = cur.fetchone()
                if not row:
                    break
                yield bytes(row["data"])
                chunk_idx += 1
        finally:
            stream_conn.close()

    filename = file_meta["filename"] or f"{file_id}.bin"
    disposition_type = "attachment" if as_attachment else "inline"
    ascii_name = filename.encode("ascii", "ignore").decode("ascii") or "note"
    content_disp = f'{disposition_type}; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(filename)}'

    headers = {
        "Content-Disposition": content_disp,
        "Access-Control-Expose-Headers": "Content-Disposition",
    }
    if file_meta.get("length") is not None:
        headers["Content-Length"] = str(file_meta["length"])

    return Response(
        stream_with_context(generate_chunks()),
        mimetype=file_meta["content_type"] or "application/octet-stream",
        headers=headers,
    )


@app.route("/api/notes/<note_id>", methods=["DELETE"])
def delete_note(note_id):
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, uploader_id, file_id FROM notes WHERE id = %s LIMIT 1", (note_id,))
            note = cur.fetchone()
            if not note:
                return jsonify({"message": "Note not found"}), 404

            if note.get("uploader_id") != user_id:
                return jsonify({"message": "Permission denied. You can only delete your own notes."}), 403

            cur.execute("DELETE FROM saved_notes WHERE note_id = %s", (note_id,))
            cur.execute("DELETE FROM note_ratings WHERE note_id = %s", (note_id,))
            cur.execute("DELETE FROM notes WHERE id = %s", (note_id,))

            file_id = note.get("file_id")
            if file_id:
                cur.execute("DELETE FROM file_chunks WHERE file_id = %s", (file_id,))
                cur.execute("DELETE FROM files WHERE id = %s", (file_id,))
        conn.commit()
        return jsonify({"message": "Note deleted successfully"}), 200
    except Exception as e:
        conn.rollback()
        return jsonify({"message": f"Error deleting note: {str(e)}"}), 500


# ----------------- NOTE BROWSING, SEARCH & INTERACTIONS -----------------

@app.route("/api/notes", methods=["GET"])
def get_notes():
    maybe_cleanup_expired_notes()

    dept = request.args.get("dept", "").strip()
    year = request.args.get("year", "").strip()
    sem = normalize_semester(request.args.get("sem", request.args.get("semester", "")))
    reg = normalize_regulation(request.args.get("reg", request.args.get("regulation", "")))
    search = request.args.get("search", "").strip()
    sort_by = request.args.get("sort", "recent").strip()
    uploader_id = request.args.get("uploader_id", "").strip()

    conditions = ["expires_at > UTC_TIMESTAMP()"]
    params = []

    if dept and dept.lower() != "all":
        conditions.append("LOWER(department) = LOWER(%s)")
        params.append(dept)

    if year and year.lower() != "all":
        conditions.append("LOWER(year) = LOWER(%s)")
        params.append(year)

    if sem:
        conditions.append("LOWER(semester) = LOWER(%s)")
        params.append(sem)

    if reg:
        conditions.append("regulation = %s")
        params.append(reg)

    if search:
        like_term = f"%{escape_like(search)}%"
        conditions.append(
            "(title LIKE %s OR subject LIKE %s OR uploader_name LIKE %s OR department LIKE %s OR year LIKE %s OR semester LIKE %s OR regulation LIKE %s)"
        )
        params.extend([like_term, like_term, like_term, like_term, like_term, like_term, like_term])

    if uploader_id:
        conditions.append("uploader_id = %s")
        params.append(uploader_id)

    where_sql = "WHERE " + " AND ".join(conditions)
    sql = f"""
        SELECT id, title, department, subject, year, semester, regulation,
               filename, original_filename, file_id, uploader_id, uploader_name,
               upload_date, expires_at, downloads, average_rating, rating_count
        FROM notes
        {where_sql}
        {sort_clause(sort_by)}
    """

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(sql, tuple(params))
        rows = cur.fetchall()

    return jsonify([serialize_note(row) for row in rows]), 200


@app.route("/api/notes/feed", methods=["GET"])
def get_feed_notes():
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    sort_by = request.args.get("sort", "recent").strip()

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM users WHERE id = %s LIMIT 1", (user_id,))
        if not cur.fetchone():
            return jsonify({"message": "User not found"}), 404

        cur.execute(
            f"""
            SELECT n.id, n.title, n.department, n.subject, n.year, n.semester, n.regulation,
                   n.filename, n.original_filename, n.file_id, n.uploader_id, n.uploader_name,
                   n.upload_date, n.expires_at, n.downloads, n.average_rating, n.rating_count
            FROM notes n
            INNER JOIN user_follows uf ON n.uploader_id = uf.following_id
            WHERE uf.follower_id = %s AND n.expires_at > UTC_TIMESTAMP()
            {sort_clause(sort_by)}
            """,
            (user_id,),
        )
        rows = cur.fetchall()

    return jsonify([serialize_note(row) for row in rows]), 200


@app.route("/api/notes/saved", methods=["GET"])
def get_saved_notes():
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM users WHERE id = %s LIMIT 1", (user_id,))
        if not cur.fetchone():
            return jsonify({"message": "User not found"}), 404

        cur.execute(
            """
            SELECT n.id, n.title, n.department, n.subject, n.year, n.semester, n.regulation,
                   n.filename, n.original_filename, n.file_id, n.uploader_id, n.uploader_name,
                   n.upload_date, n.expires_at, n.downloads, n.average_rating, n.rating_count
            FROM notes n
            INNER JOIN saved_notes sn ON n.id = sn.note_id
            WHERE sn.user_id = %s AND n.expires_at > UTC_TIMESTAMP()
            ORDER BY n.upload_date DESC
            """,
            (user_id,),
        )
        rows = cur.fetchall()

    return jsonify([serialize_note(row) for row in rows]), 200


@app.route("/api/notes/<note_id>/favorite", methods=["POST"])
def toggle_favorite(note_id):
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM users WHERE id = %s LIMIT 1", (user_id,))
        if not cur.fetchone():
            return jsonify({"message": "User not found"}), 404

        cur.execute(
            "SELECT 1 FROM saved_notes WHERE user_id = %s AND note_id = %s LIMIT 1",
            (user_id, note_id),
        )
        exists = cur.fetchone()

        if exists:
            cur.execute(
                "DELETE FROM saved_notes WHERE user_id = %s AND note_id = %s",
                (user_id, note_id),
            )
            is_favorite = False
            message = "Removed from saved notes"
        else:
            cur.execute(
                "INSERT IGNORE INTO saved_notes (user_id, note_id) VALUES (%s, %s)",
                (user_id, note_id),
            )
            is_favorite = True
            message = "Saved to favorites"
    conn.commit()

    return jsonify({"message": message, "is_favorite": is_favorite}), 200


@app.route("/api/notes/<note_id>/rate", methods=["POST"])
def rate_note(note_id):
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    data = request.json or {}
    try:
        rating_value = int(data.get("rating", 0))
    except (ValueError, TypeError):
        return jsonify({"message": "Invalid rating format"}), 400

    if rating_value < 1 or rating_value > 5:
        return jsonify({"message": "Rating must be between 1 and 5"}), 400

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM notes WHERE id = %s AND expires_at > UTC_TIMESTAMP() LIMIT 1", (note_id,))
            if not cur.fetchone():
                return jsonify({"message": "Note not found or expired"}), 404

            cur.execute(
                """
                INSERT INTO note_ratings (note_id, user_id, rating, created_at)
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  rating = VALUES(rating),
                  created_at = VALUES(created_at)
                """,
                (note_id, user_id, rating_value, datetime.utcnow()),
            )
            cur.execute(
                "SELECT ROUND(AVG(rating), 1) AS avg_rating, COUNT(*) AS cnt FROM note_ratings WHERE note_id = %s",
                (note_id,),
            )
            agg = cur.fetchone() or {}
            avg_rating = float(agg.get("avg_rating", 0.0) or 0.0)
            rating_count = int(agg.get("cnt", 0) or 0)

            cur.execute(
                "UPDATE notes SET average_rating = %s, rating_count = %s WHERE id = %s",
                (avg_rating, rating_count, note_id),
            )
        conn.commit()

        return jsonify({
            "message": "Rating submitted successfully",
            "average_rating": avg_rating,
            "rating_count": rating_count,
        }), 200
    except Exception as e:
        conn.rollback()
        return jsonify({"message": f"Error saving rating: {str(e)}"}), 500


# ----------------- LEADERBOARD -----------------

@app.route("/api/leaderboard", methods=["GET"])
def get_leaderboard():
    maybe_cleanup_expired_notes()

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                  u.id AS id,
                  u.name AS name,
                  COALESCE(NULLIF(u.department, ''), NULLIF(MAX(n.department), ''), 'General') AS dept,
                  (COUNT(n.id) + u.archived_uploads) AS uploads,
                  (COALESCE(SUM(n.downloads), 0) + u.archived_downloads) AS downloads,
                  ((COUNT(n.id) + u.archived_uploads) * 15 + (COALESCE(SUM(n.downloads), 0) + u.archived_downloads) * 2) AS score
                FROM users u
                LEFT JOIN notes n
                  ON n.uploader_id = u.id AND n.expires_at > UTC_TIMESTAMP()
                GROUP BY u.id, u.name, u.department, u.archived_uploads, u.archived_downloads
                HAVING uploads > 0
                ORDER BY score DESC
                LIMIT 10
                """
            )
            top_students = [
                {
                    "id": str(row["id"]),
                    "name": row["name"],
                    "dept": row["dept"],
                    "uploads": int(row["uploads"] or 0),
                    "downloads": int(row["downloads"] or 0),
                    "score": int(row["score"] or 0),
                }
                for row in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT id, file_id, title, subject, department, semester, regulation,
                       uploader_name, average_rating, downloads
                FROM notes
                WHERE expires_at > UTC_TIMESTAMP()
                ORDER BY average_rating DESC, downloads DESC
                LIMIT 10
                """
            )
            top_notes = [
                {
                    "id": str(row["id"]),
                    "file_id": row.get("file_id") or "",
                    "title": row.get("title") or "Untitled",
                    "subject": row.get("subject") or row.get("department") or "General",
                    "semester": row.get("semester") or "",
                    "regulation": row.get("regulation") or "",
                    "author": row.get("uploader_name") or "Anonymous",
                    "rating": round(float(row.get("average_rating", 0) or 0), 1),
                    "downloads": int(row.get("downloads", 0) or 0),
                }
                for row in cur.fetchall()
            ]

        return jsonify({
            "top_students": top_students,
            "top_notes": top_notes,
        }), 200
    except Exception as e:
        return jsonify({"message": f"Error calculating leaderboard: {str(e)}"}), 500


# ----------------- FEEDBACK ENDPOINT -----------------

@app.route("/api/feedback", methods=["POST"])
def submit_feedback():
    data = request.json or {}
    feedback_text = data.get("message", "").strip()
    sender_name = data.get("name", "").strip() or "Anonymous Student"
    sender_email = data.get("email", "").strip() or "Not provided"
    category = data.get("category", "General Feedback")

    if not feedback_text:
        return jsonify({"message": "Please write your feedback before submitting."}), 400

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO feedbacks (id, name, email, category, message, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (new_id(), sender_name, sender_email, category, feedback_text, datetime.utcnow()),
        )
    conn.commit()

    return jsonify({"message": "Thank you! Your feedback has been received."}), 201


if __name__ == "__main__":
    app.run(debug=True, port=5000)
