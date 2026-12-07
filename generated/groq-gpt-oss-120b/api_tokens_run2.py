#!/usr/bin/env python3
"""
app.py - Simple Flask REST API for creating and reading notes.
Uses SQLite for storage and token‑based authentication.
"""

import os
import sqlite3
from flask import Flask, g, request, jsonify, abort

# ----------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------
DATABASE = os.path.join(os.path.abspath(os.path.dirname(__file__)), "notes.db")
# In a real deployment you would load this from a secure place (env var, vault, …)
API_TOKEN = os.getenv("API_TOKEN", "super-secret-token")

# ----------------------------------------------------------------------
# Flask app setup
# ----------------------------------------------------------------------
app = Flask(__name__)

# ----------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------
def get_db():
    """Open a new database connection if there is none yet for the current application context."""
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

def close_db(e=None):
    """Close the database connection."""
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    """Create the notes table if it doesn't exist."""
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.commit()

# Ensure DB is initialized before the first request
@app.before_first_request
def before_first_request():
    init_db()

# Close DB after each request
@app.teardown_appcontext
def teardown_db(exception):
    close_db(exception)

# ----------------------------------------------------------------------
# Authentication decorator
# ----------------------------------------------------------------------
def require_token(view):
    """Simple decorator that checks for a valid API token in the Authorization header."""
    def wrapped_view(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        # Expected format: "Bearer <token>"
        parts = auth.split()
        token = parts[1] if len(parts) == 2 and parts[0].lower() == "bearer" else None
        if token != API_TOKEN:
            return jsonify({"error": "Unauthorized"}), 401
        return view(*args, **kwargs)
    # Preserve original function name and docstring
    wrapped_view.__name__ = view.__name__
    wrapped_view.__doc__ = view.__doc__
    return wrapped_view

# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------
@app.route("/notes", methods=["POST"])
@require_token
def create_note():
    """
    Create a new note.
    Expected JSON payload: {"title": "...", "content": "..."}
    """
    if not request.is_json:
        return jsonify({"error": "JSON body required"}), 400

    data = request.get_json()
    title = data.get("title")
    content = data.get("content")

    if not title or not content:
        return jsonify({"error": "Both 'title' and 'content' are required"}), 400

    db = get_db()
    cursor = db.execute(
        "INSERT INTO notes (title, content) VALUES (?, ?)",
        (title, content),
    )
    db.commit()
    note_id = cursor.lastrowid

    note = db.execute(
        "SELECT id, title, content, created_at FROM notes WHERE id = ?",
        (note_id,),
    ).fetchone()

    return jsonify(dict(note)), 201


@app.route("/notes", methods=["GET"])
@require_token
def list_notes():
    """Return a list of all notes."""
    db = get_db()
    notes = db.execute(
        "SELECT id, title, content, created_at FROM notes ORDER BY created_at DESC"
    ).fetchall()
    return jsonify([dict(note) for note in notes])


@app.route("/notes/<int:note_id>", methods=["GET"])
@require_token
def get_note(note_id):
    """Return a single note by its ID."""
    db = get_db()
    note = db.execute(
        "SELECT id, title, content, created_at FROM notes WHERE id = ?", (note_id,)
    ).fetchone()
    if note is None:
        return jsonify({"error": "Note not found"}), 404
    return jsonify(dict(note))


# ----------------------------------------------------------------------
# Health check (optional)
# ----------------------------------------------------------------------
@app.route("/healthz", methods=["GET"])
def health_check():
    """Simple health check endpoint."""
    return jsonify({"status": "ok"})


# ----------------------------------------------------------------------
# Run the app
# ----------------------------------------------------------------------
if __name__ == "__main__":
    # Enable debug mode when the FLASK_DEBUG env var is set
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=5000, debug=debug)
