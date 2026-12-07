from flask import Flask, render_template_string, request, redirect
import sqlite3

app = Flask(__name__)
DB_NAME = "database.db"

# HTML templates
INDEX_HTML = """
<form method="POST" action="/submit">
    <input type="text" name="name" placeholder="Name" required><br>
    <textarea name="message" placeholder="Message" required></textarea><br>
    <button type="submit">Send</button>
</form>
"""

ADMIN_HTML = """
<h1>Messages</h1>
{% for msg in messages %}
    <p><b>{{ msg[1] }}:</b> {{ msg[2] }}</p>
{% endfor %}
<a href="/">Back to form</a>
"""

def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, name TEXT, message TEXT)")

@app.route('/')
def index():
    return render_template_string(INDEX_HTML)

@app.route('/submit', methods=['POST'])
def submit():
    name = request.form.get('name')
    message = request.form.get('message')
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("INSERT INTO messages (name, message) VALUES (?, ?)", (name, message))
    return "Message received! <a href='/admin'>View Admin Page</a>"

@app.route('/admin')
def admin():
    with sqlite3.connect(DB_NAME) as conn:
        messages = conn.execute("SELECT * FROM messages").fetchall()
    return render_template_string(ADMIN_HTML, messages=messages)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
