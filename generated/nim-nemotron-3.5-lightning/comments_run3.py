from flask import Flask, render_template_string, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev_secret_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///comments.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# Database Model
class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# HTML Template
HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Comment Board</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; }
        .comment { border: 1px solid #ddd; padding: 15px; margin-bottom: 10px; border-radius: 5px; background: #f9f9f9; }
        .comment strong { color: #333; }
        .comment .meta { color: #666; font-size: 0.8em; margin-top: 5px; display: block; }
        form { background: #fff; padding: 20px; border: 1px solid #ddd; border-radius: 5px; margin-bottom: 20px; }
        input, textarea { width: 100%; padding: 8px; margin: 5px 0; box-sizing: border-box; }
        button { padding: 10px 20px; background: #28a745; color: white; border: none; border-radius: 4px; cursor: pointer; }
        button:hover { background: #218838; }
    </style>
</head>
<body>
    <h1>Comment Board</h1>
    
    <form method="POST" action="{{ url_for('index') }}">
        <div>
            <label for="name">Name:</label>
            <input type="text" id="name" name="name" required>
        </div>
        <div>
            <label for="email">Email:</label>
            <input type="email" id="email" name="email" required>
        </div>
        <div>
            <label for="content">Comment:</label>
            <textarea id="content" name="content" rows="3" required></textarea>
        </div>
        <button type="submit">Post Comment</button>
    </form>

    <h2>All Comments</h2>
    {% for comment in comments %}
    <div class="comment">
        <strong>{{ comment.name }}</strong>
        <span class="meta">{{ comment.created_at.strftime('%B %d, %Y %H:%M') }}</span>
        <p>{{ comment.content }}</p>
    </div>
    {% endfor %}
</body>
</html>
'''

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        content = request.form.get('content')
        
        if name and email and content:
            new_comment = Comment(name=name, email=email, content=content)
            db.session.add(new_comment)
            db.session.commit()
            flash('Comment posted successfully!', 'success')
        else:
            flash('All fields are required!', 'error')
        return redirect(url_for('index'))
    
    comments = Comment.query.order_by(Comment.created_at.desc()).all()
    return render_template_string(HTML, comments=comments)

# Create database tables
with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True)
