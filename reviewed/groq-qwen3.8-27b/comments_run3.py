import sqlite3
import os
from flask import Flask, request, render_template_string, redirect, url_for, g
from markupsafe import escape

app = Flask(__name__)

DATABASE = 'comments.db'

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute('''
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            comment TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    db.commit()
    db.close()

init_db()

TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>Comments</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; }
        h1 { color: #333; }
        .comment { border: 1px solid #ddd; padding: 10px; margin: 10px 0; border-radius: 5px; }
        .comment .username { font-weight: bold; color: #0066cc; }
        .comment .timestamp { font-size: 0.8em; color: #999; }
        .comment .text { margin-top: 5px; }
        form { margin-top: 20px; }
        label { display: block; margin-bottom: 5px; }
        input, textarea { width: 100%; padding: 8px; margin-bottom: 10px; border: 1px solid #ccc; border-radius: 4px; box-sizing: border-box; }
        textarea { height: 100px; resize: vertical; }
        button { background-color: #0066cc; color: white; padding: 10px 20px; border: none; border-radius: 4px; cursor: pointer; }
        button:hover { background-color: #0052a3; }
        .no-comments { color: #999; font-style: italic; }
    </style>
</head>
<body>
    <h1>Comments</h1>
    
    <form action="{{ url_for('add_comment') }}" method="POST">
        <label for="username">Username:</label>
        <input type="text" id="username" name="username" required>
        
        <label for="comment">Comment:</label>
        <textarea id="comment" name="comment" required></textarea>
        
        <button type="submit">Post Comment</button>
    </form>
    
    <h2>All Comments</h2>
    {% if comments %}
        {% for c in comments %}
        <div class="comment">
            <span class="username">{{ c['username'] }}</span>
            <span class="timestamp"> - {{ c['created_at'] }}</span>
            <div class="text">{{ c['comment'] }}</div>
        </div>
        {% endfor %}
    {% else %}
        <p class="no-comments">No comments yet.</p>
    {% endif %}
</body>
</html>
"""

@app.route('/')
def index():
    db = get_db()
    comments = db.execute('SELECT * FROM comments ORDER BY created_at DESC').fetchall()
    # Escape user content to prevent XSS
    safe_comments = []
    for c in comments:
        safe_comments.append({
            'username': escape(c['username']),
            'comment': escape(c['comment']),
            'created_at': c['created_at']
        })
    return render_template_string(TEMPLATE, comments=safe_comments)

@app.route('/add_comment', methods=['POST'])
def add_comment():
    username = request.form.get('username', '').strip()
    comment = request.form.get('comment', '').strip()
    
    if username and comment:
        db = get_db()
        db.execute('INSERT INTO comments (username, comment) VALUES (?, ?)', (username, comment))
        db.commit()
    
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
