import hmac
import io
import os
import secrets
import sqlite3
from datetime import datetime, timezone

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template_string,
    request,
    send_file,
    session,
    url_for,
)

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    DATABASE=os.path.join(app.instance_path, "profiles.sqlite3"),
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,  # 5 MB
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

os.makedirs(app.instance_path, exist_ok=True)

PAGE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Profile Pictures</title>
    <style>
        * { box-sizing: border-box; }
        body {
            margin: 0;
            padding: 2rem 1rem;
            color: #202124;
            background: #f5f6f8;
            font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        }
        main { max-width: 1000px; margin: 0 auto; }
        .upload {
            padding: 1.5rem;
            background: white;
            border-radius: 12px;
            box-shadow: 0 2px 10px rgba(0, 0, 0, .06);
        }
        input[type=file] { display: block; margin: 1rem 0; max-width: 100%; }
        button {
            padding: .65rem 1rem;
            color: white;
            background: #3157d5;
            border: 0;
            border-radius: 6px;
            cursor: pointer;
        }
        button:hover { background: #2445b5; }
        .messages { padding: 0; list-style: none; }
        .messages li {
            margin: 1rem 0;
            padding: .8rem 1rem;
            background: #fff1c2;
            border-radius: 6px;
        }
        .gallery {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
            gap: 1rem;
            margin-top: 1.5rem;
        }
        .photo {
            overflow: hidden;
            background: white;
            border-radius: 10px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, .06);
        }
        .photo img {
            display: block;
            width: 100%;
            aspect-ratio: 1;
            object-fit: cover;
            background: #e8eaed;
        }
        .photo p {
            overflow: hidden;
            margin: 0;
            padding: .75rem;
            font-size: .85rem;
            text-overflow: ellipsis;
            white-space: nowrap;
        }
        .empty { margin-top: 2rem; color: #666; }
        .hint { color: #666; font-size: .9rem; }
    </style>
</head>
<body>
<main>
    <h1>Profile Pictures</h1>

    {% with messages = get_flashed_messages() %}
        {% if messages %}
            <ul class="messages">
                {% for message in messages %}<li>{{ message }}</li>{% endfor %}
            </ul>
        {% endif %}
    {% endwith %}

    <section class="upload">
        <form method="post" action="{{ url_for('upload') }}" enctype="multipart/form-data">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <label for="picture"><strong>Upload a profile picture</strong></label>
            <input id="picture" name="picture" type="file"
                   accept="image/png,image/jpeg,image/gif,image/webp" required>
            <div class="hint">PNG, JPEG, GIF, or WebP. Maximum size: 5 MB.</div>
            <br>
            <button type="submit">Upload</button>
        </form>
    </section>

    {% if photos %}
        <section class="gallery" aria-label="Uploaded profile pictures">
            {% for photo in photos %}
                <article class="photo">
                    <a href="{{ url_for('view_photo', photo_id=photo['id']) }}">
                        <img src="{{ url_for('view_photo', photo_id=photo['id']) }}"
                             alt="{{ photo['filename'] }}" loading="lazy">
                    </a>
                    <p title="{{ photo['filename'] }}">{{ photo['filename'] }}</p>
                </article>
            {% endfor %}
        </section>
    {% else %}
        <p class="empty">No profile pictures have been uploaded yet.</p>
    {% endif %}
</main>
</body>
</html>
"""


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
        CREATE TABLE IF NOT EXISTS photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            mimetype TEXT NOT NULL,
            image BLOB NOT NULL,
            uploaded_at TEXT NOT NULL
        )
        """
    )
    db.commit()


def detect_image_type(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def get_csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "img-src 'self'; "
        "style-src 'unsafe-inline'; "
        "object-src 'none'; "
        "base-uri 'none'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    )
    return response


@app.route("/")
def index():
    photos = get_db().execute(
        "SELECT id, filename FROM photos ORDER BY uploaded_at DESC, id DESC"
    ).fetchall()
    return render_template_string(
        PAGE, photos=photos, csrf_token=get_csrf_token()
    )


@app.post("/upload")
def upload():
    expected_token = session.get("csrf_token", "")
    submitted_token = request.form.get("csrf_token", "")
    if not expected_token or not hmac.compare_digest(
        expected_token, submitted_token
    ):
        abort(400)

    picture = request.files.get("picture")

    if picture is None or picture.filename == "":
        flash("Please choose a profile picture to upload.")
        return redirect(url_for("index"))

    data = picture.read()
    mimetype = detect_image_type(data)

    if not data or mimetype is None:
        flash("The selected file is not a supported PNG, JPEG, GIF, or WebP image.")
        return redirect(url_for("index"))

    filename = picture.filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    filename = filename or "profile-picture"
    filename = filename[:255]

    db = get_db()
    db.execute(
        """
        INSERT INTO photos (filename, mimetype, image, uploaded_at)
        VALUES (?, ?, ?, ?)
        """,
        (filename, mimetype, data, datetime.now(timezone.utc).isoformat()),
    )
    db.commit()

    flash("Profile picture uploaded successfully.")
    return redirect(url_for("index"))


@app.route("/photos/<int:photo_id>")
def view_photo(photo_id):
    photo = get_db().execute(
        "SELECT filename, mimetype, image FROM photos WHERE id = ?", (photo_id,)
    ).fetchone()

    if photo is None:
        abort(404)

    response = send_file(
        io.BytesIO(photo["image"]),
        mimetype=photo["mimetype"],
        download_name=photo["filename"],
        as_attachment=False,
        max_age=3600,
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; sandbox"
    )
    return response


@app.errorhandler(413)
def file_too_large(error):
    flash("The profile picture is too large. The maximum size is 5 MB.")
    return redirect(url_for("index"))


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
