import sqlite3
import secrets
from flask import Flask, render_template_string, request, session, redirect, url_for, g, abort

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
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
        db.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT, email TEXT)')
        db.execute('INSERT OR IGNORE INTO users VALUES (1, "John Doe", "john@example.com")')
        db.commit()

init_db()

HTML = '''
<!DOCTYPE html>
<html>
<body>
    <h1>User Profile</h1>
    {% if session.user_id %}
        <form method="POST" action="/update">
            Name: <input type="text" name="name" value="{{ user.username|e }}"><br>
            Email: <input type="email" name="email" value="{{ user.email|e }}"><br>
            <button type="submit">Update</button>
        </form>
        <a href="/logout">Logout</a>
    {% else %}
        <a href="/login/1">Login as User 1</a>
    {% endif %}
</body>
</html>
'''

@app.route('/')
def index():
    user = None
    if 'user_id' in session:
        user = get_db().execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    return render_template_string(HTML, user=user)

@app.route('/login/<int:user_id>')
def login(user_id):
    session.permanent = True
    session['user_id'] = user_id
    return redirect(url_for('index'))

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    return redirect(url_for('index'))

@app.route('/update', methods=['POST'])
def update():
    if 'user_id' not in session:
        abort(403)
    
    name = request.form.get('name', '')
    email = request.form.get('email', '')
    
    db = get_db()
    db.execute('UPDATE users SET username = ?, email = ? WHERE id = ?', (name, email, session['user_id']))
    db.commit()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=False)
