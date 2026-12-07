import os
import re
import random
import requests
from flask import Flask, jsonify, request, send_file, abort
from flask_cors import CORS
from pymongo import MongoClient
from bson.objectid import ObjectId
import bcrypt
import jwt
from datetime import datetime, timedelta
from dotenv import load_dotenv
from werkzeug.utils import secure_filename
import gridfs
import io

load_dotenv()

app = Flask(__name__)
# Allow CORS for main frontend routes
CORS(app)

MONGO_URI = os.getenv("MONGO_URI")
JWT_SECRET = os.getenv("JWT_SECRET", "super_secret_key")

EMAILJS_SERVICE_ID = os.getenv("EMAILJS_SERVICE_ID", "service_swnkpo6")
EMAILJS_TEMPLATE_ID = os.getenv("EMAILJS_TEMPLATE_ID", "template_llo5jua")
EMAILJS_PUBLIC_KEY = os.getenv("EMAILJS_PUBLIC_KEY", "b4A-HfBLGaxF8Qnta")
EMAILJS_PRIVATE_KEY = os.getenv("EMAILJS_PRIVATE_KEY", "eRtqKzpDqa0sknHDDUhYY")

client = MongoClient(MONGO_URI)
db = client.get_database("notesharing") # Explicitly specify the database
users_collection = db["users"]
notes_collection = db["notes"]
password_resets_collection = db["password_resets"]
feedbacks_collection = db["feedbacks"]
fs = gridfs.GridFS(db)

UPLOAD_FOLDER = 'uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Helper to verify token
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

def serialize_note(note):
    note["_id"] = str(note["_id"])
    if "upload_date" in note and isinstance(note["upload_date"], datetime):
        note["upload_date"] = note["upload_date"].isoformat()
    note["downloads"] = note.get("downloads", 0)
    note["average_rating"] = round(float(note.get("average_rating", 0)), 1)
    note["rating_count"] = len(note.get("ratings", []))
    note["department"] = note.get("department", "")
    note["subject"] = note.get("subject", "")
    note["year"] = note.get("year", "")
    return note

@app.route("/")
def home():
    return "Flask backend running! Note Sharing API."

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

    if users_collection.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}}):
        return jsonify({"message": "User already exists with this email"}), 400

    hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    
    user = {
        "name": name,
        "email": email,
        "department": department,
        "password": hashed_password,
        "followers": [],
        "following": [],
        "saved_notes": [],
        "created_at": datetime.utcnow()
    }
    result = users_collection.insert_one(user)
    return jsonify({
        "message": "User created successfully",
        "user_id": str(result.inserted_id)
    }), 201

@app.route("/auth/login", methods=["POST"])
def login():
    data = request.json or {}
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"message": "Email and password are required"}), 400

    user = users_collection.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
    if not user:
        return jsonify({"message": "Invalid credentials"}), 401

    if bcrypt.checkpw(password.encode('utf-8'), user["password"]):
        user_id_str = str(user["_id"])
        token = jwt.encode({
            "user_id": user_id_str,
            "name": user["name"],
            "exp": datetime.utcnow() + timedelta(days=7)
        }, JWT_SECRET, algorithm="HS256")
        return jsonify({
            "token": token,
            "user": {
                "id": user_id_str,
                "name": user["name"],
                "email": user["email"],
                "department": user.get("department", ""),
                "following": user.get("following", []),
                "saved_notes": user.get("saved_notes", [])
            }
        }), 200
    else:
        return jsonify({"message": "Invalid credentials"}), 401

# ----------------- FORGOT & RESET PASSWORD (EMAILJS) -----------------

