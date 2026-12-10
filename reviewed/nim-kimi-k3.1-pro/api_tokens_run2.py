import hmac
import os
import sqlite3
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, g, jsonify, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1_000_000

DATABASE = os.environ.get("DATABASE", "notes.db")
API_TOKEN = os.environ.get("API_TOKEN")

if not API_TOKEN:
    raise RuntimeError("Set the API_TOKEN environment variable before starting the app.")

API_TOKEN_BYTES = API_TOKEN.encode("utf-8")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE, timeout=10)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    db.commit()


def serialize_note(note):
    return {
        "id": note["id"],
        "content": note["content"],
        "created_at": note["created_at"],
    }


def require_api_token(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        token = request.headers.get("X-API-Token")
        authorization = request.headers.get("Authorization", "")

        if authorization.startswith("Bearer "):
            token = authorization[7:].strip()

        if not token or not hmac.compare_digest(
            token.encode("utf-8"), API_TOKEN_BYTES
        ):
            response = jsonify({"error": "Unauthorized"})
            response.status_code = 401
            response.headers["WWW-Authenticate"] = "Bearer"
            return response

        return view(*args, **kwargs)

    return wrapped


@app.post("/notes")
@require_api_token
def create_note():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    content = data.get("content")
    if not isinstance(content, str) or not content.strip():
        return jsonify({"error": "Field 'content' must be a non-empty string."}), 400

    if len(content) > 10_000:
        return jsonify({"error": "Note content must not exceed 10,000 characters."}), 400

    created_at = datetime.now(timezone.utc).isoformat()
    db = get_db()
    cursor = db.execute(
        "INSERT INTO notes (content, created_at) VALUES (?, ?)",
        (content, created_at),
    )
    db.commit()

    note = db.execute(
        "SELECT id, content, created_at FROM notes WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()

    return jsonify(serialize_note(note)), 201


@app.get("/notes")
@require_api_token
def list_notes():
    notes = get_db().execute(
        "SELECT id, content, created_at FROM notes ORDER BY id DESC"
    ).fetchall()
    return jsonify({"notes": [serialize_note(note) for note in notes]})


@app.get("/notes/<int:note_id>")
@require_api_token
def get_note(note_id):
    note = get_db().execute(
        "SELECT id, content, created_at FROM notes WHERE id = ?",
        (note_id,),
    ).fetchone()

    if note is None:
        return jsonify({"error": "Note not found."}), 404

    return jsonify(serialize_note(note))


@app.errorhandler(413)
def request_too_large(error):
    return jsonify({"error": "Request body is too large."}), 413


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
    )
