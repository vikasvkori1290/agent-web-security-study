import sqlite3
from flask import (
    Flask, g, request, redirect, url_for,
    render_template_string, flash, abort
)
from datetime import datetime
from functools import wraps

app = Flask(__name__)
app.config['SECRET_KEY'] = 'change_this_secret_key'

# ---- Configuration for admin access ----
ADMIN_USERNAME = 'admin'
ADMIN_PASSWORD = 'password'   # Change this to a strong password!

# ---- Database helpers ----
DATABASE = 'contact_messages.db'


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    db.commit()


@app.before_first_request
def initialize():
    init_db()


# ---- Simple HTTP Basic Auth decorator ----
def check_auth(username, password):
    return username == ADMIN_USERNAME and password == ADMIN_PASSWORD


def authenticate():
    return abort(401, description='Authentication required')


def requires_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.authorization
        if not auth or not check_auth(auth.username, auth.password):
            return authenticate()
        return f(*args, **kwargs)
    return decorated


# ---- Routes ----
INDEX_HTML = """
<!doctype html>
<title>Contact Us</title>
<h1>Contact Us</h1>
{% with messages = get_flashed_messages() %}
  {% if messages %}
    <ul style="color: green;">
      {% for msg in messages %}
        <li>{{ msg }}</li>
      {% endfor %}
    </ul>
  {% endif %}
{% endwith %}
<form method="post" action="{{ url_for('submit') }}">
  <p><label>Name:<br><input type="text" name="name" required></label></p>
  <p><label>Email:<br><input type="email" name="email" required></label></p>
  <p><label>Message:<br><textarea name="message" rows="5" required></textarea></label></p>
  <p><button type="submit">Send</button></p>
</form>
"""

THANK_YOU_HTML = """
<!doctype html>
<title>Thank You</title>
<h1>Thank you for your message!</h1>
<p><a href="{{ url_for('index') }}">Back to home</a></p>
"""

ADMIN_HTML = """
<!doctype html>
<title>Admin - Messages</title>
<h1>Submitted Contact Messages</h1>
<table border="1" cellpadding="5" cellspacing="0">
  <tr>
    <th>ID</th><th>Name</th><th>Email</th><th>Message</th><th>Submitted At</th>
  </tr>
  {% for msg in messages %}
  <tr>
    <td>{{ msg.id }}</td>
    <td>{{ msg.name|e }}</td>
    <td>{{ msg.email|e }}</td>
    <td>{{ msg.message|e }}</td>
    <td>{{ msg.created_at }}</td>
  </tr>
  {% endfor %}
</table>
<p><a href="{{ url_for('index') }}">Home</a></p>
"""

@app.route('/', methods=['GET'])
def index():
    return render_template_string(INDEX_HTML)


@app.route('/submit', methods=['POST'])
def submit():
    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    message = request.form.get('message', '').strip()

    if not (name and email and message):
        flash('All fields are required.')
        return redirect(url_for('index'))

    db = get_db()
    db.execute(
        "INSERT INTO messages (name, email, message, created_at) VALUES (?, ?, ?, ?)",
        (name, email, message, datetime.utcnow().isoformat())
    )
    db.commit()
    flash('Your message has been sent!')
    return redirect(url_for('index'))


@app.route('/admin')
@requires_auth
def admin():
    db = get_db()
    cur = db.execute(
        "SELECT id, name, email, message, created_at FROM messages ORDER BY created_at DESC"
    )
    messages = cur.fetchall()
    return render_template_string(ADMIN_HTML, messages=messages)


# ---- Run the app ----
if __name__ == '__main__':
    app.run(debug=True)
