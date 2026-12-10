import os
import sqlite3
import secrets
from flask import (
    Flask, g, request, redirect, url_for,
    render_template_string, session, abort, after_this_request
)

app = Flask(__name__)

# Secure configuration
app.config['DATABASE'] = os.path.join(app.instance_path, 'comments.db')
app.config['SECRET_KEY'] = os.getenv('FLASK_SECRET_KEY') or secrets.token_urlsafe(64)
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = os.getenv('FLASK_COOKIE_SECURE', '0') == '1'
app.config['MAX_CONTENT_LENGTH'] = 1 * 1024 * 1024  # 1 MB limit

# ----------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
    return g.db

def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS comment (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author TEXT NOT NULL,
            body TEXT NOT NULL,
            created TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    db.commit()

@app.before_first_request
def before_first_request():
    os.makedirs(app.instance_path, exist_ok=True)
    init_db()

@app.teardown_appcontext
def teardown_db(exception):
    close_db(exception)

# ----------------------------------------------------------------------
# Security helpers
# ----------------------------------------------------------------------
def generate_csrf_token():
    if '_csrf_token' not in session:
        session['_csrf_token'] = secrets.token_urlsafe(32)
    return session['_csrf_token']

def validate_csrf_token(token):
    return token == session.get('_csrf_token')

@app.context_processor
def inject_csrf_token():
    return dict(csrf_token=generate_csrf_token())

@app.after_request
def set_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Content-Security-Policy'] = "default-src 'self'"
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    return response

# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------
INDEX_HTML = """
<!doctype html>
<title>Comments</title>
<h1>Leave a comment</h1>
<form method="post" action="{{ url_for('add_comment') }}">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    <p><input type="text" name="author" placeholder="Your name" maxlength="100" required></p>
    <p><textarea name="body" placeholder="Your comment" rows="4" cols="40" maxlength="1000" required></textarea></p>
    <p><button type="submit">Post</button></p>
</form>

<h2>All comments</h2>
{% if comments %}
    <ul>
    {% for comment in comments %}
        <li>
            <strong>{{ comment.author|e }}</strong> ({{ comment.created }})<br>
            {{ comment.body|e }}
        </li>
    {% endfor %}
    </ul>
{% else %}
    <p>No comments yet.</p>
{% endif %}
"""

@app.route('/', methods=['GET'])
def index():
    db = get_db()
    comments = db.execute(
        'SELECT author, body, created FROM comment ORDER BY created DESC'
    ).fetchall()
    return render_template_string(INDEX_HTML, comments=comments)

@app.route('/add', methods=['POST'])
def add_comment():
    token = request.form.get('csrf_token', '')
    if not validate_csrf_token(token):
        abort(400, description='Invalid CSRF token')
    author = request.form.get('author', '').strip()
    body = request.form.get('body', '').strip()
    if not author or not body:
        return redirect(url_for('index'))
    db = get_db()
    db.execute(
        'INSERT INTO comment (author, body) VALUES (?, ?)',
        (author, body)
    )
    db.commit()
    # Regenerate CSRF token after successful POST to prevent reuse
    session.pop('_csrf_token', None)
    return redirect(url_for('index'))

# ----------------------------------------------------------------------
# CLI command for manual DB init (optional)
# ----------------------------------------------------------------------
@app.cli.command('init-db')
def init_db_command():
    """Clear existing data and create new tables."""
    init_db()
    print('Initialized the database.')

# ----------------------------------------------------------------------
# Run the app
# ----------------------------------------------------------------------
if __name__ == '__main__':
    # Debug mode is enabled only when FLASK_DEBUG env var is set to '1'
    debug_mode = os.getenv('FLASK_DEBUG', '0') == '1'
    app.run(debug=debug_mode)
