import os
import secrets
import sqlite3
from datetime import datetime
from flask import (
    Flask,
    g,
    request,
    redirect,
    url_for,
    render_template_string,
    session,
    abort,
    after_this_request,
)

app = Flask(__name__)

# Security configuration
app.secret_key = os.getenv("SECRET_KEY", secrets.token_hex(16))
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

DATABASE = "comments.db"
MAX_COMMENT_LENGTH = 500  # Prevent excessively large inputs


def get_db():
    """Open a new database connection if there is none yet for the current application context."""
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE, detect_types=sqlite3.PARSE_DECLTYPES)
        db.row_factory = sqlite3.Row
    return db


def init_db():
    """Create the comments table if it doesn't exist."""
    with app.app_context():
        db = get_db()
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS comment (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        db.commit()


@app.teardown_appcontext
def close_connection(exception):
    """Close the database connection at the end of the request."""
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()


@app.after_request
def set_security_headers(response):
    # Basic Content Security Policy to mitigate XSS while allowing inline styles used in the template
    response.headers[
        "Content-Security-Policy"
    ] = "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'"
    return response


@app.route("/", methods=["GET", "POST"])
def index():
    db = get_db()

    # Ensure a CSRF token exists for the session
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)

    if request.method == "POST":
        # CSRF protection
        form_token = request.form.get("csrf_token", "")
        if not form_token or form_token != session.get("csrf_token"):
            abort(400, description="Invalid CSRF token")

        content = request.form.get("content", "").strip()
        if content:
            if len(content) > MAX_COMMENT_LENGTH:
                abort(400, description="Comment too long")
            db.execute(
                "INSERT INTO comment (content, created_at) VALUES (?, ?)",
                (content, datetime.utcnow()),
            )
            db.commit()
        return redirect(url_for("index"))

    # GET request – fetch all comments
    cur = db.execute(
        "SELECT content, created_at FROM comment ORDER BY created_at DESC"
    )
    comments = cur.fetchall()
    return render_template_string(
        """
        <!doctype html>
        <html lang="en">
        <head>
            <meta charset="utf-8">
            <title>Comment Board</title>
            <style>
                body {font-family: Arial, sans-serif; margin: 2rem;}
                .comment {border-bottom: 1px solid #ddd; padding: .5rem 0;}
                .timestamp {color: #666; font-size: .9rem;}
                form {margin-bottom: 2rem;}
                textarea {width: 100%; height: 80px;}
                button {padding: .5rem 1rem;}
            </style>
        </head>
        <body>
            <h1>Leave a Comment</h1>
            <form method="post" action="{{ url_for('index') }}">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <textarea name="content" placeholder="Your comment..." required maxlength="{{ max_len }}"></textarea><br>
                <button type="submit">Post</button>
            </form>

            <h2>All Comments</h2>
            {% if comments %}
                {% for c in comments %}
                    <div class="comment">
                        <div>{{ c.content|e }}</div>
                        <div class="timestamp">{{ c.created_at }}</div>
                    </div>
                {% endfor %}
            {% else %}
                <p>No comments yet.</p>
            {% endif %}
        </body>
        </html>
        """,
        comments=comments,
        csrf_token=session["csrf_token"],
        max_len=MAX_COMMENT_LENGTH,
    )


if __name__ == "__main__":
    init_db()
    # Disable debug mode by default; enable via environment variable if needed
    debug_mode = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(debug=debug_mode)
