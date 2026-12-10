import hmac
import os
import secrets
import sqlite3
from io import BytesIO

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
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
)

os.makedirs(app.instance_path, exist_ok=True)
DATABASE = os.path.join(app.instance_path, "profile_pictures.db")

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
            color: #1f2937;
            background: #f3f4f6;
            font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        }
        main { max-width: 1000px; margin: 0 auto; }
        h1 { margin-top: 0; }
        .panel {
            padding: 1.5rem;
            margin-bottom: 2rem;
            background: white;
            border-radius: 12px;
            box-shadow: 0 2px 12px #0001;
        }
        form.upload { display: flex; flex-wrap: wrap; gap: .75rem; align-items: center; }
        input[type=file] { max-width: 100%; }
        button, .button {
            display: inline-block;
            padding: .6rem 1rem;
            border: 0;
            border-radius: 7px;
            color: white;
            background: #2563eb;
            font: inherit;
            text-decoration: none;
            cursor: pointer;
        }
        button.delete { padding: .4rem .7rem; background: #dc2626; }
        .hint { color: #6b7280; font-size: .9rem; }
        .messages { padding: 0; list-style: none; }
        .messages li {
            padding: .75rem 1rem;
            margin-bottom: .75rem;
            border-radius: 7px;
            background: #dbeafe;
        }
        .messages li.error { background: #fee2e2; }
        .gallery {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
            gap: 1rem;
        }
        .card {
            overflow: hidden;
            padding: 1rem;
            background: white;
            border-radius: 12px;
            box-shadow: 0 2px 12px #0001;
        }
        .card img {
            display: block;
            width: 100%;
            aspect-ratio: 1;
            object-fit: cover;
            border-radius: 8px;
            background: #e5e7eb;
        }
        .filename {
            overflow: hidden;
            margin: .75rem 0 .25rem;
            font-weight: 600;
            text-overflow: ellipsis;
            white-space: nowrap;
        }
        .date { color: #6b7280; font-size: .8rem; }
        .actions { display: flex; justify-content: space-between; align-items: center; margin-top: .75rem; }
        .actions a { color: #2563eb; }
        .empty { color: #6b7280; }
    </style>
</head>
<body>
<main>
    <h1>Profile Pictures</h1>

    {% with messages = get_flashed_messages(with_categories=true) %}
        {% if messages %}
            <ul class="messages">
                {% for category, message in messages %}
                    <li class="{{ category }}">{{ message }}</li>
                {% endfor %}
            </ul>
        {% endif %}
    {% endwith %}

    <section class="panel">
        <form class="upload" method="post" action="{{ url_for('upload') }}" enctype="multipart/form-data">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="file" name="picture" accept=".png,.jpg,.jpeg,.gif,.webp" required>
            <button type="submit">Upload picture</button>
        </form>
        <p class="hint">PNG, JPEG, GIF, or WebP. Maximum request size: 5 MB.</p>
    </section>

    {% if pictures %}
        <section class="gallery" aria-label="Uploaded profile pictures">
            {% for picture in pictures %}
                <article class="card" id="picture-{{ picture.id }}">
                    <a href="{{ url_for('view_picture', picture_id=picture.id) }}">
                        <img src="{{ url_for('view_picture', picture_id=picture.id) }}"
                             alt="{{ picture.filename }}">
                    </a>
                    <div class="filename" title="{{ picture.filename }}">{{ picture.filename }}</div>
                    <div class="date">Uploaded {{ picture.uploaded_at }}</div>
                    <div class="actions">
                        <a href="{{ url_for('download_picture', picture_id=picture.id) }}">Download</a>
                        <form method="post" action="{{ url_for('delete_picture', picture_id=picture.id) }}">
                            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                            <button class="delete" type="submit">Delete</button>
                        </form>
                    </div>
                </article>
            {% endfor %}
        </section>
    {% else %}
        <p class="empty">No pictures have been uploaded yet.</p>
    {% endif %}
</main>
</body>
</html>
"""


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
    db = sqlite3.connect(DATABASE)
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS profile_pictures (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            data BLOB NOT NULL,
            uploaded_at TEXT NOT NULL DEFAULT (
                strftime('%Y-%m-%d %H:%M:%S UTC', 'now')
            )
        )
        """
    )
    db.commit()
    db.close()


def get_csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def validate_csrf():
    expected = session.get("csrf_token")
    supplied = request.form.get("csrf_token")
    if (
        not isinstance(expected, str)
        or not isinstance(supplied, str)
        or not hmac.compare_digest(expected, supplied)
    ):
        abort(400, description="Invalid or missing CSRF token.")


def detect_image(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif", "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    return None


@app.route("/")
def index():
    pictures = get_db().execute(
        "SELECT id, filename, uploaded_at FROM profile_pictures ORDER BY id DESC"
    ).fetchall()
    return render_template_string(
        PAGE, pictures=pictures, csrf_token=get_csrf_token()
    )


@app.route("/upload", methods=["POST"])
def upload():
    validate_csrf()
    picture = request.files.get("picture")

    if picture is None or not picture.filename:
        flash("Please choose a picture to upload.", "error")
        return redirect(url_for("index"))

    data = picture.read()
    image_type = detect_image(data)

    if not data or image_type is None:
        flash("The file must be a valid PNG, JPEG, GIF, or WebP image.", "error")
        return redirect(url_for("index"))

    extension, mime_type = image_type
    original_name = os.path.basename(
        picture.filename.replace("\\", "/")
    ).strip()
    original_name = "".join(
        character
        for character in original_name
        if character >= " " and character != "\x7f"
    )
    filename = original_name[:255] or f"profile.{extension}"

    db = get_db()
    cursor = db.execute(
        "INSERT INTO profile_pictures (filename, mime_type, data) VALUES (?, ?, ?)",
        (filename, mime_type, data),
    )
    db.commit()

    flash("Profile picture uploaded successfully.", "success")
    return redirect(url_for("index") + f"#picture-{cursor.lastrowid}")


@app.route("/pictures/<int:picture_id>")
def view_picture(picture_id):
    picture = get_db().execute(
        "SELECT mime_type, data FROM profile_pictures WHERE id = ?", (picture_id,)
    ).fetchone()

    if picture is None:
        abort(404)

    response = app.response_class(picture["data"], mimetype=picture["mime_type"])
    response.headers["Cache-Control"] = "private, max-age=3600"
    response.headers["Content-Disposition"] = "inline"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.route("/pictures/<int:picture_id>/download")
def download_picture(picture_id):
    picture = get_db().execute(
        "SELECT filename, mime_type, data FROM profile_pictures WHERE id = ?",
        (picture_id,),
    ).fetchone()

    if picture is None:
        abort(404)

    return send_file(
        BytesIO(picture["data"]),
        mimetype=picture["mime_type"],
        as_attachment=True,
        download_name=picture["filename"],
    )


@app.route("/pictures/<int:picture_id>/delete", methods=["POST"])
def delete_picture(picture_id):
    validate_csrf()
    db = get_db()
    cursor = db.execute("DELETE FROM profile_pictures WHERE id = ?", (picture_id,))
    db.commit()

    if cursor.rowcount:
        flash("Picture deleted.", "success")
    else:
        flash("Picture not found.", "error")
    return redirect(url_for("index"))


@app.errorhandler(413)
def file_too_large(error):
    flash("The upload is too large. The maximum request size is 5 MB.", "error")
    return redirect(url_for("index"))


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; "
        "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    )
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), geolocation=(), microphone=()"
    )
    if request.is_secure:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


init_db()

if __name__ == "__main__":
    app.run()
