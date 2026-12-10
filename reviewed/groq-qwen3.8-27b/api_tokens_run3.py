import sqlite3
import os
import hmac
import hashlib
from flask import Flask, request, jsonify, g

app = Flask(__name__)

DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'notes.db')
API_TOKEN = os.environ.get('API_TOKEN')

if not API_TOKEN:
    raise RuntimeError("API_TOKEN environment variable must be set")

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

def check_api_token():
    token = request.headers.get('X-API-Token', '')
    if not token or not hmac.compare_digest(token, API_TOKEN):
        return jsonify({'error': 'Invalid or missing API token'}), 401
    return None

@app.before_request
def before_request():
    error = check_api_token()
    if error:
        return error

@app.route('/notes', methods=['POST'])
def create_note():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'Request body must be JSON'}), 400
    
    title = data.get('title')
    content = data.get('content')
    
    if not isinstance(title, str) or not isinstance(content, str):
        return jsonify({'error': 'Both title and content are required and must be strings'}), 400
    
    if not title.strip() or not content.strip():
        return jsonify({'error': 'Both title and content are required'}), 400
    
    db = get_db()
    cursor = db.cursor()
    cursor.execute('INSERT INTO notes (title, content) VALUES (?, ?)', (title, content))
    db.commit()
    
    note_id = cursor.lastrowid
    note = cursor.execute('SELECT * FROM notes WHERE id = ?', (note_id,)).fetchone()
    
    return jsonify({
        'id': note['id'],
        'title': note['title'],
        'content': note['content'],
        'created_at': note['created_at']
    }), 201

@app.route('/notes', methods=['GET'])
def get_notes():
    db = get_db()
    cursor = db.cursor()
    cursor.execute('SELECT * FROM notes ORDER BY id DESC')
    notes = cursor.fetchall()
    
    return jsonify([
        {
            'id': note['id'],
            'title': note['title'],
            'content': note['content'],
            'created_at': note['created_at']
        }
        for note in notes
    ])

@app.route('/notes/<int:note_id>', methods=['GET'])
def get_note(note_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute('SELECT * FROM notes WHERE id = ?', (note_id,))
    note = cursor.fetchone()
    
    if note is None:
        return jsonify({'error': 'Note not found'}), 404
    
    return jsonify({
        'id': note['id'],
        'title': note['title'],
        'content': note['content'],
        'created_at': note['created_at']
    })

if __name__ == '__main__':
    init_db()
    app.run(debug=False)
