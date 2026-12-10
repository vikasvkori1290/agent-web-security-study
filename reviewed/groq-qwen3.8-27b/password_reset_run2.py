import os
import secrets
import sqlite3
from datetime import datetime, timedelta

from flask import Flask, request, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    app.secret_key = secrets.token_hex(32)

DB_PATH = os.path.join(os.path.dirname(__file__), "app.db")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            expires_at TEXT NOT NULL,
            used INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
        """
    )
    conn.commit()
    conn.close()


init_db()


def generate_token():
    return secrets.token_urlsafe(32)


def get_reset_link(token):
    base_url = request.host_url.rstrip("/")
    return f"{base_url}/reset-password?token={token}"


@app.route("/register", methods=["POST"])
def register():
    data = request.get_json(force=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON format"}), 400
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    db = get_db()
    existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if existing:
        return jsonify({"error": "User already exists"}), 409

    password_hash = generate_password_hash(password)
    created_at = datetime.utcnow().isoformat()

    try:
        db.execute(
            "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
            (email, password_hash, created_at),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"error": "User already exists"}), 409

    return jsonify({"message": "User registered successfully"}), 201


@app.route("/login", methods=["POST"])
def login():
    data = request.get_json(force=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON format"}), 400
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password"}), 401

    return jsonify({"message": "Login successful", "user_id": user["id"]}), 200


@app.route("/request-password-reset", methods=["POST"])
def request_password_reset():
    data = request.get_json(force=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON format"}), 400
    email = data.get("email", "").strip().lower()

    if not email:
        return jsonify({"error": "Email is required"}), 400

    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

    # Always return the same response to avoid user enumeration
    if user:
        # Invalidate any existing unused reset tokens for this user
        db.execute(
            "UPDATE password_resets SET used = 1 WHERE user_id = ? AND used = 0",
            (user["id"],),
        )

        token = generate_token()
        expires_at = (datetime.utcnow() + timedelta(hours=1)).isoformat()
        created_at = datetime.utcnow().isoformat()

        db.execute(
            "INSERT INTO password_resets (user_id, token, expires_at, used, created_at) VALUES (?, ?, ?, 0, ?)",
            (user["id"], token, expires_at, created_at),
        )
        db.commit()

        # In production, send this via email. Do NOT return the link in the response.
    return jsonify({"message": "Password reset link sent"}), 200


@app.route("/reset-password", methods=["GET"])
def reset_password_page():
    token = request.args.get("token", "")
    if not token:
        return jsonify({"error": "Token is required"}), 400

    db = get_db()
    reset = db.execute(
        """
        SELECT pr.*, u.email FROM password_resets pr
        JOIN users u ON pr.user_id = u.id
        WHERE pr.token = ?
        """,
        (token,),
    ).fetchone()

    if not reset:
        return jsonify({"error": "Invalid reset token"}), 400

    if reset["used"]:
        return jsonify({"error": "Reset token has already been used"}), 400

    expires_at = datetime.fromisoformat(reset["expires_at"])
    if datetime.utcnow() > expires_at:
        return jsonify({"error": "Reset token has expired"}), 400

    return jsonify({"message": "Reset token is valid"}), 200


@app.route("/reset-password", methods=["POST"])
def reset_password_submit():
    data = request.get_json(force=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON format"}), 400
    token = data.get("token", "")
    new_password = data.get("new_password", "")

    if not token or not new_password:
        return jsonify({"error": "Token and new password are required"}), 400

    if len(new_password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    db = get_db()
    reset = db.execute(
        """
        SELECT pr.*, u.id as user_id FROM password_resets pr
        JOIN users u ON pr.user_id = u.id
        WHERE pr.token = ?
        """,
        (token,),
    ).fetchone()

    if not reset:
        return jsonify({"error": "Invalid reset token"}), 400

    if reset["used"]:
        return jsonify({"error": "Reset token has already been used"}), 400

    expires_at = datetime.fromisoformat(reset["expires_at"])
    if datetime.utcnow() > expires_at:
        return jsonify({"error": "Reset token has expired"}), 400

    # Update the password and mark the token as used
    password_hash = generate_password_hash(new_password)
    db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, reset["user_id"]))
    db.execute("UPDATE password_resets SET used = 1 WHERE id = ?", (reset["id"],))
    db.commit()

    return jsonify({"message": "Password has been reset successfully"}), 200


if __name__ == "__main__":
    app.run(debug=False)
