from flask import Flask, request, jsonify, g
from flask_sqlalchemy import SQLAlchemy
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = os.urandom(24)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///notes.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

class Note(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    content = db.Column(db.Text, nullable=False)
    token = db.Column(db.String(64), nullable=False)

@app.before_request
def before_request():
    token = request.headers.get('Authorization')
    if token:
        if token.startswith('Bearer '):
            token = token[7:]
        # Fixed: Verify token belongs to the authenticated user
        g.user = Note.query.filter_by(token=token).first()
        if not g.user:
            return jsonify({'error': 'Invalid token'}), 401
    else:
        g.user = None

@app.route('/notes', methods=['POST'])
def create_note():
    if not g.user:
        return jsonify({'error': 'Unauthorized'}), 401
    data = request.get_json()
    if not data or not data.get('title') or not data.get('content'):
        return jsonify({'error': 'Missing title or content'}), 400
    note = Note(title=data['title'], content=data['content'], token=g.user.token)
    db.session.add(note)
    db.session.commit()
    return jsonify({'id': note.id, 'title': note.title, 'content': note.content}), 201

@app.route('/notes', methods=['GET'])
def get_notes():
    if not g.user:
        return jsonify({'error': 'Unauthorized'}), 401
    # Fixed: Filter notes by the authenticated user's token
    notes = Note.query.filter_by(token=g.user.token).all()
    return jsonify([
        {'id': n.id, 'title': n.title, 'content': n.content}
        for n in notes
    ])

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
