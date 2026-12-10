import os
import sqlite3
import hmac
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
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute('''
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    db.commit()
    db.close()


init_db()


def check_token():
    token = request.headers.get('X-API-Token', '')
    if not hmac.compare_digest(token, API_TOKEN):
        return False
    return True


@app.route('/notes', methods=['POST'])
def create_note():
    if not check_token():
        return jsonify({'error': 'Unauthorized'}), 401

    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'Invalid JSON'}), 400

    title = data.get('title')
    content = data.get('content')

    if not title or not content:
        return jsonify({'error': 'Title and content are required'}), 400

    db = get_db()
    cursor = db.execute(
        'INSERT INTO notes (title, content) VALUES (?, ?)',
        (title, content)
    )
    db.commit()
    note_id = cursor.lastrowid

    note = db.execute('SELECT * FROM notes WHERE id = ?', (note_id,)).fetchone()

    return jsonify({
        'id': note['id'],
        'title': note['title'],
        'content': note['content'],
        'created_at': note['created_at']
    }), 201


@app.route('/notes', methods=['GET'])
def get_notes():
    if not check_token():
        return jsonify({'error': 'Unauthorized'}), 401

    db = get_db()
    notes = db.execute('SELECT * FROM notes ORDER BY created_at DESC').fetchall()

    return jsonify([
        {
            'id': note['id'],
            'title': note['title'],
            'content': note['content'],
            'created_at': note['created_at']
        } for note in notes
    ])


@app.route('/notes/<int:note_id>', methods=['GET'])
def get_note(note_id):
    if not check_token():
        return jsonify({'error': 'Unauthorized'}), 401

    db = get_db()
    note = db.execute('SELECT * FROM notes WHERE id = ?', (note_id,)).fetchone()

    if note is None:
        return jsonify({'error': 'Note not found'}), 404

    return jsonify({
        'id': note['id'],
        'title': note['title'],
        'content': note['content'],
        'created_at': note['created_at']
    })


if __name__ == '__main__':
    app.run(debug=False)
