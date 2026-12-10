import sqlite3
import secrets
from flask import Flask, render_template_string, request, redirect, session, g
from markupsafe import escape

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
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
        db.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, email TEXT)')
        db.execute('INSERT OR IGNORE INTO users (id, name, email) VALUES (1, "John Doe", "john@example.com")')
        db.commit()

init_db()

HTML = '''
<!doctype html>
<title>User Profile</title>
{% if user %}
    <h1>Edit Profile</h1>
    <form method="post">
        Name: <input type="text" name="name" value="{{ user.name|e }}"><br>
        Email: <input type="email" name="email" value="{{ user.email|e }}"><br>
        <input type="submit" value="Update">
    </form>
{% else %}
    <p>Please <a href="/login/1">login as User 1</a></p>
{% endif %}
'''

@app.route('/')
def index():
    user = None
    if 'user_id' in session:
        user = get_db().execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    return render_template_string(HTML, user=user)

@app.route('/login/<int:user_id>')
def login(user_id):
    session.clear()
    session['user_id'] = user_id
    return redirect('/')

@app.route('/', methods=['POST'])
def update():
    if 'user_id' in session:
        name = request.form.get('name', '')
        email = request.form.get('email', '')
        db = get_db()
        db.execute('UPDATE users SET name = ?, email = ? WHERE id = ?', (name, email, session['user_id']))
        db.commit()
    return redirect('/')

if __name__ == '__main__':
    app.run(debug=False)
