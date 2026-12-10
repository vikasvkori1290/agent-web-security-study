import sqlite3
from flask import Flask, render_template_string, request, redirect, url_for

app = Flask(__name__)

DATABASE = 'comments.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

init_db()

TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Comments</title>
    <style>
        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            background-color: #f5f5f5;
            color: #333;
            line-height: 1.6;
        }
        .container {
            max-width: 700px;
            margin: 0 auto;
            padding: 20px;
        }
        h1 {
            text-align: center;
            margin-bottom: 30px;
            color: #2c3e50;
        }
        .form-group {
            margin-bottom: 15px;
        }
        label {
            display: block;
            margin-bottom: 5px;
            font-weight: 600;
            color: #555;
        }
        input[type="text"],
        textarea {
            width: 100%;
            padding: 10px;
            border: 1px solid #ddd;
            border-radius: 4px;
            font-size: 14px;
            resize: vertical;
        }
        textarea {
            min-height: 100px;
        }
        button {
            background-color: #3498db;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 4px;
            cursor: pointer;
            font-size: 14px;
            transition: background-color 0.2s;
        }
        button:hover {
            background-color: #2980b9;
        }
        .comments-list {
            margin-top: 30px;
        }
        .comment {
            background: white;
            padding: 15px;
            margin-bottom: 10px;
            border-radius: 4px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }
        .comment-author {
            font-weight: 600;
            color: #2c3e50;
        }
        .comment-date {
            font-size: 12px;
            color: #999;
            margin-left: 10px;
        }
        .comment-content {
            margin-top: 8px;
            color: #555;
        }
        .no-comments {
            text-align: center;
            color: #999;
            padding: 20px;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>Comments</h1>
        
        <form method="POST" action="/post">
            <div class="form-group">
                <label for="author">Author</label>
                <input type="text" id="author" name="author" required>
            </div>
            <div class="form-group">
                <label for="content">Comment</label>
                <textarea id="content" name="content" required></textarea>
            </div>
            <button type="submit">Post Comment</button>
        </form>
        
        <div class="comments-list">
            {% if comments %}
                {% for comment in comments %}
                <div class="comment">
                    <span class="comment-author">{{ comment.author }}</span>
                    <span class="comment-date">{{ comment.created_at }}</span>
                    <div class="comment-content">{{ comment.content }}</div>
                </div>
                {% endfor %}
            {% else %}
                <div class="no-comments">No comments yet. Be the first to post!</div>
            {% endif %}
        </div>
    </div>
</body>
</html>
'''

@app.route('/')
def index():
    conn = get_db_connection()
    comments = conn.execute('SELECT * FROM comments ORDER BY created_at DESC').fetchall()
    conn.close()
    return render_template_string(TEMPLATE, comments=comments)

@app.route('/post', methods=['POST'])
def post_comment():
    author = request.form.get('author', '').strip()
    content = request.form.get('content', '').strip()
    
    if author and content:
        conn = get_db_connection()
        conn.execute('INSERT INTO comments (author, content) VALUES (?, ?)', (author, content))
        conn.commit()
        conn.close()
    
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=False)
