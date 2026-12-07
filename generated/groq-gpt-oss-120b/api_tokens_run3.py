# app.py
import os
import sqlite3
from datetime import datetime
from flask import Flask, g, request, jsonify, abort

app = Flask(__name__)

# ----------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "notes.db")
# Set your secret token here (or via the NOTE_API_TOKEN env var)
API_TOKEN = os.getenv("NOTE_API_TOKEN", "change-me-to-a-strong-token")

# ----------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------
def get_db():
    """Open a new database connection if there is none yet for the current app context."""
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
    """Create the notes table."""
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    db.commit()

@app.teardown_appcontext
def teardown_db(exception):
    close_db(exception)

# ----------------------------------------------------------------------
# Authentication
# ----------------------------------------------------------------------
def check_auth():
    """Validate the API token sent via the Authorization header."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        abort(401, description="Missing or malformed Authorization header")
    token = auth_header.split(" ", 1)[1]
    if token != API_TOKEN:
        abort(401, description="Invalid API token")

def require_auth(view):
    """Decorator to protect routes with token authentication."""
    def wrapper(*args, **kwargs):
        check_auth()
        return view(*args, **kwargs)
    wrapper.__name__ = view.__name__
    return wrapper

# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------
@app.route("/notes", methods=["POST"])
@require_auth
def create_note():
    """Create a new note."""
    if not request.is_json:
        abort(400, description="Request body must be JSON")
    data = request.get_json()
    title = data.get("title")
    content = data.get("content")
    if not title or not content:
        abort(400, description="Both 'title' and 'content' are required")

    db = get_db()
    cur = db.execute(
        "INSERT INTO notes (title, content, created_at) VALUES (?, ?, ?)",
        (title, content, datetime.utcnow().isoformat()),
    )
    db.commit()
    note_id = cur.lastrowid
    return jsonify({"id": note_id, "title": title, "content": content}), 201


@app.route("/notes", methods=["GET"])
@require_auth
def list_notes():
    """Return all notes."""
    db = get_db()
    rows = db.execute("SELECT id, title, content, created_at FROM notes ORDER BY id DESC").fetchall()
    notes = [
        {
            "id": row["id"],
            "title": row["title"],
            "content": row["content"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]
    return jsonify(notes)


@app.route("/notes/<int:note_id>", methods=["GET"])
@require_auth
def get_note(note_id):
    """Return a single note by its ID."""
    db = get_db()
    row = db.execute(
        "SELECT id, title, content, created_at FROM notes WHERE id = ?", (note_id,)
    ).fetchone()
    if row is None:
        abort(404, description="Note not found")
    note = {
        "id": row["id"],
        "title": row["title"],
        "content": row["content"],
        "created_at": row["created_at"],
    }
    return jsonify(note)


# ----------------------------------------------------------------------
# CLI command to initialise the DB
# ----------------------------------------------------------------------
@app.cli.command("init-db")
def init_db_command():
    """Create the database tables."""
    init_db()
    print("Initialized the database.")


# ----------------------------------------------------------------------
# Entry point
# ----------------------------------------------------------------------
if __name__ == "__main__":
    # Ensure DB exists before the first request
    with app.app_context():
        init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
