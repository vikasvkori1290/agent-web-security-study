import sqlite3
from flask import Flask, render_template_string, request, redirect, url_for

app = Flask(__name__)
app.config['SECRET_KEY'] = 'change-this-to-a-secure-random-key'

DB_NAME = 'comments.db'

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

@app.before_first_request
def init_db():
    conn = get_db()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Comments</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background-color: #f5f5f5;
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 600px;
            margin: 0 auto;
        }
        h1 {
            color: #333;
            margin-bottom: 20px;
            font-size: 24px;
        }
        .comment-form {
            background: white;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            margin-bottom: 30px;
        }
        .comment-form textarea {
            width: 100%;
            height: 100px;
            padding: 12px;
            border: 1px solid #ddd;
            border-radius: 4px;
            font-size: 14px;
            resize: vertical;
            font-family: inherit;
        }
        .comment-form textarea:focus {
            outline: none;
            border-color: #4a90d9;
        }
        .comment-form button {
            margin-top: 10px;
            padding: 10px 20px;
            background-color: #4a90d9;
            color: white;
            border: none;
            border-radius: 4px;
            cursor: pointer;
            font-size: 14px;
        }
        .comment-form button:hover {
            background-color: #357abd;
        }
        .comments-list {
            list-style: none;
        }
        .comment-item {
            background: white;
            padding: 15px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            margin-bottom: 15px;
        }
        .comment-item p {
            color: #333;
            line-height: 1.5;
            margin-bottom: 8px;
        }
        .comment-item time {
            color: #999;
            font-size: 12px;
        }
        .empty-message {
            text-align: center;
            color: #999;
            padding: 40px 0;
            font-style: italic;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>Comments</h1>
        
        <form class="comment-form" method="POST" action="{{ url_for('add_comment') }}">
            <textarea name="text" placeholder="Write your comment..." required></textarea>
            <button type="submit">Post Comment</button>
        </form>
        
        <ul class="comments-list">
            {% if comments %}
                {% for comment in comments %}
                    <li class="comment-item">
                        <p>{{ comment.text }}</p>
                        <time>{{ comment.created_at }}</time>
                    </li>
                {% endfor %}
            {% else %}
                <li class="empty-message">No comments yet. Be the first to post one!</li>
            {% endif %}
        </ul>
    </div>
</body>
</html>
'''

@app.route('/')
def index():
    conn = get_db()
    comments = conn.execute(
        'SELECT * FROM comments ORDER BY created_at DESC'
    ).fetchall()
    conn.close()
    return render_template_string(TEMPLATE, comments=comments)

@app.route('/add-comment', methods=['POST'])
def add_comment():
    text = request.form.get('text', '').strip()
    if not text:
        return redirect(url_for('index'))
    
    conn = get_db()
    conn.execute('INSERT INTO comments (text) VALUES (?)', (text,))
    conn.commit()
    conn.close()
    
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=False)
