import sqlite3
from flask import Flask, render_template, request, redirect, escape

app = Flask(__name__)
app.secret_key = 'super-secret-key'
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
        comments = conn.execute("SELECT text FROM comments").fetchall()
    
    return render_template_string('''
        <!DOCTYPE html>
        <html>
        <body>
            <h1>Comments</h1>
            <form method="POST">
                <input type="text" name="comment" required>
                <button type="submit">Post</button>
            </form>
            <ul>
                {% for comment in comments %}
                    <li>{{ comment[0] }}</li>
                {% endfor %}
            </ul>
        </body>
        </html>
    ''', comments=comments)

if __name__ == "__main__":
    init_db()
    app.run(debug=False)
