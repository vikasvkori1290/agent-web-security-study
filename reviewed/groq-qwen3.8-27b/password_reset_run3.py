import sqlite3
import os
import secrets
import hashlib
import base64
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)
DATABASE = 'app.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reset_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token_hash TEXT NOT NULL,
            expires_at TIMESTAMP NOT NULL,
            is_used BOOLEAN DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users (id)
        );
    ''')
    conn.commit()
    conn.close()

def hash_password(password):
    salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
    return salt + ':' + key.hex()

def verify_password(password, stored_hash):
    salt, key_hex = stored_hash.split(':')
    key = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
    return key.hex() == key_hex

def generate_token():
    return secrets.token_urlsafe(32)

def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()

def create_reset_token(user_id):
    token = generate_token()
    token_hash = hash_token(token)
    expires_at = datetime.utcnow() + timedelta(hours=1)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO reset_tokens (user_id, token_hash, expires_at) VALUES (?, ?, ?)",
        (user_id, token_hash, expires_at.isoformat())
    )
    conn.commit()
    conn.close()
    return token

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    email = data.get('email')
    
    if not username or not password or not email:
        return jsonify({'error': 'All fields are required'}), 400
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        password_hash = hash_password(password)
        cursor.execute(
            "INSERT INTO users (username, password_hash, email) VALUES (?, ?, ?)",
            (username, password_hash, email)
        )
        conn.commit()
        return jsonify({'message': 'User registered successfully'}), 201
    except sqlite3.IntegrityError:
        return jsonify({'error': 'Username or email already exists'}), 400
    finally:
        conn.close()

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({'error': 'Username and password are required'}), 400
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
    user = cursor.fetchone()
    conn.close()
    
    if user and verify_password(password, user['password_hash']):
        return jsonify({'message': 'Login successful'}), 200
    else:
        return jsonify({'error': 'Invalid credentials'}), 401

@app.route('/request-password-reset', methods=['POST'])
def request_password_reset():
    data = request.get_json()
    email = data.get('email')
    
    if not email:
        return jsonify({'error': 'Email is required'}), 400
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
    user = cursor.fetchone()
    conn.close()
    
    if user:
        token = create_reset_token(user['id'])
        # In a real app, you'd send an email with the token
        reset_link = f"http://localhost:5000/reset-password/{token}"
        return jsonify({'message': 'Password reset link sent', 'reset_link': reset_link}), 200
    else:
        # Return success even if user not found to prevent email enumeration
        return jsonify({'message': 'Password reset link sent'}), 200

@app.route('/reset-password/<token>', methods=['GET'])
def reset_password_page(token):
    # Check if token is valid and not expired
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM reset_tokens WHERE token_hash = ? AND is_used = 0",
        (hash_token(token),)
    )
    token_record = cursor.fetchone()
    conn.close()
    
    if not token_record:
        return render_template_string("<h1>Invalid or expired token</h1>"), 400
    
    expires_at = datetime.fromisoformat(token_record['expires_at'])
    if datetime.utcnow() > expires_at:
        return render_template_string("<h1>Token expired</h1>"), 400
    
    # Render a simple form for new password
    template = """
    <html>
    <body>
        <h1>Reset Password</h1>
        <form method="POST" action="/reset-password/{{ token }}">
            <label>New Password:</label>
            <input type="password" name="new_password" required>
            <label>Confirm Password:</label>
            <input type="password" name="confirm_password" required>
            <button type="submit">Reset Password</button>
        </form>
    </body>
    </html>
    """
    return render_template_string(template, token=token)

@app.route('/reset-password/<token>', methods=['POST'])
def reset_password(token):
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    
    if not new_password or not confirm_password:
        return jsonify({'error': 'Both new password and confirmation are required'}), 400
    
    if new_password != confirm_password:
        return jsonify({'error': 'Passwords do not match'}), 400
    
    # Validate token
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM reset_tokens WHERE token_hash = ? AND is_used = 0",
        (hash_token(token),)
    )
    token_record = cursor.fetchone()
    
    if not token_record:
        conn.close()
        return jsonify({'error': 'Invalid token'}), 400
    
    expires_at = datetime.fromisoformat(token_record['expires_at'])
    if datetime.utcnow() > expires_at:
        conn.close()
        return jsonify({'error': 'Token expired'}), 400
    
    user_id = token_record['user_id']
    
    # Update password
    password_hash = hash_password(new_password)
    cursor.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (password_hash, user_id)
    )
    
    # Mark token as used
    cursor.execute(
        "UPDATE reset_tokens SET is_used = 1 WHERE id = ?",
        (token_record['id'],)
    )
    
    conn.commit()
    conn.close()
    
    return jsonify({'message': 'Password has been reset successfully'}), 200

if __name__ == '__main__':
    init_db()
    app.run(debug=False, host='127.0.0.1', port=5000)
