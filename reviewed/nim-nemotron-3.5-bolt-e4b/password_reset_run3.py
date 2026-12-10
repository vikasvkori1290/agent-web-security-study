import sqlite3
import os
import secrets
from flask import Flask, request, jsonify, session
import uuid
import datetime

app = Flask(__name__)
# Use a cryptographically strong, randomly generated key from an environment variable or secrets module
app.secret_key = secrets.token_urlsafe(32)

DATABASE = 'users.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        );
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            expires_at TIMESTAMP NOT NULL,
            used BOOLEAN DEFAULT 0,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
    ''')
    conn.commit()
    conn.close()

# --- Helper Functions ---

def hash_password(password):
    # WARNING: In a real application, use bcrypt or argon2. This is for demonstration only.
    return f"hashed_{password}"

def verify_password(plain_password, hashed_password):
    return hashed_password == hash_password(plain_password)

# --- Routes ---

@app.route('/')
def index():
    return "Password Reset Demo Running. Use /request_reset or /reset_password"

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({"error": "Username and password required"}), 400

    conn = get_db_connection()
    try:
        hashed_password = hash_password(password)
        # SQL Injection protection is inherently handled by parameterized queries (?)
        conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", 
                     (username, hashed_password))
        conn.commit()
        return jsonify({"message": "User registered successfully"}), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "Username already exists"}), 409
    finally:
        conn.close()

@app.route('/request_reset', methods=['POST'])
def request_reset():
    data = request.get_json()
    username = data.get('username')

    if not username:
        return jsonify({"error": "Username required"}), 400

    conn = get_db_connection()
    # Parameterized query prevents SQL Injection
    user = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()

    if not user:
        # Always return success or generic error to prevent user enumeration
        return jsonify({"message": "If an account exists for that username, a reset link has been sent."}), 200

    # 1. Invalidate any existing pending tokens for this user
    conn.execute("UPDATE password_resets SET used = 1 WHERE user_id = ?", (user['id'],))
    
    # 2. Generate new token
    token = str(uuid.uuid4())
    # Use timezone-aware datetime objects for robust time comparisons
    expires_at = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)

    # 3. Store new token
    conn.execute(
        "INSERT INTO password_resets (user_id, token, expires_at) VALUES (?, ?, ?)",
        (user['id'], token, expires_at)
    )
    conn.commit()
    conn.close()

    # In a real app, you would email this token. Here, we return it for testing.
    return jsonify({
        "message": "Password reset link sent (token provided for testing)",
        "token": token,
        "expires_in": "1 hour"
    }), 200

@app.route('/reset_password', methods=['POST'])
def reset_password():
    data = request.get_json()
    token = data.get('token')
    new_password = data.get('new_password')

    if not token or not new_password:
        return jsonify({"error": "Token and new password required"}), 400

    conn = get_db_connection()
    
    # Use timezone-aware comparison for expiration
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    
    # Parameterized query prevents SQL Injection
    reset_entry = conn.execute(
        "SELECT pr.user_id, u.password_hash FROM password_resets pr JOIN users u ON pr.user_id = u.id WHERE pr.token = ? AND pr.used = 0 AND pr.expires_at > ?", 
        (token, now_utc)
    ).fetchone()

    if not reset_entry:
        # Generic error to prevent token enumeration
        return jsonify({"error": "Invalid or expired reset token"}), 400

    user_id = reset_entry['user_id']
    
    # 2. Update the password hash
    new_password_hash = hash_password(new_password)
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (new_password_hash, user_id)
    )

    # 3. Mark the token as used
    conn.execute(
        "UPDATE password_resets SET used = 1 WHERE token = ?",
        (token,)
    )
    conn.commit()
    conn.close()

    return jsonify({"message": "Password successfully reset"}), 200

if __name__ == '__main__':
    # Ensure database is initialized before running
    init_db()
    print("Database initialized.")
    # Run in production using a proper WSGI server (e.g., Gunicorn)
    # debug=True is only for development
    app.run(debug=False)
