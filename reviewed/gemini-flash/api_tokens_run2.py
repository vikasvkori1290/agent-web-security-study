import sqlite3
import secrets
import os
from flask import Flask, request, jsonify, g
from functools import wraps

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(32))
DATABASE = 'notes.db'
API_TOKEN = os.environ.get('API_TOKEN', 'secret-token-123')

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

def init_db():
    with app.app_context():
        db = get_db()
        db.execute('CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, content TEXT)')
        db.commit()

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def require_token(f):
    @wraps(f)
    def decorator(*args, **kwargs):
        token = request.headers.get('Authorization')
        if not token or token != f"Bearer {API_TOKEN}":
            return jsonify({"error": "Unauthorized"}), 401
        return f(*args, **kwargs)
    return decorator

@app.route('/notes', methods=['POST'])
@require_token
def create_note():
    data = request.get_json(silent=True)
    if not data or 'content' not in data:
        return jsonify({"error": "Content required"}), 400
    
    content = str(data['content'])
    db = get_db()
    cursor = db.execute('INSERT INTO notes (content) VALUES (?)', (content,))
    db.commit()
    return jsonify({"id": cursor.lastrowid, "content": content}), 201

@app.route('/notes', methods=['GET'])
@require_token
def get_notes():
    db = get_db()
    cursor = db.execute('SELECT id, content FROM notes')
    notes = [dict(row) for row in cursor.fetchall()]
    return jsonify(notes), 200

if __name__ == '__main__':
    init_db()
    app.run(debug=False)
