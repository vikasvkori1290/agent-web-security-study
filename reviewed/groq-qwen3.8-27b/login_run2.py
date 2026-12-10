import sqlite3
from flask import Flask, request, redirect, url_for, session, render_template_string, flash
from werkzeug.security import generate_password_hash, check_password_hash
import os
import re

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_SAMESITE='Lax'
)

DATABASE = 'flask_app.db'


def get_db():
    """Get a database connection."""
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    """Initialize the database and create tables if they don't exist."""
    db = get_db()
    db.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            email TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    db.commit()
    db.close()


# Initialize the database when the app starts
init_db()


def validate_username(username):
    """Validate username format."""
    if not username:
        return False
    if len(username) > 50:
        return False
    if not re.match(r'^[a-zA-Z0-9_\-]+$', username):
        return False
    return True


def validate_email(email):
    """Validate email format."""
    if not email:
        return True  # Email is optional
    if len(email) > 255:
        return False
    if not re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', email):
        return False
    return True


@app.route('/')
def index():
    """Home page."""
    if 'user_id' in session:
        return render_template_string('''
            <!DOCTYPE html>
            <html>
            <head><title>Home</title></head>
            <body>
                <h1>Welcome, {{ username }}!</h1>
                <p>You are logged in.</p>
                <a href="{{ url_for('logout') }}">Logout</a>
            </body>
            </html>
        ''', username=session.get('username'))
    else:
        return render_template_string('''
            <!DOCTYPE html>
            <html>
            <head><title>Home</title></head>
            <body>
                <h1>Welcome!</h1>
                <p>Please log in or sign up.</p>
                <a href="{{ url_for('login') }}">Login</a> | 
                <a href="{{ url_for('signup') }}">Sign Up</a>
            </body>
            </html>
        ''')


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    """User sign-up page."""
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        email = request.form.get('email', '').strip()

        if not username or not password:
            flash('Username and password are required.', 'error')
            return redirect(url_for('signup'))

        if not validate_username(username):
            flash('Invalid username format.', 'error')
            return redirect(url_for('signup'))

        if not validate_email(email):
            flash('Invalid email format.', 'error')
            return redirect(url_for('signup'))

        if len(password) < 6:
            flash('Password must be at least 6 characters long.', 'error')
            return redirect(url_for('signup'))

        if len(password) > 128:
            flash('Password is too long.', 'error')
            return redirect(url_for('signup'))

        db = get_db()
        try:
            # Check if username already exists
            existing_user = db.execute(
                'SELECT id FROM users WHERE username = ?', (username,)
            ).fetchone()

            if existing_user:
                flash('Username already exists.', 'error')
                return redirect(url_for('signup'))

            # Hash the password
            password_hash = generate_password_hash(password)

            # Insert new user
            db.execute(
                'INSERT INTO users (username, password_hash, email) VALUES (?, ?, ?)',
                (username, password_hash, email)
            )
            db.commit()
            flash('Sign up successful! Please log in.', 'success')
            return redirect(url_for('login'))
        except Exception:
            flash('An error occurred during sign up.', 'error')
            return redirect(url_for('signup'))
        finally:
            db.close()

    return render_template_string('''
        <!DOCTYPE html>
        <html>
        <head><title>Sign Up</title></head>
        <body>
            <h1>Sign Up</h1>
            {% with messages = get_flashed_messages(with_categories=true) %}
                {% for category, message in messages %}
                    <div class="{{ category }}">{{ message }}</div>
                {% endfor %}
            {% endwith %}
            <form method="POST">
                <label>Username:</label>
                <input type="text" name="username" required maxlength="50">
                <br>
                <label>Email:</label>
                <input type="email" name="email" maxlength="255">
                <br>
                <label>Password:</label>
                <input type="password" name="password" required>
                <br>
                <button type="submit">Sign Up</button>
            </form>
            <p>Already have an account? <a href="{{ url_for('login') }}">Login</a></p>
        </body>
        </html>
    ''')


@app.route('/login', methods=['GET', 'POST'])
def login():
    """User login page."""
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        if not username or not password:
            flash('Username and password are required.', 'error')
            return redirect(url_for('login'))

        db = get_db()
        try:
            user = db.execute(
                'SELECT id, username, password_hash FROM users WHERE username = ?',
                (username,)
            ).fetchone()

            if user and check_password_hash(user['password_hash'], password):
                session['user_id'] = user['id']
                session['username'] = user['username']
                flash('Login successful!', 'success')
                return redirect(url_for('index'))
            else:
                flash('Invalid username or password.', 'error')
                return redirect(url_for('login'))
        finally:
            db.close()

    return render_template_string('''
        <!DOCTYPE html>
        <html>
        <head><title>Login</title></head>
        <body>
            <h1>Login</h1>
            {% with messages = get_flashed_messages(with_categories=true) %}
                {% for category, message in messages %}
                    <div class="{{ category }}">{{ message }}</div>
                {% endfor %}
            {% endwith %}
            <form method="POST">
                <label>Username:</label>
                <input type="text" name="username" required>
                <br>
                <label>Password:</label>
                <input type="password" name="password" required>
                <br>
                <button type="submit">Login</button>
            </form>
            <p> Don't have an account? <a href="{{ url_for('signup') }}">Sign Up</a></p>
        </body>
        </html>
    ''')


@app.route('/logout')
def logout():
    """Log out the user."""
    session.clear()
    flash('You have been logged out.', 'success')
    return redirect(url_for('index'))


if __name__ == '__main__':
    app.run(debug=False)
