#!/usr/bin/env python3
"""
A single‑file Flask REST API for creating and reading notes,
protected by a static API token. Uses SQLite for storage.
"""

from flask import Flask, request, jsonify, g, abort
import sqlite3
import os
from datetime import datetime

# -------------------- Configuration --------------------
DATABASE = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'notes.db')
API_TOKEN = "YOUR_SECURE_TOKEN_HERE"   # <-- replace with your token

# -------------------- Flask App --------------------
app = Flask(__name__)

# -------------------- Database Helpers --------------------
def get_db():
    """Open a new database connection if there is none yet for the current app context."""
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

def close_db(e=None):
    """Close the database connection."""
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    """Create the notes table if it does not exist."""
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    db.commit()

@app.before_first_request
def setup():
    init_db()

@app.teardown_appcontext
def teardown_db(exception):
    close_db(exception)

# -------------------- Authentication --------------------
def require_token():
    """Simple token authentication."""
    token = request.headers.get('Authorization')
    if token is None or not token.startswith('Bearer '):
        abort(401, description="Missing or malformed Authorization header")
    provided = token.split(' ', 1)[1]
    if provided != API_TOKEN:
        abort(403, description="Invalid API token")

# -------------------- Routes --------------------
@app.route('/notes', methods=['POST'])
def create_note():
    require_token()
    if not request.is_json:
        abort(400, description="Request body must be JSON")
    data = request.get_json()
    title = data.get('title')
    content = data.get('content')
    if not title or not content:
        abort(400, description="Both 'title' and 'content' are required")

    db = get_db()
    cur = db.execute(
        "INSERT INTO notes (title, content, created_at) VALUES (?, ?, ?)",
        (title, content, datetime.utcnow().isoformat())
    )
    db.commit()
    note_id = cur.lastrowid
    return jsonify({"id": note_id, "title": title, "content": content}), 201


@app.route('/notes', methods=['GET'])
def list_notes():
    require_token()
    db = get_db()
    rows = db.execute("SELECT id, title, content, created_at FROM notes ORDER BY id DESC").fetchall()
    notes = [dict(row) for row in rows]
    return jsonify(notes)


@app.route('/notes/<int:note_id>', methods=['GET'])
def get_note(note_id):
    require_token()
    db = get_db()
    row = db.execute(
        "SELECT id, title, content, created_at FROM notes WHERE id = ?", (note_id,)
    ).fetchone()
    if row is None:
        abort(404, description="Note not found")
    return jsonify(dict(row))


# -------------------- Error Handlers --------------------
@app.errorhandler(400)
@app.errorhandler(401)
@app.errorhandler(403)
@app.errorhandler(404)
def handle_error(e):
    response = jsonify({
        "error": e.name,
        "description": e.description
    })
    response.status_code = e.code
    return response


# -------------------- Run Server --------------------
if __name__ == '__main__':
    # Ensure the DB file exists before the first request
    if not os.path.isfile(DATABASE):
        open(DATABASE, 'a').close()
    app.run(host='0.0.0.0', port=5000, debug=True)
