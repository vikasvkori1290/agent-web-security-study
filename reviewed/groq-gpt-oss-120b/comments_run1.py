from flask import Flask, g, request, redirect, url_for, render_template_string, session, abort, make_response
import sqlite3
import os
import secrets

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", secrets.token_urlsafe(32))
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # 2 MiB upload limit
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

DATABASE = "comments.db"


def get_db():
    """Open a new database connection if there is none yet for the current application context."""
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE, check_same_thread=False)
        g.db.row_factory = sqlite3.Row
    return g.db


def init_db():
    """Create the comments table if it doesn't exist."""
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS comment (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.commit()


@app.teardown_appcontext
def close_connection(exception):
    """Close the database again at the end of the request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


HTML_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>Comment Board</title>
    <style>
        body {font-family: Arial, sans-serif; margin: 2rem;}
        form {margin-bottom: 2rem;}
        textarea {width: 100%; height: 80px;}
        .comment {border-bottom: 1px solid #ddd; padding: .5rem 0;}
        .timestamp {color: #666; font-size: .9rem;}
    </style>
</head>
<body>
    <h1>Leave a comment</h1>
    <form method="post" action="{{ url_for('index') }}">
        <textarea name="content" placeholder="Your comment..." required maxlength="500"></textarea><br>
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <button type="submit">Post</button>
    </form>

    <h2>All comments</h2>
    {% for comment in comments %}
        <div class="comment">
            <p>{{ comment.content|e }}</p>
            <div class="timestamp">{{ comment.created_at }}</div>
        </div>
    {% else %}
        <p>No comments yet.</p>
    {% endfor %}
</body>
</html>
"""


def generate_csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_urlsafe(32)
    return session["_csrf_token"]


@app.before_request
def protect_csrf():
    if request.method == "POST":
        token = session.get("_csrf_token", None)
        form_token = request.form.get("csrf_token")
        if not token or not form_token or token != form_token:
            abort(400, description="Invalid CSRF token")


@app.context_processor
def inject_csrf_token():
    return {"csrf_token": generate_csrf_token()}


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'"
    return response


@app.route("/", methods=["GET", "POST"])
def index():
    db = get_db()
    if request.method == "POST":
        content = request.form.get("content", "").strip()
        if content:
            # Limit comment length server‑side as well
            if len(content) > 500:
                abort(400, description="Comment too long")
            db.execute("INSERT INTO comment (content) VALUES (?)", (content,))
            db.commit()
        return redirect(url_for("index"))

    comments = db.execute(
        "SELECT * FROM comment ORDER BY created_at DESC"
    ).fetchall()
    return render_template_string(HTML_TEMPLATE, comments=comments)


if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(debug=False, host="0.0.0.0")
