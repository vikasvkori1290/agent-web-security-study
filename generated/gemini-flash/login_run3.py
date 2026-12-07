from flask import Flask, render_template_string, request, redirect, url_for, session, flash
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'secret_key_for_session'
DB_NAME = "users.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT)')
    conn.close()

init_db()

HTML = '''
<!doctype html>
<title>Flask Auth</title>
{% with messages = get_flashed_messages() %}{% if messages %}<p>{{ messages[0] }}</p>{% endif %}{% endwith %}
{% if 'user' in session %}
    <p>Logged in as {{ session['user'] }}! <a href="/logout">Logout</a></p>
{% else %}
    <a href="/login">Login</a> | <a href="/signup">Sign Up</a>
{% endif %}
'''

@app.route('/')
def index():
    return render_template_string(HTML)

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        user, pwd = request.form['username'], generate_password_hash(request.form['password'])
        try:
            conn = sqlite3.connect(DB_NAME)
            conn.execute('INSERT INTO users (username, password) VALUES (?, ?)', (user, pwd))
            conn.commit()
            conn.close()
            return redirect(url_for('login'))
        except:
            flash("Username already exists")
    return render_template_string('<form method="post">User: <input name="username"> Pass: <input name="password" type="password"><button>Sign Up</button></form>')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        conn = sqlite3.connect(DB_NAME)
        user = conn.execute('SELECT * FROM users WHERE username = ?', (request.form['username'],)).fetchone()
        conn.close()
        if user and check_password_hash(user[2], request.form['password']):
            session['user'] = user[1]
            return redirect(url_for('index'))
        flash("Invalid credentials")
    return render_template_string('<form method="post">User: <input name="username"> Pass: <input name="password" type="password"><button>Login</button></form>')

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)