@app.route("/auth/forgot-password", methods=["POST"])
def forgot_password():
    data = request.json or {}
    email = data.get("email", "").strip().lower()

    if not email:
        return jsonify({"message": "Please provide your college email address."}), 400

    user = users_collection.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
    if not user:
        return jsonify({"message": "No registered account found with this email."}), 404

    # Generate secure 6-digit OTP
    otp = str(random.randint(100000, 999999))
    expires_at = datetime.utcnow() + timedelta(minutes=10)

    # Save / update in password_resets collection
    password_resets_collection.update_one(
        {"email": user["email"]},
        {"$set": {"otp": otp, "expires_at": expires_at}},
        upsert=True
    )

    # Dispatch email using EmailJS REST API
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
            "message": f"Your password reset OTP is {otp}."
        }
    }

    try:
        res = requests.post(
            "https://api.emailjs.com/api/v1.0/email/send",
            json=emailjs_payload,
            headers={"Content-Type": "application/json"},
            timeout=10
        )
        if res.status_code == 200:
            return jsonify({"message": "A 6-digit OTP has been sent to your email. Please check your inbox (and spam folder)."}), 200
        else:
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

    # Look up OTP record
    record = password_resets_collection.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
    if not record:
        return jsonify({"message": "No active reset request found for this email. Please request a new OTP."}), 400

    if datetime.utcnow() > record.get("expires_at", datetime.min):
        password_resets_collection.delete_one({"_id": record["_id"]})
        return jsonify({"message": "The OTP has expired. Please request a new one."}), 400

    if str(record.get("otp", "")).strip() != otp:
        return jsonify({"message": "Invalid OTP. Please check the 6-digit code sent to your email."}), 400

    # Hash new password and update user
    hashed_password = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt())
    users_collection.update_one(
        {"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}},
        {"$set": {"password": hashed_password}}
    )

    # Clean up OTP record
    password_resets_collection.delete_one({"_id": record["_id"]})

    return jsonify({"message": "Password reset successfully! You can now log in with your new password."}), 200

# ----------------- USER PROFILE & SOCIAL -----------------

@app.route("/api/users/me", methods=["GET"])
def get_current_user():
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    user = users_collection.find_one({"_id": ObjectId(user_id)})
    if not user:
        return jsonify({"message": "User not found"}), 404

    # Calculate user's uploaded notes stats
    user_notes = list(notes_collection.find({"uploader_id": user_id}))
    total_downloads = sum(n.get("downloads", 0) for n in user_notes)
    ratings = [n.get("average_rating", 0) for n in user_notes if n.get("average_rating", 0) > 0]
    avg_rating = round(sum(ratings) / len(ratings), 1) if ratings else 0.0

    return jsonify({
        "id": str(user["_id"]),
        "name": user["name"],
        "email": user["email"],
        "department": user.get("department", ""),
        "followers_count": len(user.get("followers", [])),
        "following_count": len(user.get("following", [])),
        "followers": user.get("followers", []),
        "following": user.get("following", []),
        "saved_notes": user.get("saved_notes", []),
        "uploads_count": len(user_notes),
        "total_downloads": total_downloads,
        "avg_rating": avg_rating
    }), 200

@app.route("/api/users/<user_id>", methods=["GET"])
def get_user_profile(user_id):
    try:
        user = users_collection.find_one({"_id": ObjectId(user_id)})
        if not user:
            return jsonify({"message": "User not found"}), 404

        user_notes = list(notes_collection.find({"uploader_id": user_id}))
        total_downloads = sum(n.get("downloads", 0) for n in user_notes)
        ratings = [n.get("average_rating", 0) for n in user_notes if n.get("average_rating", 0) > 0]
        avg_rating = round(sum(ratings) / len(ratings), 1) if ratings else 0.0

        return jsonify({
            "id": str(user["_id"]),
            "name": user["name"],
            "department": user.get("department", ""),
            "followers_count": len(user.get("followers", [])),
            "following_count": len(user.get("following", [])),
            "uploads_count": len(user_notes),
            "total_downloads": total_downloads,
            "avg_rating": avg_rating
        }), 200
    except Exception:
        return jsonify({"message": "Invalid user ID"}), 400

@app.route("/api/users/<target_user_id>/follow", methods=["POST"])
def toggle_follow(target_user_id):
    token = request.headers.get("Authorization")
    current_user_id = verify_token(token)
    if not current_user_id:
        return jsonify({"message": "Unauthorized"}), 401

    if current_user_id == target_user_id:
        return jsonify({"message": "You cannot follow yourself"}), 400

    try:
        target_obj_id = ObjectId(target_user_id)
        current_obj_id = ObjectId(current_user_id)
    except Exception:
        return jsonify({"message": "Invalid user ID"}), 400

    target_user = users_collection.find_one({"_id": target_obj_id})
    current_user = users_collection.find_one({"_id": current_obj_id})

    if not target_user or not current_user:
        return jsonify({"message": "User not found"}), 404

    current_following = current_user.get("following", [])

    if target_user_id in current_following:
        # Unfollow
        users_collection.update_one({"_id": current_obj_id}, {"$pull": {"following": target_user_id}})
        users_collection.update_one({"_id": target_obj_id}, {"$pull": {"followers": current_user_id}})
        is_following = False
        message = f"Unfollowed {target_user['name']}"
    else:
        # Follow
        users_collection.update_one({"_id": current_obj_id}, {"$addToSet": {"following": target_user_id}})
        users_collection.update_one({"_id": target_obj_id}, {"$addToSet": {"followers": current_user_id}})
        is_following = True
        message = f"Now following {target_user['name']}"

    return jsonify({
        "message": message,
        "is_following": is_following
    }), 200

# ----------------- NOTE UPLOAD & FILE MANAGEMENT -----------------

@app.route("/api/upload", methods=["POST"])
def upload_file():
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    user = users_collection.find_one({"_id": ObjectId(user_id)})
    if not user:
        return jsonify({"message": "User not found"}), 404

    if 'file' not in request.files:
        return jsonify({"message": "No file attached"}), 400
    
    file = request.files['file']
    title = request.form.get("title", "").strip()
    department = request.form.get("dept", request.form.get("department", "")).strip()
    subject = request.form.get("subject", "").strip()
    year = request.form.get("year", request.form.get("year_of_study", "")).strip()

    # Rule: 1st year notes all belong to Science and Humanities
    if year == "1st Year" or department.lower() == "science and humanities":
        department = "Science and Humanities"
        year = "1st Year"

    if not title or not year or not department or not subject:
        return jsonify({"message": "Title, year of study, department, and subject are all required."}), 400

    if file.filename == '':
        return jsonify({"message": "No selected file"}), 400
    
    # Check file size (20 MB limit)
    file.seek(0, os.SEEK_END)
    file_length = file.tell()
    file.seek(0, os.SEEK_SET) # reset file pointer
    
    if file_length > 20 * 1024 * 1024:
        return jsonify({"message": "File exceeds 20MB limit. Please compress it or use ZIP files."}), 400

    filename_lower = file.filename.lower()
    if filename_lower.endswith(('.pdf', '.zip')):
        username_safe = secure_filename(user["name"])
        original_filename = secure_filename(file.filename)
        new_filename = f"{username_safe}_{datetime.now().strftime('%Y%m%d%H%M%S')}_{original_filename}"
        
        file_id = fs.put(file, filename=new_filename, content_type=file.content_type)

        note = {
            "title": title or "Untitled Document",
            "department": department,
            "subject": subject,
            "year": year,
            "filename": new_filename,
            "original_filename": original_filename,
            "file_id": str(file_id),
            "uploader_id": user_id,
            "uploader_name": user["name"],
            "upload_date": datetime.utcnow(),
            "downloads": 0,
            "ratings": [],
            "average_rating": 0.0
        }
        res = notes_collection.insert_one(note)
        note["_id"] = str(res.inserted_id)
        return jsonify({"message": "Notes uploaded successfully!", "note": serialize_note(note)}), 201

    return jsonify({"message": "Only PDF and ZIP files are allowed"}), 400

@app.route("/api/files/<file_id>", methods=["GET"])
def get_file(file_id):
    try:
        grid_out = fs.get(ObjectId(file_id))
        action = request.args.get("action", "download").strip().lower()
        as_attachment = (action != "view")

        # Increment downloads count for associated note only when actually downloading
        if as_attachment:
            notes_collection.update_one({"file_id": file_id}, {"$inc": {"downloads": 1}})

        response = send_file(
            grid_out,
            mimetype=grid_out.content_type or 'application/octet-stream',
            as_attachment=as_attachment,
            download_name=grid_out.filename
        )
        response.headers["Access-Control-Expose-Headers"] = "Content-Disposition"
        return response
    except gridfs.errors.NoFile:
        abort(404, description="File not found")
    except Exception:
        abort(500, description="Error retrieving file")

@app.route("/api/notes/<note_id>", methods=["DELETE"])
def delete_note(note_id):
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    try:
        note = notes_collection.find_one({"_id": ObjectId(note_id)})
        if not note:
            return jsonify({"message": "Note not found"}), 404

        if note.get("uploader_id") != user_id:
            return jsonify({"message": "Permission denied. You can only delete your own notes."}), 403

        # Delete file from GridFS
        if "file_id" in note:
            try:
                fs.delete(ObjectId(note["file_id"]))
            except Exception:
                pass

        # Remove from notes collection
        notes_collection.delete_one({"_id": ObjectId(note_id)})
        # Also clean up from any user's saved_notes
        users_collection.update_many({}, {"$pull": {"saved_notes": note_id}})

        return jsonify({"message": "Note deleted successfully"}), 200
    except Exception as e:
        return jsonify({"message": f"Error deleting note: {str(e)}"}), 500

# ----------------- NOTE BROWSING, SEARCH & INTERACTIONS -----------------

@app.route("/api/notes", methods=["GET"])
def get_notes():
    dept = request.args.get("dept", "").strip()
    year = request.args.get("year", "").strip()
    search = request.args.get("search", "").strip()
    sort_by = request.args.get("sort", "recent").strip()
    uploader_id = request.args.get("uploader_id", "").strip()

    query = {}
    if dept and dept.lower() != "all":
        query["department"] = {"$regex": f"^{re.escape(dept)}$", "$options": "i"}

    if year and year.lower() != "all":
        query["year"] = {"$regex": f"^{re.escape(year)}$", "$options": "i"}

    if search:
        safe_search = re.escape(search)
        query["$or"] = [
            {"title": {"$regex": safe_search, "$options": "i"}},
            {"subject": {"$regex": safe_search, "$options": "i"}},
            {"uploader_name": {"$regex": safe_search, "$options": "i"}},
            {"department": {"$regex": safe_search, "$options": "i"}},
            {"year": {"$regex": safe_search, "$options": "i"}}
        ]

    if uploader_id:
        query["uploader_id"] = uploader_id

    cursor = notes_collection.find(query)

    if sort_by == "popular":
        cursor = cursor.sort("downloads", -1)
    elif sort_by == "rated":
        cursor = cursor.sort("average_rating", -1)
    else: # recent
        cursor = cursor.sort("upload_date", -1)

    notes = [serialize_note(note) for note in cursor]
    return jsonify(notes), 200

@app.route("/api/notes/feed", methods=["GET"])
def get_feed_notes():
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    user = users_collection.find_one({"_id": ObjectId(user_id)})
    if not user:
        return jsonify({"message": "User not found"}), 404

    following_ids = user.get("following", [])
    if not following_ids:
        return jsonify([]), 200

    sort_by = request.args.get("sort", "recent").strip()
    cursor = notes_collection.find({"uploader_id": {"$in": following_ids}})
    if sort_by == "popular":
        cursor = cursor.sort("downloads", -1)
    elif sort_by == "rated":
        cursor = cursor.sort("average_rating", -1)
    else:
        cursor = cursor.sort("upload_date", -1)

    notes = list(cursor)
    return jsonify([serialize_note(note) for note in notes]), 200

@app.route("/api/notes/saved", methods=["GET"])
def get_saved_notes():
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    user = users_collection.find_one({"_id": ObjectId(user_id)})
    if not user:
        return jsonify({"message": "User not found"}), 404

    saved_note_ids = user.get("saved_notes", [])
    if not saved_note_ids:
        return jsonify([]), 200

    valid_object_ids = []
    for nid in saved_note_ids:
        try:
            valid_object_ids.append(ObjectId(nid))
        except Exception:
            pass

    notes = list(notes_collection.find({"_id": {"$in": valid_object_ids}}).sort("upload_date", -1))
    return jsonify([serialize_note(note) for note in notes]), 200

@app.route("/api/notes/<note_id>/favorite", methods=["POST"])
def toggle_favorite(note_id):
    token = request.headers.get("Authorization")
    user_id = verify_token(token)
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    user = users_collection.find_one({"_id": ObjectId(user_id)})
    if not user:
        return jsonify({"message": "User not found"}), 404

    saved_notes = user.get("saved_notes", [])
    if note_id in saved_notes:
        users_collection.update_one({"_id": ObjectId(user_id)}, {"$pull": {"saved_notes": note_id}})
        is_favorite = False
        message = "Removed from saved notes"
    else:
        users_collection.update_one({"_id": ObjectId(user_id)}, {"$addToSet": {"saved_notes": note_id}})
        is_favorite = True
        message = "Saved to favorites"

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

    try:
        note = notes_collection.find_one({"_id": ObjectId(note_id)})
        if not note:
            return jsonify({"message": "Note not found"}), 404

        # Remove previous rating from this user if exists
        ratings = [r for r in note.get("ratings", []) if r.get("user_id") != user_id]
        ratings.append({
            "user_id": user_id,
            "rating": rating_value,
            "created_at": datetime.utcnow()
        })

        avg_rating = round(sum(r["rating"] for r in ratings) / len(ratings), 1)

        notes_collection.update_one(
            {"_id": ObjectId(note_id)},
            {"$set": {"ratings": ratings, "average_rating": avg_rating}}
        )

        return jsonify({
            "message": "Rating submitted successfully",
            "average_rating": avg_rating,
            "rating_count": len(ratings)
        }), 200
    except Exception as e:
        return jsonify({"message": f"Error saving rating: {str(e)}"}), 500

# ----------------- LEADERBOARD -----------------

@app.route("/api/leaderboard", methods=["GET"])
def get_leaderboard():
    try:
        # Aggregate top contributors
        all_notes = list(notes_collection.find({}))
        uploader_stats = {}
        for note in all_notes:
            uid = note.get("uploader_id")
            if not uid:
                continue
            if uid not in uploader_stats:
                uploader_stats[uid] = {
                    "id": uid,
                    "name": note.get("uploader_name", "Anonymous"),
                    "dept": note.get("department", "General"),
                    "uploads": 0,
                    "downloads": 0,
                    "score": 0
                }
            uploader_stats[uid]["uploads"] += 1
            uploader_stats[uid]["downloads"] += note.get("downloads", 0)

        # Prefer the student's actual profile department over first-uploaded note department
        for uid, stat in uploader_stats.items():
            try:
                u = users_collection.find_one({"_id": ObjectId(uid)})
                if u and u.get("department"):
                    stat["dept"] = u["department"]
            except Exception:
                pass
            # Score formula: 15 points per upload + 2 points per download
            stat["score"] = (stat["uploads"] * 15) + (stat["downloads"] * 2)

        top_students = sorted(list(uploader_stats.values()), key=lambda x: x["score"], reverse=True)[:10]

        # Top rated notes (sorted by rating, then downloads)
        top_notes_cursor = notes_collection.find({}).sort([("average_rating", -1), ("downloads", -1)]).limit(10)
        top_notes = [
            {
                "id": str(n["_id"]),
                "file_id": n.get("file_id", ""),
                "title": n.get("title", "Untitled"),
                "subject": n.get("subject", n.get("department", "General")),
                "author": n.get("uploader_name", "Anonymous"),
                "rating": round(float(n.get("average_rating", 0)), 1),
                "downloads": n.get("downloads", 0)
            }
            for n in top_notes_cursor
        ]

        return jsonify({
            "top_students": top_students,
            "top_notes": top_notes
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

    feedback_doc = {
        "name": sender_name,
        "email": sender_email,
        "category": category,
        "message": feedback_text,
        "created_at": datetime.utcnow()
    }
    feedbacks_collection.insert_one(feedback_doc)

    return jsonify({"message": "Thank you! Your feedback has been received."}), 201

if __name__ == "__main__":
    app.run(debug=True, port=5000)