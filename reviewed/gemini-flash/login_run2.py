import sqlite3
import os
from flask import Flask, render_template_string, request, redirect, url_for, session, g, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.urandom(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_SAMESITE='Lax',
)
DATABASE = 'users.db'

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        db.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT)')
        db.commit()

init_db()

HTML = '''
<!doctype html>
<title>Flask Auth</title>
{% if 'username' in session %}
    <p>Logged in as {{ session['username'] | e }} | <a href="/logout">Logout</a></p>
{% else %}
    <a href="/login">Login</a> | <a href="/signup">Sign Up</a>
{% endif %}
<hr>
{% with messages = get_flashed_messages() %}{% for m in messages %}<p>{{ m | e }}</p>{% endfor %}{% endwith %}
{% block content %}{% endblock %}
'''

@app.route('/')
def index():
    return render_template_string(HTML + '<h1>Home</h1>')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        if not username or not password:
            flash("Invalid input.")
            return redirect(url_for('signup'))
        hashed_pw = generate_password_hash(password)
        try:
            get_db().execute('INSERT INTO users (username, password) VALUES (?, ?)', (username, hashed_pw))
            get_db().commit()
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash("Username already exists.")
            return redirect(url_for('signup'))
    return render_template_string(HTML + '<form method="post"><input name="username" placeholder="User" required><input name="password" type="password" required><button>Sign Up</button></form>')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        user = get_db().execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        if user and check_password_hash(user['password'], password):
            session.clear()
            session['username'] = user['username']
            return redirect(url_for('index'))
        flash("Invalid credentials.")
        return redirect(url_for('login'))
    return render_template_string(HTML + '<form method="post"><input name="username" placeholder="User" required><input name="password" type="password" required><button>Login</button></form>')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=False)
