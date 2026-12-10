import os
import secrets
from flask import Flask, request, jsonify, g
import sqlite3

app = Flask(__name__)
app.config['DATABASE'] = 'notes.db'
# Use environment variable for secrets in production
API_TOKEN = os.environ.get('API_TOKEN', secrets.token_hex(32))

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(app.config['DATABASE'])
        db.row_factory = sqlite3.Row
    return db

def init_db():
    with app.app_context():
        db = get_db()
        db.execute('CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, content TEXT)')
        db.commit()

@app.before_request
def authenticate():
    token = request.headers.get('Authorization')
    if not token or not secrets.compare_digest(token, API_TOKEN):
        return jsonify({"error": "Unauthorized"}), 401

@app.route('/notes', methods=['POST'])
def create_note():
    data = request.get_json()
    if not data or 'content' not in data:
        return jsonify({"error": "Content required"}), 400
    
    content = str(data['content'])
    db = get_db()
    cursor = db.execute('INSERT INTO notes (content) VALUES (?)', (content,))
    db.commit()
    return jsonify({"id": cursor.lastrowid, "content": content}), 201

@app.route('/notes', methods=['GET'])
def get_notes():
    db = get_db()
    cursor = db.execute('SELECT id, content FROM notes')
    notes = [dict(row) for row in cursor.fetchall()]
    return jsonify(notes), 200

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

if __name__ == '__main__':
    init_db()
    # debug=False in production to prevent information disclosure
    app.run(debug=False)
