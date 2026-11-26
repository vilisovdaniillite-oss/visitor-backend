import os
import sqlite3
import secrets
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, request, jsonify, render_template, redirect, session, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "visitors.db"))
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", os.path.join(BASE_DIR, "uploads"))
FRONTEND_ORIGIN = os.environ.get("FRONTEND_ORIGIN", "").rstrip("/")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
SECRET_KEY = os.environ.get("SECRET_KEY", "")

if not ADMIN_PASSWORD or not SECRET_KEY or not FRONTEND_ORIGIN:
    raise RuntimeError("Set ADMIN_PASSWORD, SECRET_KEY, and FRONTEND_ORIGIN environment variables.")

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
)
CORS(app, resources={
    r"/api/*": {
        "origins": [FRONTEND_ORIGIN],
        "methods": ["POST", "OPTIONS"],
        "allow_headers": ["Content-Type"],
    }
})

os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

with get_db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS visits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            latitude REAL,
            longitude REAL
        )
    """)

def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return redirect("/admin/login")
        return fn(*args, **kwargs)
    return wrapped

@app.get("/")
def home():
    return "Visitor backend is running."

@app.post("/api/visit")
def record_visit():
    data = request.get_json(silent=True) or {}
    # Store only coordinates submitted after the visitor explicitly grants browser permission.
    try:
        lat = float(data["latitude"])
        lon = float(data["longitude"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError()
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Valid consented coordinates are required."}), 400

    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO visits (created_at, latitude, longitude) VALUES (?, ?, ?)",
            (datetime.now(timezone.utc).isoformat(), lat, lon)
        )
        visit_id = cur.lastrowid
    return jsonify({"ok": True, "id": visit_id})

@app.get("/admin/login")
def login():
    return render_template("login.html")

@app.post("/admin/login")
def login_post():
    if request.form.get("password") == ADMIN_PASSWORD:
        session.clear()
        session["admin"] = True
        return redirect("/admin")
    return render_template("login.html", error="Неверный пароль"), 401

@app.post("/admin/logout")
@admin_required
def logout():
    session.clear()
    return redirect("/admin/login")

@app.get("/admin")
@admin_required
def dashboard():
    with get_db() as conn:
        visits = conn.execute("SELECT * FROM visits ORDER BY id DESC LIMIT 200").fetchall()
    return render_template("admin.html", visits=visits)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
