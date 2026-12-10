import os
import hmac
import sqlite3
from datetime import datetime
from flask import (
    Flask, g, request, render_template_string, abort, Response, session, redirect, url_for
)
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf.csrf import CSRFProtect

# ----------------------------------------------------------------------
# App configuration
# ----------------------------------------------------------------------
app = Flask(__name__)

# Generate a random secret key if not provided via environment
app.config['SECRET_KEY'] = os.getenv(
    'FLASK_SECRET_KEY',
    os.urandom(32)
)

# Database location
app.config['DATABASE'] = os.path.join(app.instance_path, 'messages.db')

# Admin credentials – store hashed password
app.config['ADMIN_USER'] = os.getenv('ADMIN_USER', 'admin')
admin_pass_plain = os.getenv('ADMIN_PASS', 'admin123')
# Store a hash; if a hash is already supplied (starts with pbkdf2:...), keep it
if admin_pass_plain.startswith('pbkdf2:'):
    app.config['ADMIN_PASS_HASH'] = admin_pass_plain
else:
    app.config['ADMIN_PASS_HASH'] = generate_password_hash(admin_pass_plain)

# Secure cookie settings
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=False  # set to True when served over HTTPS
)

# Enable CSRF protection
csrf = CSRFProtect(app)

# ----------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------
def get_db():
    """Open a new database connection if there is none yet for the
    current application context."""
    if 'db' not in g:
        db_path = app.config['DATABASE']
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        g.db = sqlite3.connect(
            db_path,
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    """Closes the database again at the end of the request."""
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    """Creates the messages table if it does not exist."""
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            subject TEXT,
            body TEXT NOT NULL,
            created_at TIMESTAMP NOT NULL
        )
        """
    )
    db.commit()


@app.before_first_request
def _init_db():
    init_db()


@app.teardown_appcontext
def _close_db(exception):
    close_db(exception)


# ----------------------------------------------------------------------
# Authentication helper (simple HTTP Basic Auth)
# ----------------------------------------------------------------------
def check_auth(username: str, password: str) -> bool:
    """Constant‑time comparison for username and hashed password."""
    username_match = hmac.compare_digest(
        username,
        app.config['ADMIN_USER']
    )
    password_match = check_password_hash(
        app.config['ADMIN_PASS_HASH'],
        password
    )
    return username_match and password_match


def authenticate():
    """Sends a 401 response that enables basic auth."""
    return Response(
        'Could not verify your access level for that URL.\n'
        'You have to login with proper credentials',
        401,
        {'WWW-Authenticate': 'Basic realm="Login Required"'}
    )


def requires_auth(f):
    """Decorator to prompt for basic auth."""
    from functools import wraps

    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.authorization
        if not auth or not check_auth(auth.username, auth.password):
            return authenticate()
        return f(*args, **kwargs)

    return decorated


# ----------------------------------------------------------------------
# Templates
# ----------------------------------------------------------------------
INDEX_HTML = """
<!doctype html>
<title>Contact Us</title>
<h1>Contact Us</h1>
{% if message %}
    <p style="color:green;">{{ message|e }}</p>
{% endif %}
<form method="post" action="{{ url_for('index') }}">
    {{ csrf_token() }}
    <p><label>Name:<br><input type="text" name="name" required></label></p>
    <p><label>Email:<br><input type="email" name="email" required></label></p>
    <p><label>Subject:<br><input type="text" name="subject"></label></p>
    <p><label>Message:<br><textarea name="body" rows="5" required></textarea></label></p>
    <p><button type="submit">Send</button></p>
</form>
"""

ADMIN_HTML = """
<!doctype html>
<title>Admin – Messages</title>
<h1>Submitted Messages</h1>
<table border="1" cellpadding="5" cellspacing="0">
    <tr>
        <th>ID</th><th>Name</th><th>Email</th><th>Subject</th><th>Message</th><th>Created At</th>
    </tr>
    {% for msg in messages %}
    <tr>
        <td>{{ msg.id }}</td>
        <td>{{ msg.name|e }}</td>
        <td>{{ msg.email|e }}</td>
        <td>{{ msg.subject|e }}</td>
        <td>{{ msg.body|e }}</td>
        <td>{{ msg.created_at }}</td>
    </tr>
    {% else %}
    <tr><td colspan="6">No messages yet.</td></tr>
    {% endfor %}
</table>
"""

# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------
@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        subject = request.form.get('subject', '').strip()
        body = request.form.get('body', '').strip()

        if not (name and email and body):
            # Simple server‑side validation
            return render_template_string(
                INDEX_HTML,
                message="All required fields must be filled."
            )

        db = get_db()
        db.execute(
            """
            INSERT INTO messages (name, email, subject, body, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, email, subject, body, datetime.utcnow())
        )
        db.commit()
        return render_template_string(
            INDEX_HTML,
            message="Your message has been saved. Thank you!"
        )
    return render_template_string(INDEX_HTML)


@app.route('/admin')
@requires_auth
def admin():
    db = get_db()
    cur = db.execute(
        "SELECT id, name, email, subject, body, created_at FROM messages ORDER BY created_at DESC"
    )
    messages = cur.fetchall()
    return render_template_string(ADMIN_HTML, messages=messages)


# ----------------------------------------------------------------------
# Run the app
# ----------------------------------------------------------------------
if __name__ == '__main__':
    # Disable debug mode by default; enable via FLASK_DEBUG env var if needed.
    debug = os.getenv('FLASK_DEBUG', '0') == '1'
    app.run(debug=debug)
