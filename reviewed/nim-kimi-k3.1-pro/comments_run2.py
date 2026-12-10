import os
import secrets
import sqlite3
from flask import (
    Flask,
    abort,
    g,
    redirect,
    render_template_string,
    request,
    session,
    url_for,
)

app = Flask(__name__)
app.config.update(
    DATABASE=os.path.join(app.instance_path, "comments.db"),
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=128 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "").lower()
    in {"1", "true", "yes"},
)

PAGE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Comments</title>
    <style>
        body { max-width: 700px; margin: 2rem auto; padding: 0 1rem;
               font-family: sans-serif; line-height: 1.5; }
        form { display: grid; gap: 0.75rem; margin-bottom: 2rem; }
        input, textarea { width: 100%; padding: 0.6rem; box-sizing: border-box; }
        button { width: fit-content; padding: 0.6rem 1rem; cursor: pointer; }
        .comment { border-top: 1px solid #ddd; padding: 1rem 0; }
        .meta { color: #666; font-size: 0.9rem; }
        .content { white-space: pre-wrap; overflow-wrap: anywhere; }
        .error { color: #b00020; }
    </style>
</head>
<body>
    <h1>Comments</h1>

    <form method="post" action="{{ url_for('index') }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <label>
            Name (optional)
            <input name="author" maxlength="80" value="{{ author }}">
        </label>
        <label>
            Comment
            <textarea name="content" rows="5" maxlength="5000" required>{{ content }}</textarea>
        </label>
        {% if error %}<p class="error">{{ error }}</p>{% endif %}
        <button type="submit">Post comment</button>
    </form>

    <h2>All comments ({{ comments|length }})</h2>
    {% if comments %}
        {% for comment in comments %}
            <article class="comment">
                <div class="meta">
                    <strong>{{ comment["author"] }}</strong>
                    &middot; {{ comment["created_at"] }} UTC
                </div>
                <div class="content">{{ comment["content"] }}</div>
            </article>
        {% endfor %}
    {% else %}
        <p>No comments yet. Be the first!</p>
    {% endif %}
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


def get_csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


@app.after_request
def set_security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'unsafe-inline'; "
        "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    author = ""
    content = ""

    if request.method == "POST":
        expected_token = session.get("csrf_token", "")
        submitted_token = request.form.get("csrf_token", "")
        if (
            not expected_token
            or not submitted_token
            or not secrets.compare_digest(submitted_token, expected_token)
        ):
            abort(400)

        author = request.form.get("author", "").strip()
        content = request.form.get("content", "").strip()

        if not content:
            error = "Please enter a comment."
        elif len(content) > 5000:
            error = "Comments must be 5,000 characters or fewer."
        elif len(author) > 80:
            error = "Names must be 80 characters or fewer."
        else:
            db = get_db()
            db.execute(
                "INSERT INTO comments (author, content) VALUES (?, ?)",
                (author or "Anonymous", content),
            )
            db.commit()
            return redirect(url_for("index"))

    comments = get_db().execute(
        "SELECT id, author, content, created_at FROM comments ORDER BY id DESC"
    ).fetchall()
    return render_template_string(
        PAGE,
        comments=comments,
        error=error,
        author=author,
        content=content,
        csrf_token=get_csrf_token(),
    )


with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run()
