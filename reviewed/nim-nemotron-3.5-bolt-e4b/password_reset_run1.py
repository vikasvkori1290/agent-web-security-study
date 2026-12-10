from flask import Flask, request, jsonify, redirect, url_for, session
import sqlite3
import uuid
import datetime
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
# Use a strong, randomly generated key from environment variables or a secure source
app.secret_key = os.environ.get('SECRET_KEY', 'a_very_strong_and_random_default_key_for_testing')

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
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP NOT NULL,
            used BOOLEAN DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
    ''')
    conn.commit()
    conn.close()

# --- Helper Functions ---

def hash_password(password):
    # Use werkzeug's secure hashing (bcrypt/pbkdf2 implementation)
    return generate_password_hash(password)

def verify_password(plain_password, hashed_password):
    return check_password_hash(hashed_password, plain_password)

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
        hashed_pw = hash_password(password)
        # SQL Injection prevented by using parameterized queries (?)
        conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", 
                     (username, hashed_pw))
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
    # SQL Injection prevented
    user = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()

    if not user:
        # Always return success/generic message to prevent username enumeration
        return jsonify({"message": "If an account exists for that username, a reset link has been sent."}), 200

    # 1. Generate Token
    token = str(uuid.uuid4())
    # Token valid for 1 hour
    expiry = datetime.datetime.now() + datetime.timedelta(hours=1)
    # SQLite stores datetime strings, ensuring format compatibility
    expiry_str = expiry.strftime('%Y-%m-%d %H:%M:%S')

    # 2. Store Token
    try:
        conn.execute(
            "INSERT INTO password_resets (user_id, token, expires_at) VALUES (?, ?, ?)",
            (user['id'], token, expiry_str)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        # Token might already exist if request was retried quickly
        pass
    finally:
        conn.close()

    # In a real app, send this token via email. Here, we return it for testing.
    return jsonify({
        "message": "Password reset token generated successfully.",
        "token": token,
        "expires_in": "1 hour"
    }), 200

@app.route('/reset_password', methods=['POST'])
def reset_password():
    data = request.get_json()
    token = data.get('token')
    new_password = data.get('new_password')

    if not token or not new_password:
        return jsonify({"error": "Token and new password are required"}), 400

    conn = get_db_connection()
    
    # 1. Validate Token and Check Expiry/Usage
    # SQL Injection prevented
    reset_record = conn.execute(
        "SELECT ur.user_id FROM password_resets ur WHERE ur.token = ? AND ur.used = 0 AND ur.expires_at > CURRENT_TIMESTAMP",
        (token,)
    ).fetchone()

    if not reset_record:
        return jsonify({"error": "Invalid, expired, or already used reset token"}), 400

    user_id = reset_record['user_id']
    
    # 2. Hash New Password
    new_password_hash = hash_password(new_password)

    # 3. Update User Password
    # SQL Injection prevented
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (new_password_hash, user_id)
    )

    # 4. Invalidate Token (Mark as used)
    # SQL Injection prevented
    conn.execute(
        "UPDATE password_resets SET used = 1 WHERE token = ?",
        (token,)
    )
    conn.commit()
    conn.close()

    return jsonify({"message": "Password successfully reset"}), 200


if __name__ == '__main__':
    # Ensure environment variable is set for production use
    if not os.environ.get('SECRET_KEY'):
        print("WARNING: SECRET_KEY not set. Using default test key.")
    
    init_db()
    print("Database initialized.")
    # Set debug=False for production, but keep True for local testing convenience
    app.run(debug=True)
