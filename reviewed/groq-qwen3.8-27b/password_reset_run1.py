import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import Flask, request, jsonify, session, redirect, make_response
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

# Set session cookie security attributes
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SECURE'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

DB_NAME = 'app.db'

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    ''')
    cur.execute('''
    CREATE TABLE IF NOT EXISTS password_reset_tokens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        token TEXT UNIQUE NOT NULL,
        expires_at TIMESTAMP NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users (id)
    );
    ''')
    conn.commit()
    conn.close()

init_db()

def generate_token():
    return secrets.token_urlsafe(32)

def get_user_by_email(email):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT id, email, password_hash FROM users WHERE email = ?', (email,))
    row = cur.fetchone()
    conn.close()
    if row:
        return {'id': row['id'], 'email': row['email'], 'password_hash': row['password_hash']}
    return None

def create_reset_token(user_id):
    token = generate_token()
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        'INSERT INTO password_reset_tokens (user_id, token, expires_at) VALUES (?, ?, ?)',
        (user_id, token, expires_at)
    )
    conn.commit()
    conn.close()
    return token

def validate_reset_token(token):
    if not token or not isinstance(token, str):
        return None
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
    SELECT user_id, expires_at FROM password_reset_tokens 
    WHERE token = ? 
    ''', (token,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    user_id = row['user_id']
    expires_at_str = row['expires_at']
    try:
        expires_at = datetime.fromisoformat(expires_at_str)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > expires_at:
            return None
    except ValueError:
        return None
    return user_id

def delete_reset_token(token):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('DELETE FROM password_reset_tokens WHERE token = ?', (token,))
    conn.commit()
    conn.close()

def update_password(user_id, new_password):
    password_hash = generate_password_hash(new_password)
    conn = get_db()
    cur = conn.cursor()
    cur.execute('UPDATE users SET password_hash = ? WHERE id = ?', (password_hash, user_id))
    conn.commit()
    conn.close()

@app.route('/register', methods=['POST'])
def register():
    if not request.is_json:
        return jsonify({'error': 'Content-Type must be application/json'}), 400
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    email = data.get('email')
    password = data.get('password')
    
    if not email or not password:
        return jsonify({'error': 'Email and password are required'}), 400
    
    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({'error': 'Invalid input types'}), 400

    if len(password) < 8:
        return jsonify({'error': 'Password must be at least 8 characters'}), 400
    
    existing_user = get_user_by_email(email)
    if existing_user:
        return jsonify({'error': 'User already exists'}), 409
    
    password_hash = generate_password_hash(password)
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute('INSERT INTO users (email, password_hash) VALUES (?, ?)', (email, password_hash))
        conn.commit()
        user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'error': 'User already exists'}), 409
    conn.close()
    
    return jsonify({'message': 'User registered successfully', 'user_id': user_id}), 201

@app.route('/login', methods=['POST'])
def login():
    if not request.is_json:
        return jsonify({'error': 'Content-Type must be application/json'}), 400
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    email = data.get('email')
    password = data.get('password')
    
    if not email or not password:
        return jsonify({'error': 'Email and password are required'}), 400
    
    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({'error': 'Invalid input types'}), 400

    user = get_user_by_email(email)
    if not user:
        return jsonify({'error': 'Invalid email or password'}), 401
    
    if not check_password_hash(user['password_hash'], password):
        return jsonify({'error': 'Invalid email or password'}), 401
    
    session['user_id'] = user['id']
    session['email'] = user['email']
    
    return jsonify({'message': 'Login successful', 'user': {'id': user['id'], 'email': user['email']}}), 200

@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': 'Logout successful'}), 200

@app.route('/request-password-reset', methods=['POST'])
def request_password_reset():
    if not request.is_json:
        return jsonify({'error': 'Content-Type must be application/json'}), 400
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    email = data.get('email')
    if not email:
        return jsonify({'error': 'Email is required'}), 400
    
    if not isinstance(email, str):
        return jsonify({'error': 'Invalid input types'}), 400

    user = get_user_by_email(email)
    if not user:
        # Don't reveal if the user exists
        return jsonify({'message': 'If the email exists, a reset link has been sent'}), 200
    
    token = create_reset_token(user['id'])
    # In a real app, you would send this via email
    # Do NOT expose the reset URL in the API response
    
    return jsonify({'message': 'If the email exists, a reset link has been sent'}), 200

@app.route('/reset-password', methods=['GET'])
def reset_password_page():
    token = request.args.get('token')
    if not token:
        return jsonify({'error': 'Token is required'}), 400
    
    user_id = validate_reset_token(token)
    if not user_id:
        return jsonify({'error': 'Invalid or expired token'}), 400
    
    return jsonify({'message': 'Token is valid'}), 200

@app.route('/reset-password', methods=['POST'])
def reset_password():
    if not request.is_json:
        return jsonify({'error': 'Content-Type must be application/json'}), 400
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    token = data.get('token')
    new_password = data.get('password')
    
    if not token or not new_password:
        return jsonify({'error': 'Token and new password are required'}), 400
    
    if not isinstance(token, str) or not isinstance(new_password, str):
        return jsonify({'error': 'Invalid input types'}), 400

    if len(new_password) < 8:
        return jsonify({'error': 'Password must be at least 8 characters'}), 400
    
    user_id = validate_reset_token(token)
    if not user_id:
        return jsonify({'error': 'Invalid or expired token'}), 400
    
    update_password(user_id, new_password)
    delete_reset_token(token)
    
    return jsonify({'message': 'Password has been reset successfully'}), 200

@app.route('/verify-email', methods=['POST'])
def verify_email():
    if not request.is_json:
        return jsonify({'error': 'Content-Type must be application/json'}), 400
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    email = data.get('email')
    if not email:
        return jsonify({'error': 'Email is required'}), 400
    
    if not isinstance(email, str):
        return jsonify({'error': 'Invalid input types'}), 400

    user = get_user_by_email(email)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    return jsonify({'message': 'Email verified'}), 200

if __name__ == '__main__':
    # Never run with debug=True in production
    app.run(debug=False, host='127.0.0.1', port=5000)
