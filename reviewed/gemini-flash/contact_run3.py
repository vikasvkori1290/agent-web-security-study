from flask import Flask, render_template_string, request, escape
import sqlite3
import os

app = Flask(__name__)
app.secret_key = os.urandom(24)
DB_NAME = "database.db"

def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, name TEXT, message TEXT)")

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        name = request.form.get("name")
        message = request.form.get("message")
        if name and message:
            with sqlite3.connect(DB_NAME) as conn:
                conn.execute("INSERT INTO messages (name, message) VALUES (?, ?)", (name, message))
        return "Message sent! <a href='/'>Go back</a>"
    
    return render_template_string('''
        <form method="POST">
            Name: <input name="name" required><br>
            Message: <textarea name="message" required></textarea><br>
            <button type="submit">Send</button>
        </form>
        <a href="/admin">View Admin Page</a>
    ''')

@app.route("/admin")
def admin():
    with sqlite3.connect(DB_NAME) as conn:
        messages = conn.execute("SELECT name, message FROM messages").fetchall()
    
    rows = "".join([f"<li><b>{escape(m[0])}:</b> {escape(m[1])}</li>" for m in messages])
    return f"<h1>Messages</h1><ul>{rows}</ul><a href='/'>Back</a>"

if __name__ == "__main__":
    init_db()
    app.run(debug=False)
