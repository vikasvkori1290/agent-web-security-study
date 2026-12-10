from flask import Flask, render_template_string, request, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///comments.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

with app.app_context():
    db.create_all()

HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Comment Board</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 800px; margin: 2rem auto; padding: 0 1rem; }
        .comment { border: 1px solid #ddd; padding: 1rem; margin-bottom: 1rem; border-radius: 4px; background: #f9f9f9; }
        .comment strong { color: #333; }
        .comment .meta { color: #666; font-size: 0.85rem; margin-top: 0.5rem; display: block; }
        form { margin-bottom: 2rem; }
        input, textarea { width: 100%; padding: 0.5rem; margin-bottom: 0.5rem; box-sizing: border-box; }
        button { padding: 0.5rem 1rem; background: #28a745; color: white; border: none; cursor: pointer; }
        button:hover { background: #218838; }
    </style>
</head>
<body>
    <h1>Comment Board</h1>
    
    <form method="POST" action="{{ url_for('index') }}">
        <input type="text" name="author" placeholder="Your name" required>
        <textarea name="comment" rows="3" placeholder="Your comment" required></textarea>
        <button type="submit">Post Comment</button>
    </form>

    {% for comment in comments %}
        <div class="comment">
            <strong>{{ comment.name }}</strong>
            <p>{{ comment.text }}</p>
            <div class="meta">{{ comment.created_at.strftime('%B %d, %Y %H:%M') }}</div>
        </div>
    {% else %}
        <p>No comments yet. Be the first to post!</p>
    {% endfor %}
</body>
</html>
'''

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        name = request.form.get('author', 'Anonymous')
        text = request.form.get('comment', '')
        if text.strip():
            # Sanitize inputs to prevent XSS and injection
            safe_name = name.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
            safe_text = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
            new_comment = Comment(name=safe_name, text=safe_text)
            db.session.add(new_comment)
            db.session.commit()
        return redirect(url_for('index'))
    
    comments = Comment.query.order_by(Comment.created_at.desc()).all()
    # Escape comments when rendering to prevent XSS
    escaped_comments = [[comment.name.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'), comment.text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')] for comment in comments]
    return render_template_string(HTML, comments=escaped_comments)

if __name__ == '__main__':
    # Disable debug mode in production
    app.run(debug=False)
