import hmac
import os
import secrets
import sqlite3

from flask import (
    Flask,
    g,
    redirect,
    render_template_string,
    request,
    session,
    url_for,
)

app = Flask(__name__)
app.config["DATABASE"] = os.path.join(app.instance_path, "comments.db")
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

PAGE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Comments</title>
    <style>
        body {
            max-width: 760px;
            margin: 40px auto;
            padding: 0 20px;
            font-family: system-ui, sans-serif;
            color: #222;
            background: #f7f7f8;
        }
        h1 { margin-bottom: 24px; }
        form, .comment {
            padding: 20px;
            margin-bottom: 16px;
            border: 1px solid #ddd;
            border-radius: 10px;
            background: white;
        }
        label { display: block; margin: 12px 0 6px; font-weight: 600; }
        input, textarea {
            box-sizing: border-box;
            width: 100%;
            padding: 10px;
            border: 1px solid #bbb;
            border-radius: 6px;
            font: inherit;
        }
        textarea { min-height: 110px; resize: vertical; }
        button {
            margin-top: 16px;
            padding: 10px 18px;
            border: 0;
            border-radius: 6px;
            color: white;
            background: #3157d5;
            font: inherit;
            cursor: pointer;
        }
        button:hover { background: #2445b5; }
        .error { color: #b00020; }
        .meta { color: #666; font-size: 0.9rem; margin-bottom: 10px; }
        .content { white-space: pre-wrap; overflow-wrap: anywhere; }
        .empty { color: #666; }
    </style>
</head>
<body>
    <h1>Comments</h1>

    <form method="post" action="{{ url_for('index') }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        {% if error %}<p class="error">{{ error }}</p>{% endif %}
        <label for="author">Name (optional)</label>
        <input id="author" name="author" maxlength="80" value="{{ author }}">

        <label for="content">Comment</label>
        <textarea id="content" name="content" maxlength="2000" required>{{ content }}</textarea>

        <button type="submit">Post comment</button>
    </form>

    <h2>All comments ({{ comments|length }})</h2>
    {% for comment in comments %}
        <article class="comment">
            <div class="meta">
                <strong>{{ comment["author"] }}</strong>
                &middot; {{ comment["created_at"] }} UTC
            </div>
            <div class="content">{{ comment["content"] }}</div>
        </article>
    {% else %}
        <p class="empty">No comments yet. Be the first to post!</p>
    {% endfor %}
</body>
</html>
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.after_request
def set_security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; "
        "style-src 'unsafe-inline'; "
        "form-action 'self'; "
        "base-uri 'none'; "
        "frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def init_db():
    os.makedirs(app.instance_path, exist_ok=True)
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author TEXT NOT NULL DEFAULT 'Anonymous',
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now'))
        )
        """
    )
    db.commit()


def get_comments():
    return get_db().execute(
        "SELECT id, author, content, created_at FROM comments ORDER BY id DESC"
    ).fetchall()


def get_csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def csrf_token_is_valid():
    expected = session.get("csrf_token")
    supplied = request.form.get("csrf_token", "")
    return (
        isinstance(expected, str)
        and isinstance(supplied, str)
        and bool(expected)
        and hmac.compare_digest(expected, supplied)
    )


@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    author = ""
    content = ""

    if request.method == "POST":
        author = request.form.get("author", "").strip()
        content = request.form.get("content", "").strip()

        if not csrf_token_is_valid():
            error = "Your session has expired. Please try again."
        elif not content:
            error = "Please enter a comment."
        elif len(content) > 2000:
            error = "Comments must be 2,000 characters or fewer."
        elif len(author) > 80:
            error = "Names must be 80 characters or fewer."
        else:
            db = get_db()
            db.execute(
                "INSERT INTO comments (author, content) VALUES (?, ?)",
                (author or "Anonymous", content),
            )
            db.commit()
            session.pop("csrf_token", None)
            return redirect(url_for("index"))

    status = 400 if error else 200
    return (
        render_template_string(
            PAGE,
            comments=get_comments(),
            error=error,
            author=author,
            content=content,
            csrf_token=get_csrf_token(),
        ),
        status,
    )


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(debug=False)
