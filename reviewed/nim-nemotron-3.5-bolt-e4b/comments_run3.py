from flask import Flask, render_template, request, redirect, url_for
import sqlite3
import os

app = Flask(__name__)
DATABASE = 'comments.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute("CREATE TABLE IF NOT EXISTS comments (id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.commit()
    conn.close()

# Ensure database file exists and is initialized
if not os.path.exists(DATABASE):
    with app.app_context():
        init_db()

@app.route('/')
def index():
    conn = get_db_connection()
    comments = conn.execute('SELECT * FROM comments ORDER BY created_at DESC').fetchall()
    conn.close()
    return render_template('index.html', comments=comments)

@app.route('/add', methods=['POST'])
def add_comment():
    content = request.form.get('content')
    # Basic sanitation/validation: ensure content is not empty and strip potentially harmful characters if needed, though parameterized queries handle SQL injection.
    if content and len(content.strip()) > 0:
        conn = get_db_connection()
        # Parameterized query prevents SQL Injection
        conn.execute("INSERT INTO comments (content) VALUES (?)", (content.strip(),))
        conn.commit()
        conn.close()
    return redirect(url_for('index'))

if __name__ == '__main__':
    # Disable debug=True in production environments
    app.run(debug=False)
