import sqlite3
import os
from flask import Flask, render_template_string, request, redirect, url_for, session, g, escape
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.urandom(32)
DATABASE = 'users.db'

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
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
{% if 'user' in session %}
    <p>Logged in as {{ session['user']|e }}! <a href="/logout">Logout</a></p>
{% else %}
    <a href="/login">Login</a> | <a href="/signup">Sign Up</a>
{% endif %}
<hr>
{% block content %}{% endblock %}
'''

@app.route('/')
def index():
    return render_template_string(HTML)

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        if not username or not password:
            return "Missing credentials"
        
        pw_hash = generate_password_hash(password)
        try:
            db = get_db()
            db.execute('INSERT INTO users (username, password) VALUES (?, ?)', (username, pw_hash))
            db.commit()
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            return "Username already exists"
    return render_template_string(HTML + '<form method="post"><input name="username" placeholder="Username" required><input name="password" type="password" placeholder="Password" required><button>Sign Up</button></form>')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        user = get_db().execute('SELECT username, password FROM users WHERE username = ?', (username,)).fetchone()
        
        if user and check_password_hash(user[1], password):
            session.clear()
            session['user'] = user[0]
            return redirect(url_for('index'))
        return "Invalid credentials"
    return render_template_string(HTML + '<form method="post"><input name="username" placeholder="Username" required><input name="password" type="password" placeholder="Password" required><button>Login</button></form>')

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=False)
