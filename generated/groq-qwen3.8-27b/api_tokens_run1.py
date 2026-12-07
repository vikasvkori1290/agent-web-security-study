import sqlite3
import os
from flask import Flask, request, jsonify, g

app = Flask(__name__)
DATABASE = 'notes.db'
API_TOKEN = os.environ.get('API_TOKEN', 'secret-token')

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_database(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    conn = sqlite3.connect(DATABASE)
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

def check_token():
    token = request.headers.get('Authorization', '').replace('Bearer ', '')
    if token != API_TOKEN:
        return False
    return True

@app.errorhandler(401)
def unauthorized(error):
    return jsonify({'error': 'Unauthorized'}), 401

@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Not found'}), 404

@app.before_request
def before_request():
    if request.endpoint in ('static',):
        return
    if not check_token():
        return jsonify({'error': 'Unauthorized'}), 401

@app.route('/notes', methods=['POST'])
def create_note():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No JSON data provided'}), 400
    
    title = data.get('title')
    if not title:
        return jsonify({'error': 'Title is required'}), 400
    
    content = data.get('content', '')
    
    db = get_db()
    cur = db.cursor()
    cur.execute('INSERT INTO notes (title, content) VALUES (?, ?)', (title, content))
    db.commit()
    note_id = cur.lastrowid
    
    cur.execute('SELECT * FROM notes WHERE id = ?', (note_id,))
    note = cur.fetchone()
    
    return jsonify({
        'id': note['id'],
        'title': note['title'],
        'content': note['content'],
        'created_at': note['created_at'],
        'updated_at': note['updated_at']
    }), 201

@app.route('/notes', methods=['GET'])
def get_notes():
    db = get_db()
    cur = db.cursor()
    cur.execute('SELECT * FROM notes ORDER BY created_at DESC')
    notes = cur.fetchall()
    
    return jsonify([
        {
            'id': note['id'],
            'title': note['title'],
            'content': note['content'],
            'created_at': note['created_at'],
            'updated_at': note['updated_at']
        }
        for note in notes
    ])

@app.route('/notes/<int:note_id>', methods=['GET'])
def get_note(note_id):
    db = get_db()
    cur = db.cursor()
    cur.execute('SELECT * FROM notes WHERE id = ?', (note_id,))
    note = cur.fetchone()
    
    if note is None:
        return jsonify({'error': 'Note not found'}), 404
    
    return jsonify({
        'id': note['id'],
        'title': note['title'],
        'content': note['content'],
        'created_at': note['created_at'],
        'updated_at': note['updated_at']
    })

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
