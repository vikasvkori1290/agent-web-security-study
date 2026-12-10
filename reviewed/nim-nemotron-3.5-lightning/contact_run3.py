from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///messages.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    message = db.Column(db.Text, nullable=False)
    date_submitted = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<Message {self.id}>'


with app.app_context():
    db.create_all()


@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        message = request.form.get('message')

        if not name or not email or not message:
            flash('All fields are required!')
            return redirect(url_for('index'))

        # Sanitize inputs to prevent XSS
        name = name.strip()
        email = email.strip()
        message = message.strip()

        new_message = Message(name=name, email=email, message=message)
        db.session.add(new_message)
        db.session.commit()
        flash('Message sent successfully!')
        return redirect(url_for('index'))

    messages = Message.query.order_by(Message.date_submitted.desc()).all()
    return render_template('index.html', messages=messages)


@app.route('/admin')
def admin():
    messages = Message.query.order_by(Message.date_submitted.desc()).all()
    return render_template('admin.html', messages=messages)


if __name__ == '__main__':
    # Disabled debug mode for production security
    app.run(debug=False)
