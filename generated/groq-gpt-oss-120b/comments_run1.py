from flask import Flask, g, request, redirect, url_for, render_template_string
import sqlite3

app = Flask(__name__)
DATABASE = "comments.db"


def get_db():
    """Open a new database connection if there is none yet for the current application context."""
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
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
        <textarea name="content" placeholder="Your comment..." required></textarea><br>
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


@app.route("/", methods=["GET", "POST"])
def index():
    db = get_db()
    if request.method == "POST":
        content = request.form.get("content", "").strip()
        if content:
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
    app.run(debug=True)
