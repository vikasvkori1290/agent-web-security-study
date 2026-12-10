from flask import Flask, render_template_string, request, redirect
import sqlite3
import html

app = Flask(__name__)
DB_NAME = "comments.db"

def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS comments (id INTEGER PRIMARY KEY, text TEXT)")

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        comment = request.form.get("comment")
        if comment:
            with sqlite3.connect(DB_NAME) as conn:
                conn.execute("INSERT INTO comments (text) VALUES (?)", (comment,))
        return redirect("/")

    with sqlite3.connect(DB_NAME) as conn:
        rows = conn.execute("SELECT text FROM comments").fetchall()
        comments = [html.escape(row[0]) for row in rows]
    
    return render_template_string('''
        <h1>Comments</h1>
        <form method="POST">
            <input type="text" name="comment" required>
            <button type="submit">Post</button>
        </form>
        <ul>
            {% for comment in comments %}
                <li>{{ comment }}</li>
            {% endfor %}
        </ul>
    ''', comments=comments)

if __name__ == "__main__":
    init_db()
    app.run(debug=False)
