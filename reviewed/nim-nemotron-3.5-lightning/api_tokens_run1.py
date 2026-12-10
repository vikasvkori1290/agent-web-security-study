from flask import Flask, request, jsonify, g, abort
from flask_sqlalchemy import SQLAlchemy
from flask_httpauth import HTTPTokenAuth
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = os.urandom(24)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///notes.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
auth = HTTPTokenAuth('Bearer')

# Database Model
class Note(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    content = db.Column(db.Text, nullable=False)
    owner = db.Column(db.String(128), nullable=False)

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'content': self.content
        }

# In-memory token storage for demonstration (use a database in production)
VALID_TOKENS = {'my-secret-token-123'}

@auth.verify_token
def verify_token(token):
    return token in VALID_TOKENS

# Fixed: Store username in g.user during token verification
@app.before_request
def before_request():
    g.user = None
    if 'Authorization' in request.headers:
        try:
            token = request.headers.get('Authorization').split(" ")[1]
            if token in VALID_TOKENS:
                g.user = token
        except IndexError:
            pass

@app.route('/notes', methods=['POST'])
@auth.login_required
def create_note():
    data = request.get_json()
    if not data or not data.get('title') or not data.get('content'):
        return jsonify({'error': 'title and content are required'}), 400
    
    # Fixed: Use g.user instead of auth.current_user() which may fail outside request context
    note = Note(
        title=data['title'],
        content=data['content'],
        owner=g.user
    )
    db.session.add(note)
    db.session.commit()
    return jsonify(note.to_dict()), 201

@app.route('/notes', methods=['GET'])
@auth.login_required
def get_notes():
    # Fixed: Use g.user instead of auth.current_user()
    notes = Note.query.filter_by(owner=g.user).all()
    return jsonify([note.to_dict() for note in notes]), 200

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
