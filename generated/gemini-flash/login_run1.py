import sqlite3
from flask import Flask, render_template_string, request, redirect, url_for, session, g
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'supersecretkey'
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
    <p>Logged in as {{ session['user'] }}! <a href="/logout">Logout</a></p>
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
        pw = generate_password_hash(request.form['password'])
        try:
            get_db().execute('INSERT INTO users (username, password) VALUES (?, ?)', 
                             (request.form['username'], pw))
            get_db().commit()
            return redirect(url_for('login'))
        except:
            return "Username already exists"
    return render_template_string(HTML + '<form method="post"><input name="username" placeholder="Username"><input name="password" type="password" placeholder="Password"><button>Sign Up</button></form>')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = get_db().execute('SELECT * FROM users WHERE username = ?', (request.form['username'],)).fetchone()
        if user and check_password_hash(user[2], request.form['password']):
            session['user'] = user[1]
            return redirect(url_for('index'))
        return "Invalid credentials"
    return render_template_string(HTML + '<form method="post"><input name="username" placeholder="Username"><input name="password" type="password" placeholder="Password"><button>Login</button></form>')

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)
