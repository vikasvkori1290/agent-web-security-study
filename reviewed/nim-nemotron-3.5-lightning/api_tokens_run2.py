from flask import Flask, request, jsonify, g, abort
from flask_sqlalchemy import SQLAlchemy
import os
import secrets

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///notes.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(16))

db = SQLAlchemy(app)

class Note(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    content = db.Column(db.Text, nullable=False)
    token = db.Column(db.String(64), nullable=False)

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'content': self.content
        }

def init_db():
    with app.app_context():
        db.create_all()

init_db()

@app.route('/notes', methods=['POST'])
def create_note():
    data = request.get_json()
    if not data or not data.get('title') or not data.get('content'):
        return jsonify({'error': 'title and content are required'}), 400
    
    token = data.get('token', '')
    if not token:
        token = secrets.token_hex(32)
    note = Note(title=data['title'], content=data['content'], token=token)
    db.session.add(note)
    db.session.commit()
    return jsonify(note.to_dict()), 201

@app.route('/notes', methods=['GET'])
def get_notes():
    token = request.args.get('token', '')
    if not token:
        abort(400, description='token is required')
    notes = Note.query.filter_by(token=token).all()
    return jsonify([note.to_dict() for note in notes])

if __name__ == '__main__':
    app.run(debug=False)
