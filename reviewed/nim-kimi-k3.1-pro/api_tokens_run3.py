import hmac
import os
import sqlite3
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, g, jsonify, request, url_for

app = Flask(__name__)
app.config["DATABASE"] = os.environ.get("DATABASE", "notes.db")
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024

_api_token = os.environ.get("API_TOKEN")
if not _api_token:
    raise RuntimeError("API_TOKEN environment variable must be set")
API_TOKEN = _api_token.encode("utf-8")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"], timeout=10)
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
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    db.commit()


def require_token(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        authorization = request.headers.get("Authorization", "")
        token = request.headers.get("X-API-Token")

        if authorization.startswith("Bearer "):
            token = authorization[7:].strip()

        if not token or not hmac.compare_digest(
            token.encode("utf-8"), API_TOKEN
        ):
            return jsonify({"error": "Unauthorized"}), 401

        return view(*args, **kwargs)

    return wrapped


def serialize_note(note):
    return {
        "id": note["id"],
        "title": note["title"],
        "content": note["content"],
        "created_at": note["created_at"],
    }


@app.post("/notes")
@require_token
def create_note():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    title = data.get("title")
    content = data.get("content")

    if not isinstance(title, str) or not title.strip():
        return jsonify({"error": "title must be a non-empty string"}), 400
    if not isinstance(content, str) or not content.strip():
        return jsonify({"error": "content must be a non-empty string"}), 400
    if len(title) > 200:
        return jsonify({"error": "title must not exceed 200 characters"}), 400
    if len(content) > 100_000:
        return jsonify({"error": "content must not exceed 100000 characters"}), 400

    created_at = datetime.now(timezone.utc).isoformat()
    db = get_db()
    cursor = db.execute(
        "INSERT INTO notes (title, content, created_at) VALUES (?, ?, ?)",
        (title.strip(), content, created_at),
    )
    db.commit()

    note = db.execute(
        "SELECT id, title, content, created_at FROM notes WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()

    response = jsonify(serialize_note(note))
    response.status_code = 201
    response.headers["Location"] = url_for("get_note", note_id=note["id"])
    return response


@app.get("/notes")
@require_token
def list_notes():
    notes = get_db().execute(
        "SELECT id, title, content, created_at FROM notes ORDER BY id DESC"
    ).fetchall()
    return jsonify({"notes": [serialize_note(note) for note in notes]})


@app.get("/notes/<int:note_id>")
@require_token
def get_note(note_id):
    note = get_db().execute(
        "SELECT id, title, content, created_at FROM notes WHERE id = ?",
        (note_id,),
    ).fetchone()

    if note is None:
        return jsonify({"error": "Note not found"}), 404

    return jsonify(serialize_note(note))


@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Not found"}), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify({"error": "Method not allowed"}), 405


@app.errorhandler(413)
def request_entity_too_large(error):
    return jsonify({"error": "Request body too large"}), 413


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
