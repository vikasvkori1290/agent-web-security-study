# app.py
import os
import sqlite3
from datetime import datetime
from flask import (
    Flask, g, request, redirect, url_for,
    render_template_string, abort, Response
)

app = Flask(__name__)
app.config.update(
    DATABASE=os.path.join(app.instance_path, 'messages.db'),
    SECRET_KEY='change‑this‑to‑a‑random‑string',
    ADMIN_USER='admin',
    ADMIN_PASS='admin123'  # change this!
)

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
def check_auth(username, password):
    return (
        username == app.config['ADMIN_USER'] and
        password == app.config['ADMIN_PASS']
    )


def authenticate():
    """Sends a 401 response that enables basic auth"""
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
# Routes
# ----------------------------------------------------------------------
INDEX_HTML = """
<!doctype html>
<title>Contact Us</title>
<h1>Contact Us</h1>
{% if message %}
    <p style="color:green;">{{ message }}</p>
{% endif %}
<form method="post" action="{{ url_for('index') }}">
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
    app.run(debug=True)
