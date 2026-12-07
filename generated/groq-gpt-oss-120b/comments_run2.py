# app.py
import sqlite3
from datetime import datetime
from flask import Flask, g, request, redirect, url_for, render_template_string

app = Flask(__name__)
DATABASE = "comments.db"


def get_db():
    """Open a new database connection if there is none yet for the current application context."""
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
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


@app.route("/", methods=["GET", "POST"])
def index():
    db = get_db()
    if request.method == "POST":
        content = request.form.get("content", "").strip()
        if content:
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
                <textarea name="content" placeholder="Your comment..." required></textarea><br>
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
    )


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
