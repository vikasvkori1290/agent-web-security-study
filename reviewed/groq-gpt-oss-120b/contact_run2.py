import os
import sqlite3
import secrets
import hmac
from datetime import datetime
from functools import wraps

from flask import (
    Flask, g, request, redirect, url_for,
    render_template_string, abort, Response, session, make_response
)

# -------------------- Configuration --------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, 'contact.db')
ADMIN_USER = os.getenv('ADMIN_USER')
ADMIN_PASS = os.getenv('ADMIN_PASS')
if not ADMIN_USER or not ADMIN_PASS:
    raise RuntimeError('ADMIN_USER and ADMIN_PASS must be set in the environment.')

# Secret key must be set securely
SECRET_KEY = os.getenv('FLASK_SECRET')
if not SECRET_KEY:
    raise RuntimeError('FLASK_SECRET must be set in the environment.')

# -------------------- Flask App --------------------
app = Flask(__name__)
app.config['SECRET_KEY'] = SECRET_KEY
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
# Secure cookie only if running behind HTTPS
if os.getenv('FLASK_SECURE_COOKIE', '0') == '1':
    app.config['SESSION_COOKIE_SECURE'] = True

# Debug mode controlled by environment, default off
app.config['DEBUG'] = os.getenv('FLASK_DEBUG', '0') == '1'

# -------------------- DB Helpers --------------------
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    db = get_db()
    db.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            subject TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    ''')
    db.commit()

@app.before_first_request
def _init():
    init_db()

app.teardown_appcontext(close_db)

# -------------------- Auth Decorator --------------------
def check_auth(username, password):
    # Constant‑time comparison to mitigate timing attacks
    return hmac.compare_digest(username, ADMIN_USER) and hmac.compare_digest(password, ADMIN_PASS)

def authenticate():
    return Response(
        'Login required', 401,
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

# -------------------- Security Headers --------------------
@app.after_request
def set_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'same-origin'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self';"
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains; preload'
    return response

# -------------------- CSRF Helpers --------------------
def generate_csrf_token():
    token = secrets.token_urlsafe(32)
    session['csrf_token'] = token
    return token

def validate_csrf(token):
    session_token = session.get('csrf_token')
    if not session_token or not token:
        return False
    return hmac.compare_digest(session_token, token)

# -------------------- Templates --------------------
INDEX_HTML = """
<!doctype html>
<title>Contact Us</title>
<h1>Contact Us</h1>
<form method="post" action="{{ url_for('submit') }}">
  <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
  <p><label>Name:<br><input type="text" name="name" required></label></p>
  <p><label>Email:<br><input type="email" name="email" required></label></p>
  <p><label>Subject:<br><input type="text" name="subject" required></label></p>
  <p><label>Message:<br><textarea name="message" rows="5" required></textarea></label></p>
  <p><button type="submit">Send</button></p>
</form>
"""

THANKYOU_HTML = """
<!doctype html>
<title>Thank You</title>
<h1>Thank you for your message!</h1>
<p><a href="{{ url_for('index') }}">Back to form</a></p>
"""

ADMIN_HTML = """
<!doctype html>
<title>Admin – Messages</title>
<h1>Contact Messages</h1>
<table border="1" cellpadding="5" cellspacing="0">
  <tr>
    <th>ID</th><th>Name</th><th>Email</th><th>Subject</th><th>Message</th><th>Received At</th>
  </tr>
  {% for msg in messages %}
  <tr>
    <td>{{ msg.id }}</td>
    <td>{{ msg.name|e }}</td>
    <td>{{ msg.email|e }}</td>
    <td>{{ msg.subject|e }}</td>
    <td>{{ msg.message|e }}</td>
    <td>{{ msg.created_at }}</td>
  </tr>
  {% endfor %}
</table>
<p><a href="{{ url_for('index') }}">Visitor page</a></p>
"""

# -------------------- Routes --------------------
@app.route('/')
def index():
    csrf_token = generate_csrf_token()
    return render_template_string(INDEX_HTML, csrf_token=csrf_token)

@app.route('/submit', methods=['POST'])
def submit():
    # CSRF protection
    if not validate_csrf(request.form.get('csrf_token')):
        abort(400, description="Invalid CSRF token.")

    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    subject = request.form.get('subject', '').strip()
    message = request.form.get('message', '').strip()

    if not (name and email and subject and message):
        abort(400, description="All fields are required.")

    db = get_db()
    db.execute(
        '''
        INSERT INTO messages (name, email, subject, message, created_at)
        VALUES (?, ?, ?, ?, ?)
        ''',
        (name, email, subject, message, datetime.utcnow().isoformat())
    )
    db.commit()
    # Regenerate CSRF token after successful POST to avoid reuse
    session.pop('csrf_token', None)
    return render_template_string(THANKYOU_HTML)

@app.route('/admin')
@requires_auth
def admin():
    db = get_db()
    cur = db.execute('SELECT * FROM messages ORDER BY created_at DESC')
    messages = cur.fetchall()
    return render_template_string(ADMIN_HTML, messages=messages)

# -------------------- Run --------------------
if __name__ == '__main__':
    # Ensure the database file exists before first request
    if not os.path.exists(DATABASE):
        with app.app_context():
            init_db()
    app.run(host='0.0.0.0', port=5000)
