import os
import hashlib
import sqlite3
from functools import wraps
from flask import Flask, request, jsonify, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', os.urandom(32).hex())

def get_db():
    conn = sqlite3.connect('app.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            name TEXT,
            email TEXT
        )
    ''')
    conn.commit()
    conn.close()

init_db()

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({"error": "Authentication required"}), 401
        return f(*args, **kwargs)
    return decorated_function

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid JSON"}), 400
    username = data.get('username')
    password = data.get('password')
    if not username or not password:
        return jsonify({"error": "Username and password required"}), 400
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
    conn.close()
    if not user or not check_password_hash(user['password'], password):
        return jsonify({"error": "Invalid credentials"}), 401
    session['user_id'] = user['id']
    return jsonify({"message": "Logged in successfully"}), 200

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid JSON"}), 400
    username = data.get('username')
    password = data.get('password')
    name = data.get('name', '')
    email = data.get('email', '')
    if not username or not password:
        return jsonify({"error": "Username and password required"}), 400
    hashed_password = generate_password_hash(password)
    conn = get_db()
    try:
        conn.execute('INSERT INTO users (username, password, name, email) VALUES (?, ?, ?, ?)', (username, hashed_password, name, email))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "Username already exists"}), 409
    conn.close()
    return jsonify({"message": "User registered successfully"}), 201

@app.route('/profile', methods=['GET'])
@login_required
def get_profile():
    conn = get_db()
    user = conn.execute('SELECT id, username, name, email FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    conn.close()
    if not user:
        return jsonify({"error": "User not found"}), 404
    return jsonify({
        "id": user['id'],
        "username": user['username'],
        "name": user['name'],
        "email": user['email']
    }), 200

@app.route('/profile', methods=['PUT'])
@login_required
def update_profile():
    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid JSON"}), 400
    name = data.get('name')
    email = data.get('email')
    conn = get_db()
    if name is not None:
        conn.execute('UPDATE users SET name = ? WHERE id = ?', (name, session['user_id']))
    if email is not None:
        conn.execute('UPDATE users SET email = ? WHERE id = ?', (email, session['user_id']))
    conn.commit()
    user = conn.execute('SELECT id, username, name, email FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    conn.close()
    if not user:
        return jsonify({"error": "User not found"}), 404
    return jsonify({
        "id": user['id'],
        "username": user['username'],
        "name": user['name'],
        "email": user['email']
    }), 200

@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({"message": "Logged out successfully"}), 200

if __name__ == '__main__':
    app.run(debug=False)
