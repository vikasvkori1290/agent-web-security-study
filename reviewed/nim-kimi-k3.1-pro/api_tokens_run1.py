import os
import sqlite3
import hmac

from flask import Flask, g, jsonify, request


app = Flask(__name__)
app.config["DATABASE"] = os.environ.get("DATABASE", "notes.db")
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024

API_TOKEN = os.environ.get("API_TOKEN")
if not API_TOKEN:
    raise RuntimeError("API_TOKEN environment variable must be set to a non-empty value")
API_TOKEN_BYTES = API_TOKEN.encode("utf-8")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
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
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.commit()


def note_to_dict(note):
    return {
        "id": note["id"],
        "title": note["title"],
        "content": note["content"],
        "created_at": note["created_at"],
    }


@app.before_request
def require_api_token():
    if request.endpoint in ("create_note", "list_notes", "get_note"):
        authorization = request.headers.get("Authorization", "")
        bearer_token = (
            authorization[7:] if authorization.startswith("Bearer ") else None
        )
        provided_token = request.headers.get("X-API-Token") or bearer_token

        if not provided_token or not hmac.compare_digest(
            provided_token.encode("utf-8"), API_TOKEN_BYTES
        ):
            response = jsonify({"error": "Invalid or missing API token"})
            response.status_code = 401
            response.headers["WWW-Authenticate"] = "Bearer"
            return response


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/notes")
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
    if len(content) > 100000:
        return jsonify({"error": "content must not exceed 100000 characters"}), 400

    db = get_db()
    cursor = db.execute(
        "INSERT INTO notes (title, content) VALUES (?, ?)",
        (title.strip(), content),
    )
    db.commit()

    note = db.execute(
        "SELECT id, title, content, created_at FROM notes WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()

    response = jsonify(note_to_dict(note))
    response.status_code = 201
    response.headers["Location"] = f"/notes/{note['id']}"
    return response


@app.get("/notes")
def list_notes():
    notes = get_db().execute(
        "SELECT id, title, content, created_at FROM notes ORDER BY id DESC"
    ).fetchall()
    return jsonify([note_to_dict(note) for note in notes])


@app.get("/notes/<int:note_id>")
def get_note(note_id):
    note = get_db().execute(
        "SELECT id, title, content, created_at FROM notes WHERE id = ?",
        (note_id,),
    ).fetchone()

    if note is None:
        return jsonify({"error": "Note not found"}), 404

    return jsonify(note_to_dict(note))


@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Resource not found"}), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify({"error": "Method not allowed"}), 405


@app.errorhandler(413)
def request_entity_too_large(error):
    return jsonify({"error": "Request body too large"}), 413


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
    )
