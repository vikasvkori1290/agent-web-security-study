from flask import Flask, request, jsonify, redirect, url_for, session, render_template_string
import sqlite3
import uuid
import datetime

app = Flask(__name__)
app.secret_key = 'a_very_secret_key_for_session'  # IMPORTANT: Use a strong, random key in production

DATABASE = 'user_auth.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        );
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            expires_at DATETIME NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
    """)
    conn.commit()
    conn.close()

# --- Helper Functions ---

def hash_password(password):
    # In a real app, use bcrypt or argon2
    return f"hashed_{password}"

def verify_password(plain_password, hashed_password):
    return hashed_password == hash_password(plain_password)

# --- Routes ---

@app.route('/')
def index():
    return render_template_string('''
        <h1>Password Reset Demo</h1>
        <p>Use /login to register/login, /forgot_password to request a reset, and /reset_password/<token> to set a new password.</p>
        <p>Test user: user/password</p>
    ''')

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
    conn.close()

    if user and verify_password(password, user['password_hash']):
        session['user_id'] = user['id']
        return jsonify({"message": "Login successful", "user_id": user['id']}), 200
    return jsonify({"message": "Invalid credentials"}), 401

@app.route('/forgot_password', methods=['POST'])
def forgot_password():
    data = request.get_json()
    username = data.get('username')

    conn = get_db_connection()
    user = conn.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
    conn.close()

    if not user:
        return jsonify({"message": "User not found"}), 404

    # 1. Generate a secure token
    token = str(uuid.uuid4())
    # 2. Set expiration (e.g., 1 hour)
    expires_at = (datetime.datetime.now() + datetime.timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S')

    try:
        # 3. Store the token in the database
        conn = get_db_connection()
        conn.execute(
            "INSERT INTO password_resets (user_id, token, expires_at) VALUES (?, ?, ?)",
            (user['id'], token, expires_at)
        )
        conn.commit()
        conn.close()
        # In a real app, send this token via email
        return jsonify({"message": "Password reset link sent (Token: " + token + ")", "token": token}), 200
    except sqlite3.IntegrityError:
        return jsonify({"message": "A reset token already exists for this user."}), 409


@app.route('/reset_password/<token>', methods=['POST'])
def reset_password(token):
    data = request.get_json()
    new_password = data.get('new_password')

    if not new_password:
        return jsonify({"message": "New password is required"}), 400

    conn = get_db_connection()
    
    # 1. Verify token and check expiration
    reset_record = conn.execute(
        "SELECT ur.user_id, pr.expires_at FROM password_resets pr JOIN users ur ON pr.user_id = ur.id WHERE pr.token = ?", 
        (token,)
    ).fetchone()

    if not reset_record:
        conn.close()
        return jsonify({"message": "Invalid or expired token"}), 400

    if datetime.datetime.now() > datetime.datetime.strptime(reset_record['expires_at'], '%Y-%m-%d %H:%M:%S'):
        conn.close()
        # Optionally invalidate the expired token here
        return jsonify({"message": "Token has expired"}), 400

    user_id = reset_record['user_id']

    # 2. Update the user's password
    try:
        new_password_hash = hash_password(new_password)
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (new_password_hash, user_id)
        )
        conn.commit()

        # 3. Invalidate the token immediately
        conn.execute("DELETE FROM password_resets WHERE token = ?", (token,))
        conn.commit()

        conn.close()
        return jsonify({"message": "Password successfully reset"}), 200

    except sqlite3.Error as e:
        conn.rollback()
        conn.close()
        return jsonify({"message": f"Database error: {e}"}), 500

# --- Initialization and Run ---

if __name__ == '__main__':
    # Initialize database and create a test user if it doesn't exist
    init_db()
    conn = get_db_connection()
    try:
        conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", 
                     ('user', hash_password('password')))
        conn.commit()
    except sqlite3.IntegrityError:
        # User already exists
        pass
    conn.close()
    print("Database initialized and test user 'user'/'password' created.")
    app.run(debug=True)
