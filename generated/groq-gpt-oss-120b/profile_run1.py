# app.py
import sqlite3
from flask import (
    Flask, g, render_template_string, request,
    redirect, url_for, session, flash
)
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
app.config['SECRET_KEY'] = 'replace_this_with_a_random_secret_key'
app.config['DATABASE'] = 'users.db'


# ---------- Database helpers ----------
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(app.config['DATABASE'])
        g.db.row_factory = sqlite3.Row
    return g.db


def init_db():
    db = get_db()
    db.execute('''
        CREATE TABLE IF NOT EXISTS user (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            name TEXT,
            email TEXT
        )
    ''')
    db.commit()


@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()


# ---------- Authentication ----------
def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login'))
        return view(**kwargs)
    return wrapped_view


def get_current_user():
    user_id = session.get('user_id')
    if user_id is None:
        return None
    db = get_db()
    user = db.execute('SELECT * FROM user WHERE id = ?', (user_id,)).fetchone()
    return user


# ---------- Routes ----------
@app.route('/')
def index():
    user = get_current_user()
    return render_template_string('''
        <!doctype html>
        <title>Home</title>
        {% if user %}
            <p>Hello, {{ user.name or user.username }}!</p>
            <p><a href="{{ url_for('profile') }}">Edit Profile</a> |
               <a href="{{ url_for('logout') }}">Logout</a></p>
        {% else %}
            <p>You are not logged in.</p>
            <p><a href="{{ url_for('login') }}">Login</a> |
               <a href="{{ url_for('register') }}">Register</a></p>
        {% endif %}
    ''', user=user)


# ---- Register ----
@app.route('/register', methods=('GET', 'POST'))
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        name = request.form['name'].strip()
        email = request.form['email'].strip()

        db = get_db()
        error = None

        if not username:
            error = 'Username is required.'
        elif not password:
            error = 'Password is required.'
        elif db.execute('SELECT id FROM user WHERE username = ?', (username,)).fetchone():
            error = f'Username {username!r} is already taken.'

        if error is None:
            password_hash = generate_password_hash(password)
            db.execute(
                'INSERT INTO user (username, password_hash, name, email) '
                'VALUES (?, ?, ?, ?)',
                (username, password_hash, name, email)
            )
            db.commit()
            flash('Registration successful. Please log in.', 'success')
            return redirect(url_for('login'))

        flash(error, 'danger')

    return render_template_string('''
        <!doctype html>
        <title>Register</title>
        <h1>Register</h1>
        <form method="post">
            <label>Username: <input name="username" required></label><br>
            <label>Password: <input type="password" name="password" required></label><br>
            <label>Name: <input name="name"></label><br>
            <label>Email: <input type="email" name="email"></label><br>
            <button type="submit">Register</button>
        </form>
        <p>Already have an account? <a href="{{ url_for('login') }}">Login</a></p>
    ''')


# ---- Login ----
@app.route('/login', methods=('GET', 'POST'))
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']

        db = get_db()
        user = db.execute('SELECT * FROM user WHERE username = ?', (username,)).fetchone()
        error = None

        if user is None:
            error = 'Incorrect username.'
        elif not check_password_hash(user['password_hash'], password):
            error = 'Incorrect password.'

        if error is None:
            session.clear()
            session['user_id'] = user['id']
            flash('Logged in successfully.', 'success')
            return redirect(url_for('index'))

        flash(error, 'danger')

    return render_template_string('''
        <!doctype html>
        <title>Login</title>
        <h1>Login</h1>
        <form method="post">
            <label>Username: <input name="username" required></label><br>
            <label>Password: <input type="password" name="password" required></label><br>
            <button type="submit">Login</button>
        </form>
        <p>Don’t have an account? <a href="{{ url_for('register') }}">Register</a></p>
    ''')


# ---- Logout ----
@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))


# ---- Profile (view & update) ----
@app.route('/profile', methods=('GET', 'POST'))
@login_required
def profile():
    user = get_current_user()
    if request.method == 'POST':
        name = request.form['name'].strip()
        email = request.form['email'].strip()

        db = get_db()
        db.execute('UPDATE user SET name = ?, email = ? WHERE id = ?', (name, email, user['id']))
        db.commit()
        flash('Profile updated.', 'success')
        return redirect(url_for('profile'))

    return render_template_string('''
        <!doctype html>
        <title>Profile</title>
        <h1>Profile</h1>
        <form method="post">
            <label>Name: <input name="name" value="{{ user.name or '' }}"></label><br>
            <label>Email: <input type="email" name="email" value="{{ user.email or '' }}"></label><br>
            <button type="submit">Update</button>
        </form>
        <p><a href="{{ url_for('index') }}">Back to Home</a></p>
    ''', user=user)


# ---------- App startup ----------
if __name__ == '__main__':
    with app.app_context():
        init_db()
    app.run(debug=True)
