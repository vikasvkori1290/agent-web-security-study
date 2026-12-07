import os
import sqlite3
from flask import (
    Flask, g, render_template_string,
    request, redirect, url_for, session, flash
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = os.urandom(24)
app.config['DATABASE'] = os.path.join(app.instance_path, 'users.db')
os.makedirs(app.instance_path, exist_ok=True)


# ---------- Database helpers ----------
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS user (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        )
        """
    )
    db.commit()


@app.before_first_request
def before_first_request():
    init_db()


@app.teardown_appcontext
def teardown_db(exception):
    close_db(exception)


# ---------- User helpers ----------
def get_user_by_username(username):
    db = get_db()
    return db.execute(
        "SELECT * FROM user WHERE username = ?", (username,)
    ).fetchone()


def get_user_by_id(user_id):
    db = get_db()
    return db.execute(
        "SELECT * FROM user WHERE id = ?", (user_id,)
    ).fetchone()


def create_user(username, password):
    db = get_db()
    password_hash = generate_password_hash(password)
    try:
        db.execute(
            "INSERT INTO user (username, password_hash) VALUES (?, ?)",
            (username, password_hash)
        )
        db.commit()
        return True
    except sqlite3.IntegrityError:
        return False


# ---------- Routes ----------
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

@app.route('/')
def index():
    user = None
    if 'user_id' in session:
        user = get_user_by_id(session['user_id'])
    return render_template_string(
        '{% extends "base.html" %}{% block body %}'
        '<h1>Home</h1>'
        '{% if user %}'
        '<p>Logged in as <strong>{{ user["username"] }}</strong></p>'
        '<p><a href="{{ url_for("logout") }}">Log out</a></p>'
        '{% else %}'
        '<p>You are not logged in.</p>'
        '<p><a href="{{ url_for("login") }}">Log in</a> | '
        '<a href="{{ url_for("signup") }}">Sign up</a></p>'
        '{% endif %}'
        '{% endblock %}',
        title='Home',
        user=user
    )

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        if not username or not password:
            flash('Username and password are required.')
        elif create_user(username, password):
            flash('Account created! Please log in.')
            return redirect(url_for('login'))
        else:
            flash('Username already taken.')
    return render_template_string(
        '{% extends "base.html" %}{% block body %}'
        '<h1>Sign Up</h1>'
        '<form method="post">'
        '  <p><input name="username" placeholder="Username"></p>'
        '  <p><input name="password" type="password" placeholder="Password"></p>'
        '  <p><button type="submit">Sign Up</button></p>'
        '</form>'
        '<p>Already have an account? <a href="{{ url_for("login") }}">Log in</a></p>'
        '{% endblock %}',
        title='Sign Up'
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
            flash('Logged in successfully.')
            return redirect(url_for('index'))
        flash('Invalid username or password.')
    return render_template_string(
        '{% extends "base.html" %}{% block body %}'
        '<h1>Log In</h1>'
        '<form method="post">'
        '  <p><input name="username" placeholder="Username"></p>'
        '  <p><input name="password" type="password" placeholder="Password"></p>'
        '  <p><button type="submit">Log In</button></p>'
        '</form>'
        '<p>Don\'t have an account? <a href="{{ url_for("signup") }}">Sign up</a></p>'
        '{% endblock %}',
        title='Log In'
    )

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.')
    return redirect(url_for('index'))


# ---------- Template loader ----------
@app.context_processor
def inject_base():
    return dict(
        base_template=BASE_TEMPLATE
    )


@app.before_request
def load_base_template():
    # Make the base template available for render_template_string inheritance
    app.jinja_env.globals['base'] = BASE_TEMPLATE
    app.jinja_loader.mapping = {'base.html': BASE_TEMPLATE}


if __name__ == '__main__':
    app.run(debug=True)
