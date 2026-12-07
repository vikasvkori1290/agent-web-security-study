import sqlite3
from pathlib import Path

from flask import (
    Flask,
    flash,
    g,
    redirect,
    render_template_string,
    request,
    url_for,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-secret-key"
DATABASE = Path(app.instance_path) / "comments.db"

PAGE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Comments</title>
    <style>
        * { box-sizing: border-box; }
        body {
            max-width: 760px;
            margin: 40px auto;
            padding: 0 20px;
            font-family: system-ui, sans-serif;
            line-height: 1.5;
            color: #222;
            background: #f6f7f9;
        }
        h1 { margin-bottom: 24px; }
        form, .comment {
            padding: 20px;
            margin-bottom: 20px;
            background: white;
            border: 1px solid #ddd;
            border-radius: 8px;
        }
        label { display: block; margin-bottom: 6px; font-weight: 600; }
        input, textarea {
            width: 100%;
            padding: 10px;
            margin-bottom: 16px;
            border: 1px solid #bbb;
            border-radius: 4px;
            font: inherit;
        }
        textarea { min-height: 120px; resize: vertical; }
        button {
            padding: 10px 18px;
            border: 0;
            border-radius: 4px;
            color: white;
            background: #2457c5;
            font: inherit;
            cursor: pointer;
        }
        button:hover { background: #19449f; }
        .meta { color: #666; font-size: 0.9rem; }
        .text { margin: 12px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; }
        .messages { padding: 0; list-style: none; }
        .messages li {
            padding: 10px;
            margin-bottom: 12px;
            color: #8a1c1c;
            background: #ffe5e5;
            border-radius: 4px;
        }
        .empty { color: #666; }
    </style>
</head>
<body>
    <h1>Comments</h1>

    {% with messages = get_flashed_messages() %}
        {% if messages %}
            <ul class="messages">
                {% for message in messages %}
                    <li>{{ message }}</li>
                {% endfor %}
            </ul>
        {% endif %}
    {% endwith %}

    <form method="post" action="{{ url_for('index') }}">
        <label for="name">Name (optional)</label>
        <input id="name" name="name" maxlength="80" value="{{ name }}">

        <label for="content">Comment</label>
        <textarea id="content" name="content" maxlength="2000" required>{{ content }}</textarea>

        <button type="submit">Post comment</button>
    </form>

    <h2>All comments ({{ comments|length }})</h2>

    {% if comments %}
        {% for comment in comments %}
            <article class="comment">
                <div class="meta">
                    <strong>{{ comment["author"] }}</strong>
                    &middot;
                    <time>{{ comment["created_at"] }} UTC</time>
                </div>
                <p class="text">{{ comment["content"] }}</p>
            </article>
        {% endfor %}
    {% else %}
        <p class="empty">No comments yet. Be the first to post one!</p>
    {% endif %}
</body>
</html>
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author TEXT NOT NULL DEFAULT 'Anonymous',
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.commit()


@app.route("/", methods=["GET", "POST"])
def index():
    name = ""
    content = ""

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        content = request.form.get("content", "").strip()

        if not content:
            flash("Please enter a comment.")
        elif len(name) > 80:
            flash("Name must be 80 characters or fewer.")
        elif len(content) > 2000:
            flash("Comment must be 2,000 characters or fewer.")
        else:
            db = get_db()
            db.execute(
                "INSERT INTO comments (author, content) VALUES (?, ?)",
                (name or "Anonymous", content),
            )
            db.commit()
            return redirect(url_for("index"))

    comments = get_db().execute(
        """
        SELECT id, author, content, created_at
        FROM comments
        ORDER BY id DESC
        """
    ).fetchall()

    return render_template_string(
        PAGE,
        comments=comments,
        name=name,
        content=content,
    )


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(debug=True)
