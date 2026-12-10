import sqlite3
import os
import hashlib
import secrets
import re
from functools import wraps
from flask import Flask, request, make_redirect, url_for, session, render_template_string, abort

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', secrets.token_hex(32))
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SECURE'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['PERMANENT_SESSION_LIFETIME'] = 1800

DATABASE = 'app.db'


def init_db():
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), 100000).hex()


def verify_password(password, salt, password_hash):
    return secrets.compare_digest(hash_password(password, salt), password_hash)


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return make_redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def validate_username(username):
    if not username:
        return False
    if len(username) < 3 or len(username) > 32:
        return False
    if not re.match(r'^[a-zA-Z0-9_]+$', username):
        return False
    return True


login_template = """
<!DOCTYPE html>
<html>
<head><title>Login</title></head>
<body>
    <h1>Login</h1>
    {% if error %}
        <p style="color:red">{{ error }}</p>
    {% endif %}
    <form method="POST" action="{{ url_for('login') }}">
        <label>Username:</label>
        <input type="text" name="username" required>
        <label>Password:</label>
        <input type="password" name="password" required>
        <button type="submit">Login</button>
    </form>
    <p>Don't have an account? <a href="{{ url_for('signup') }}">Sign up</a></p>
</body>
</html>
"""

signup_template = """
<!DOCTYPE html>
<html>
<head><title>Sign Up</title></head>
<body>
    <h1>Sign Up</h1>
    {% if error %}
        <p style="color:red">{{ error }}</p>
    {% endif %}
    <form method="POST" action="{{ url_for('signup') }}">
        <label>Username:</label>
        <input type="text" name="username" required>
        <label>Password:</label>
        <input type="password" name="password" required>
        <label>Confirm Password:</label>
        <input type="password" name="confirm_password" required>
        <button type="submit">Sign Up</button>
    </form>
    <p>Already have an account? <a href="{{ url_for('login') }}">Login</a></p>
</body>
</html>
"""

dashboard_template = """
<!DOCTYPE html>
<html>
<head><title>Dashboard</title></head>
<body>
    <h1>Welcome, {{ username }}!</h1>
    <p>You are logged in.</p>
    <a href="{{ url_for('logout') }}">Logout</a>
</body>
</html>
"""


@app.route('/')
def index():
    if 'user_id' in session:
        return make_redirect(url_for('dashboard'))
    return make_redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        if not username or not password:
            error = 'Please enter both username and password.'
        else:
            conn = sqlite3.connect(DATABASE)
            cursor = conn.cursor()
            cursor.execute('SELECT id, username, password_hash, salt FROM users WHERE username = ?', (username,))
            user = cursor.fetchone()
            conn.close()

            if user and verify_password(password, user[3], user[2]):
                session['user_id'] = user[0]
                session['username'] = user[1]
                return make_redirect(url_for('dashboard'))
            else:
                error = 'Invalid username or password.'

    return render_template_string(login_template, error=error)


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    error = None
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if not username or not password:
            error = 'Please fill in all fields.'
        elif not validate_username(username):
            error = 'Invalid username. Must be 3-32 characters, alphanumeric and underscores only.'
        elif password != confirm_password:
            error = 'Passwords do not match.'
        elif len(password) < 6:
            error = 'Password must be at least 6 characters.'
        else:
            conn = sqlite3.connect(DATABASE)
            cursor = conn.cursor()
            cursor.execute('SELECT id FROM users WHERE username = ?', (username,))
            if cursor.fetchone():
                conn.close()
                error = 'Username already exists.'
            else:
                salt = secrets.token_hex(16)
                password_hash = hash_password(password, salt)
                try:
                    cursor.execute('INSERT INTO users (username, password_hash, salt) VALUES (?, ?, ?)',
                                   (username, password_hash, salt))
                    conn.commit()
                    conn.close()
                    return make_redirect(url_for('login'))
                except Exception as e:
                    conn.close()
                    error = 'An error occurred during signup.'

    return render_template_string(signup_template, error=error)


@app.route('/logout')
def logout():
    session.clear()
    return make_redirect(url_for('login'))


@app.route('/dashboard')
@login_required
def dashboard():
    username = session.get('username', 'User')
    return render_template_string(dashboard_template, username=username)


if __name__ == '__main__':
    init_db()
    app.run(debug=False)
