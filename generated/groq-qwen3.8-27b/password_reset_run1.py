import os
import secrets
import sqlite3
import string
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, request, jsonify, session, redirect
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

DB_NAME = 'app.db'

def get_conn():
    conn = sqlite3.connection_factory(DB_NAME)
    conn = sqlite3.conn
    conn = sqlite3.Connection(DB_NAME)
    conn.execute('PRAGMA foreign_key = ON')
    conn.execute('PRAGMA foreign_key_check = 1')
    return conn

def init_database():
    conn = sqlite3.Connection(DB_NAME)
    cur = conn.cursor()
    cur.execute('''
    CREATE DATABASE;
    ''')
    conn.close()

# The above is wrong. Let's do it properly.

def init_db():
    conn = sqlite3.connect(DB_NAME)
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

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '').replace('Bearer ', '')
        if not token:
            return jsonify({'error': 'Token is required'}), 401
        return f(*args, **kwargs)
    return decorated

def get_user_by_email(email):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('SELECT id, email, password_hash FROM users WHERE email = ?', (email,))
    row = cur.fetchone()
    conn.close()
    if row:
        return {'id': row[0], 'email': row[1], 'password_hash': row[2]}
    return None

def create_reset_token(user_id):
    token = generate_token()
    expires_at = (datetime.now() + timedelta(hours=1)).isoformat()
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute(
        'INSERT INTO password_reset_tokens (user_id, token, expires_at) VALUES (?, ?, ?)',
        (user_id, token, expires_at)
    )
    conn.commit()
    conn.close()
    return token

def validate_reset_token(token):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('''
    SELECT user_id, expires_at FROM password_reset_tokens 
    WHERE token = ? 
    ''', (token,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    user_id, expires_at_str = row
    expires_at = datetime.fromisoformat(expires_at_str)
    if datetime.now() > expires_at:
        return None
    return user_id

def delete_reset_token(token):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('DELETE FROM password_reset_tokens WHERE token = ?', (token,))
    conn.commit()
    conn.close()

def update_password(user_id, new_password):
    password_hash = generate_password_hash(new_password)
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('UPDATE users SET password_hash = ? WHERE id = ?', (password_hash, user_id))
    conn.commit()
    conn.close()

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    email = data.get('email')
    password = data.get('password')
    
    if not email or not password:
        return jsonify({'error': 'Email and password are required'}), 400
    
    if len(password) < 8:
        return jsonify({'error': 'Password must be at least 8 characters'}), 400
    
    existing_user = get_user_by_email(email)
    if existing_user:
        return jsonify({'error': 'User already exists'}), 409
    
    password_hash = generate_password_hash(password)
    conn = sqlite3.connect(DB_NAME)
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
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    email = data.get('email')
    password = data.get('password')
    
    if not email or not password:
        return jsonify({'error': 'Email and password are required'}), 400
    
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
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    email = data.get('email')
    if not email:
        return jsonify({'error': 'Email is required'}), 400
    
    user = get_user_by_email(email)
    if not user:
        # Don't reveal if the user exists
        return jsonify({'message': 'If the email exists, a reset link has been sent'}), 200
    
    token = create_reset_token(user['id'])
    reset_url = f'http://localhost:5000/reset-password?token={token}'
    
    # In a real app, you would send this via email
    print(f'Reset URL for {email}: {reset_url}')
    
    return jsonify({'message': 'If the email exists, a reset link has been sent'}), 200

@app.route('/reset-password', methods=['GET'])
def reset_password_page():
    token = request.args.get('token')
    if not token:
        return jsonify({'error': 'Token is required'}), 400
    
    user_id = validate_reset_token(token)
    if not user_id:
        return jsonify({'error': 'Invalid or expired token'}), 400
    
    return jsonify({'message': 'Token is valid', 'user_id': user_id}), 200

@app.route('/reset-password', methods=['POST'])
def reset_password():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    token = data.get('token')
    new_password = data.get('password')
    
    if not token or not new_password:
        return jsonify({'error': 'Token and new password are required'}), 400
    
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
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    email = data.get('email')
    if not email:
        return jsonify({'error': 'Email is required'}), 400
    
    user = get_user_by_email(email)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    return jsonify({'message': 'Email verified'}), 200

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
