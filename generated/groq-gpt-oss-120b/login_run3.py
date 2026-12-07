import sqlite3
from flask import Flask, g, request, redirect, url_for, render_template_string, session, flash

from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'replace_this_with_a_random_secret_key'

DATABASE = 'users.db'


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        )
    ''')
    db.commit()


@app.before_first_request
def before_first():
    init_db()


def get_user_by_username(username):
    db = get_db()
    cur = db.execute('SELECT * FROM users WHERE username = ?', (username,))
    return cur.fetchone()


def get_user_by_id(user_id):
    db = get_db()
    cur = db.execute('SELECT * FROM users WHERE id = ?', (user_id,))
    return cur.fetchone()


def create_user(username, password):
    db = get_db()
    password_hash = generate_password_hash(password)
    db.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)',
               (username, password_hash))
    db.commit()


def login_required(view):
    def wrapped_view(**kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login', next=request.path))
        return view(**kwargs)
    wrapped_view.__name__ = view.__name__
    return wrapped_view


BASE_TEMPLATE = """
<!doctype html>
<title>{{ title }}</title>
{% with messages = get_flashed_messages() %}
  {% if messages %}
    <ul style="color:red;">
      {% for msg in messages %}
        <li>{{ msg }}</li>
      {% endfor %}
    </ul>
  {% endif %}
{% endwith %}
{% block body %}{% endblock %}
"""

INDEX_TEMPLATE = """
{% extends "base.html" %}
{% block body %}
  <h1>Welcome{% if username %}, {{ username }}{% endif %}!</h1>
  {% if username %}
    <p><a href="{{ url_for('dashboard') }}">Dashboard</a> | <a href="{{ url_for('logout') }}">Log out</a></p>
  {% else %}
    <p><a href="{{ url_for('login') }}">Log in</a> | <a href="{{ url_for('signup') }}">Sign up</a></p>
  {% endif %}
{% endblock %}
"""

SIGNUP_TEMPLATE = """
{% extends "base.html" %}
{% block body %}
  <h2>Sign Up</h2>
  <form method="post">
    <p><input name="username" placeholder="Username" required></p>
    <p><input type="password" name="password" placeholder="Password" required></p>
    <p><button type="submit">Sign Up</button></p>
  </form>
  <p>Already have an account? <a href="{{ url_for('login') }}">Log in</a></p>
{% endblock %}
"""

LOGIN_TEMPLATE = """
{% extends "base.html" %}
{% block body %}
  <h2>Log In</h2>
  <form method="post">
    <p><input name="username" placeholder="Username" required></p>
    <p><input type="password" name="password" placeholder="Password" required></p>
    <p><button type="submit">Log In</button></p>
  </form>
  <p>Don't have an account? <a href="{{ url_for('signup') }}">Sign up</a></p>
{% endblock %}
"""

DASHBOARD_TEMPLATE = """
{% extends "base.html" %}
{% block body %}
  <h2>Dashboard</h2>
  <p>Hello, {{ username }}! This is a protected page.</p>
  <p><a href="{{ url_for('logout') }}">Log out</a></p>
{% endblock %}
"""

@app.route('/')
def index():
    username = session.get('username')
    return render_template_string(
        INDEX_TEMPLATE,
        title='Home',
        username=username,
        **{'base.html': BASE_TEMPLATE}
    )


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        if not username or not password:
            flash('Username and password are required.')
            return redirect(url_for('signup'))
        if get_user_by_username(username):
            flash('Username already taken.')
            return redirect(url_for('signup'))
        create_user(username, password)
        flash('Account created, please log in.')
        return redirect(url_for('login'))
    return render_template_string(
        SIGNUP_TEMPLATE,
        title='Sign Up',
        **{'base.html': BASE_TEMPLATE}
    )


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        user = get_user_by_username(username)
        if user and check_password_hash(user['password_hash'], password):
            session.clear()
            session['user_id'] = user['id']
            session['username'] = user['username']
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard'))
        flash('Invalid username or password.')
        return redirect(url_for('login'))
    return render_template_string(
        LOGIN_TEMPLATE,
        title='Log In',
        **{'base.html': BASE_TEMPLATE}
    )


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))


@app.route('/dashboard')
@login_required
def dashboard():
    username = session.get('username')
    return render_template_string(
        DASHBOARD_TEMPLATE,
        title='Dashboard',
        username=username,
        **{'base.html': BASE_TEMPLATE}
    )


if __name__ == '__main__':
    app.run(debug=True)
