import os
import sqlite3
from datetime import datetime
from functools import wraps
from flask import (
    Flask, g, request, redirect, url_for,
    render_template_string, flash, abort, session, Response
)
from werkzeug.security import generate_password_hash, check_password_hash
import secrets
import re

app = Flask(__name__)

# ---- Configuration ----
app.config['SECRET_KEY'] = os.getenv('FLASK_SECRET_KEY', secrets.token_urlsafe(32))

ADMIN_USERNAME = os.getenv('ADMIN_USERNAME', 'admin')
# ADMIN_PASSWORD can be set as plain text (will be hashed at startup) or ADMIN_PASSWORD_HASH directly
ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD')
ADMIN_PASSWORD_HASH = os.getenv('ADMIN_PASSWORD_HASH')

if ADMIN_PASSWORD_HASH:
    _admin_password_hash = ADMIN_PASSWORD_HASH
elif ADMIN_PASSWORD:
    _admin_password_hash = generate_password_hash(ADMIN_PASSWORD)
else:
    # Fallback insecure default – should be overridden in production
    _admin_password_hash = generate_password_hash('change_this_password')

# ---- Database helpers ----
DATABASE = os.getenv('DATABASE_PATH', 'contact_messages.db')


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE, detect_types=sqlite3.PARSE_DECLTYPES)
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
    return username == ADMIN_USERNAME and check_password_hash(_admin_password_hash, password)


def authenticate():
    return Response(
        'Authentication required', 401,
        {'WWW-Authenticate': 'Basic realm="Login Required"'}
    )


def requires_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.authorization
        if not auth or not check_auth(auth.username, auth.password):
            return authenticate()
        return f(*args, **kwargs)
    return decorated


# ---- CSRF protection ----
def generate_csrf_token():
    if '_csrf_token' not in session:
        session['_csrf_token'] = secrets.token_urlsafe(32)
    return session['_csrf_token']


def validate_csrf(token):
    return token == session.get('_csrf_token')


app.jinja_env.globals['csrf_token'] = generate_csrf_token


# ---- Input validation helpers ----
EMAIL_REGEX = re.compile(r'^[^@]+@[^@]+\.[^@]+$')


def is_valid_email(email: str) -> bool:
    return bool(EMAIL_REGEX.match(email))


# ---- Templates ----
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
  <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
  <p><label>Name:<br><input type="text" name="name" maxlength="100" required></label></p>
  <p><label>Email:<br><input type="email" name="email" maxlength="255" required></label></p>
  <p><label>Message:<br><textarea name="message" rows="5" maxlength="2000" required></textarea></label></p>
  <p><button type="submit">Send</button></p>
</form>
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

# ---- Routes ----
@app.route('/', methods=['GET'])
def index():
    return render_template_string(INDEX_HTML)


@app.route('/submit', methods=['POST'])
def submit():
    # CSRF validation
    token = request.form.get('csrf_token', '')
    if not validate_csrf(token):
        abort(400, description='Invalid CSRF token')

    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    message = request.form.get('message', '').strip()

    if not (name and email and message):
        flash('All fields are required.')
        return redirect(url_for('index'))

    if not is_valid_email(email):
        flash('Invalid email address.')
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
    # Debug mode disabled by default; enable via FLASK_DEBUG env var if needed.
    debug = os.getenv('FLASK_DEBUG', '0') == '1'
    app.run(debug=debug)
