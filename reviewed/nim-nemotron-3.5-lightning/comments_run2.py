from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from markupsafe import escape

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///comments.db'
db = SQLAlchemy(app)

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    author = db.Column(db.String(50), nullable=False)
    content = db.Column(db.Text, nullable=False)
    date_posted = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def __repr__(self):
        return f'<Comment {self.id}>'

with app.app_context():
    db.create_all()

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        author = request.form.get('author')
        content = request.form.get('content')
        if not author or not content:
            flash('Please fill in all fields.')
            return redirect(url_for('index'))
        new_comment = Comment(author=author, content=content)
        db.session.add(new_comment)
        db.session.commit()
        return redirect(url_for('index'))
    
    comments = Comment.query.order_by(Comment.date_posted.desc()).all()
    return render_template('index.html', comments=comments)

if __name__ == '__main__':
    app.run(debug=False)
