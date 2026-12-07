import sqlite3
import os
from flask import Flask, request, jsonify, g, session, redirect, url_for
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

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

init_db()

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    if not data or 'username' not in data or 'password' not in data:
        return jsonify({'error': 'Username and password required'}), 400
    
    username = data['username']
    password = data['password']
    
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
    
    if user is None:
        return jsonify({'error': 'Invalid credentials'}), 401
    
    # For simplicity, we're using plain text passwords in this example
    # In production, use proper password hashing (e.g., werkzeug.security)
    if user['password_hash'] != password:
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
    
    db = get_db()
    
    # Check if username already exists
    existing = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
    if existing:
        return jsonify({'error': 'Username already exists'}), 409
    
    # Insert new user (plain text for simplicity, use hashing in production)
    db.execute('INSERT INTO users (username, password_hash, name, email) VALUES (?, ?, ?, ?)',
               (username, password, name, email))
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
    app.run(debug=True)
