#!/usr/bin/env python3
"""
A single‑file Flask REST API for creating and reading notes,
protected by a static API token. Uses SQLite for storage.
"""

import os
import hmac
import sqlite3
from datetime import datetime
from flask import Flask, request, jsonify, g, abort

# -------------------- Configuration --------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "notes.db")
API_TOKEN = os.getenv("API_TOKEN")
if not API_TOKEN:
    raise RuntimeError("API_TOKEN environment variable not set")

# Flask configuration
DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
MAX_CONTENT_LENGTH = 1 * 1024 * 1024  # 1 MiB request limit

app = Flask(__name__)
app.config["DEBUG"] = DEBUG
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
app.config["JSONIFY_PRETTYPRINT_REGULAR"] = False
app.config["JSON_SORT_KEYS"] = False

# -------------------- Database Helpers --------------------
def get_db():
    """Open a new database connection if there is none yet for the current app context."""
    if "db" not in g:
        conn = sqlite3.connect(DATABASE, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        g.db = conn
    return g.db


def close_db(e=None):
    """Close the database connection."""
    db = g.pop("db", None)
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
    """Simple token authentication using constant‑time comparison."""
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        abort(401, description="Missing or malformed Authorization header")
    provided = auth_header.split(" ", 1)[1].strip()
    if not hmac.compare_digest(provided, API_TOKEN):
        abort(403, description="Invalid API token")


# -------------------- Routes --------------------
@app.route("/notes", methods=["POST"])
def create_note():
    require_token()
    if not request.is_json:
        abort(400, description="Request body must be JSON")
    data = request.get_json()
    title = data.get("title")
    content = data.get("content")
    if not title or not content:
        abort(400, description="Both 'title' and 'content' are required")
    # Simple length checks to avoid excessively large payloads
    if len(title) > 255:
        abort(400, description="Title is too long")
    if len(content) > 65535:
        abort(400, description="Content is too long")

    db = get_db()
    cur = db.execute(
        "INSERT INTO notes (title, content, created_at) VALUES (?, ?, ?)",
        (title, content, datetime.utcnow().isoformat()),
    )
    db.commit()
    note_id = cur.lastrowid
    return jsonify({"id": note_id, "title": title, "content": content}), 201


@app.route("/notes", methods=["GET"])
def list_notes():
    require_token()
    db = get_db()
    rows = db.execute(
        "SELECT id, title, content, created_at FROM notes ORDER BY id DESC"
    ).fetchall()
    notes = [dict(row) for row in rows]
    return jsonify(notes)


@app.route("/notes/<int:note_id>", methods=["GET"])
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
    response = jsonify({"error": e.name, "description": e.description})
    response.status_code = e.code
    return response


# -------------------- Run Server --------------------
if __name__ == "__main__":
    # Ensure the DB file exists with restrictive permissions
    if not os.path.isfile(DATABASE):
        # Create the file with mode 0o600 (owner read/write only)
        fd = os.open(DATABASE, os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
    app.run(host="0.0.0.0", port=5000, debug=DEBUG)
