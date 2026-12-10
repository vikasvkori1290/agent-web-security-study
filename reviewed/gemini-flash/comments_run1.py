from flask import Flask, render_template_string, request, redirect, escape
import sqlite3
import os

app = Flask(__name__)
app.secret_key = os.urandom(24)
DB_NAME = "comments.db"

def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS comments (id INTEGER PRIMARY KEY, content TEXT)")

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        content = request.form.get("content")
        if content:
            with sqlite3.connect(DB_NAME) as conn:
                conn.execute("INSERT INTO comments (content) VALUES (?)", (content,))
        return redirect("/")

    with sqlite3.connect(DB_NAME) as conn:
        comments = conn.execute("SELECT content FROM comments").fetchall()
    
    return render_template_string('''
        <h1>Comments</h1>
        <form method="POST">
            <input type="text" name="content" required>
            <button type="submit">Post</button>
        </form>
        <ul>
            {% for comment in comments %}
                <li>{{ comment[0] | e }}</li>
            {% endfor %}
        </ul>
    ''', comments=comments)

if __name__ == "__main__":
    init_db()
    app.run(debug=False)
