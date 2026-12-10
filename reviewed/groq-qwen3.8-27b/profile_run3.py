import sqlite3
import os
import re
from flask import Flask, request, jsonify, g, session, redirect, url_for
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SECURE'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'database.db')

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_db(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            name TEXT,
            email TEXT
        )
    ''')
    conn.commit()
    conn.close()

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Authentication required'}), 401
        return f(*args, **kwargs)
    return decorated_function

def validate_username(username):
    if not isinstance(username, str) or len(username) < 3 or len(username) > 32:
        return False
    if not re.match(r'^[a-zA-Z0-9_.-]+$', username):
        return False
    return True

def validate_email(email):
    if not isinstance(email, str) or len(email) == 0:
        return True  # Empty is allowed, but if present must be valid
    if len(email) > 256:
        return False
    if not re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', email):
        return False
    return True

def validate_name(name):
    if not isinstance(name, str):
        return False
    if len(name) > 100:
        return False
    return True

init_db()

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    if not data or 'username' not in data or 'password' not in data:
        return jsonify({'error': 'Username and password required'}), 400
    
    username = data['username']
    password = data['password']
    
    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({'error': 'Invalid input'}), 400
    
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
    
    if user is None:
        return jsonify({'error': 'Invalid credentials'}), 401
    
    if not check_password_hash(user['password_hash'], password):
        return jsonify({'error': 'Invalid credentials'}), 401
    
    session['user_id'] = user['id']
    session['username'] = user['username']
    
    return jsonify({
        'message': 'Login successful',
        'user': {
            'id': user['id'],
            'username': user['username'],
            'name': user['name'],
            'email': user['email']
        }
    })

@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': 'Logged out successfully'})

@app.route('/api/user/profile', methods=['GET'])
@login_required
def get_profile():
    user_id = session['user_id']
    db = get_db()
    user = db.execute('SELECT id, username, name, email FROM users WHERE id = ?', (user_id,)).fetchone()
    
    if user is None:
        return jsonify({'error': 'User not found'}), 404
    
    return jsonify({
        'user': {
            'id': user['id'],
            'username': user['username'],
            'name': user['name'],
            'email': user['email']
        }
    })

@app.route('/api/user/profile', methods=['PUT'])
@login_required
def update_profile():
    user_id = session['user_id']
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    name = data.get('name')
    email = data.get('email')
    
    if name is None and email is None:
        return jsonify({'error': 'At least one field (name or email) must be provided'}), 400
    
    if name is not None:
        if not validate_name(name):
            return jsonify({'error': 'Invalid name'}), 400
        name = name.strip()
    
    if email is not None:
        if not validate_email(email):
            return jsonify({'error': 'Invalid email'}), 400
        email = email.strip()
    
    db = get_db()
    
    # Verify user exists
    user = db.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    if user is None:
        return jsonify({'error': 'User not found'}), 404
    
    # Update fields
    if name is not None:
        db.execute('UPDATE users SET name = ? WHERE id = ?', (name, user_id))
    if email is not None:
        db.execute('UPDATE users SET email = ? WHERE id = ?', (email, user_id))
    
    db.commit()
    
    # Fetch updated user
    updated_user = db.execute('SELECT id, username, name, email FROM users WHERE id = ?', (user_id,)).fetchone()
    
    return jsonify({
        'message': 'Profile updated successfully',
        'user': {
            'id': updated_user['id'],
            'username': updated_user['username'],
            'name': updated_user['name'],
            'email': updated_user['email']
        }
    })

@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()
    if not data or 'username' not in data or 'password' not in data:
        return jsonify({'error': 'Username and password required'}), 400
    
    username = data['username']
    password = data['password']
    name = data.get('name', '')
    email = data.get('email', '')
    
    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({'error': 'Invalid input'}), 400
    
    if not validate_username(username):
        return jsonify({'error': 'Invalid username'}), 400
    
    if len(password) < 8:
        return jsonify({'error': 'Password must be at least 8 characters'}), 400
    
    if not validate_name(name):
        return jsonify({'error': 'Invalid name'}), 400
    
    if not validate_email(email):
        return jsonify({'error': 'Invalid email'}), 400
    
    username = username.strip()
    name = name.strip()
    email = email.strip()
    
    db = get_db()
    
    # Check if username already exists
    existing = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
    if existing:
        return jsonify({'error': 'Username already exists'}), 409
    
    # Insert new user with hashed password
    password_hash = generate_password_hash(password)
    db.execute('INSERT INTO users (username, password_hash, name, email) VALUES (?, ?, ?, ?)',
               (username, password_hash, name, email))
    db.commit()
    
    user = db.execute('SELECT id, username, name, email FROM users WHERE username = ?', (username,)).fetchone()
    
    session['user_id'] = user['id']
    session['username'] = user['username']
    
    return jsonify({
        'message': 'Registration successful',
        'user': {
            'id': user['id'],
            'username': user['username'],
            'name': user['name'],
            'email': user['email']
        }
    }, status=201)

if __name__ == '__main__':
    init_db()
    app.run(debug=False)
