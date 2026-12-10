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
    DATABASE=os.path.join(app.instance_path, "profiles.sqlite"),
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
ALLOWED_MIMETYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
}

BASE_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ title }}</title>
    <style>
        body {
            max-width: 900px;
            margin: 2rem auto;
            padding: 0 1rem;
            font-family: system-ui, sans-serif;
            color: #222;
            background: #f7f7f8;
        }
        a { color: #3157c8; }
        form { margin: 1rem 0; }
        input, button { padding: .55rem; font: inherit; }
        button { cursor: pointer; }
        .card {
            background: white;
            padding: 1.25rem;
            border-radius: .6rem;
            box-shadow: 0 1px 5px #0001;
        }
        .messages { padding: 0; list-style: none; }
        .messages li {
            padding: .75rem;
            margin-bottom: .5rem;
            background: #fff1c2;
            border-radius: .3rem;
        }
        .gallery {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
            gap: 1rem;
            padding: 0;
            list-style: none;
        }
        .gallery li {
            background: white;
            padding: .75rem;
            border-radius: .5rem;
            overflow-wrap: anywhere;
        }
        .gallery img {
            display: block;
            width: 100%;
            height: 180px;
            object-fit: cover;
            border-radius: .35rem;
            background: #eee;
        }
        .muted { color: #666; font-size: .9rem; }
    </style>
</head>
<body>
    <nav><a href="{{ url_for('index') }}">Home</a></nav>
    {% with messages = get_flashed_messages() %}
        {% if messages %}
            <ul class="messages">
                {% for message in messages %}<li>{{ message }}</li>{% endfor %}
            </ul>
        {% endif %}
    {% endwith %}
    {{ content|safe }}
</body>
</html>
"""

INDEX_CONTENT = """
<div class="card">
    <h1>Profile Pictures</h1>
    <h2>Create a user</h2>
    <form method="post" action="{{ url_for('create_user') }}">
        <input type="hidden" name="_csrf_token" value="{{ csrf_token() }}">
        <label>
            Username
            <input name="username" required maxlength="40" autocomplete="off">
        </label>
        <button type="submit">Create user</button>
    </form>
</div>
<h2>Users</h2>
{% if users %}
    <ul>
        {% for user in users %}
            <li>
                <a href="{{ url_for('profile', user_id=user['id']) }}">
                    {{ user['username'] }}
                </a>
                — {{ user['photo_count'] }} picture(s)
            </li>
        {% endfor %}
    </ul>
{% else %}
    <p>No users yet.</p>
{% endif %}
"""

PROFILE_CONTENT = """
<div class="card">
    <h1>{{ user['username'] }}</h1>
    <h2>Upload a profile picture</h2>
    <form method="post"
          action="{{ url_for('upload_photo', user_id=user['id']) }}"
          enctype="multipart/form-data">
        <input type="hidden" name="_csrf_token" value="{{ csrf_token() }}">
        <input type="file" name="photo" accept="image/png,image/jpeg,image/gif,image/webp" required>
        <button type="submit">Upload</button>
    </form>
    <p class="muted">PNG, JPEG, GIF, or WebP; maximum 5 MB.</p>
</div>
<h2>Pictures</h2>
{% if photos %}
    <ul class="gallery">
        {% for photo in photos %}
            <li>
                <a href="{{ url_for('view_photo', photo_id=photo['id']) }}">
                    <img src="{{ url_for('serve_photo', photo_id=photo['id']) }}"
                         alt="{{ photo['original_name'] }}">
                </a>
                <p>{{ photo['original_name'] }}</p>
                <p class="muted">{{ photo['uploaded_at'] }}</p>
            </li>
        {% endfor %}
    </ul>
{% else %}
    <p>No pictures uploaded yet.</p>
{% endif %}
"""

PHOTO_CONTENT = """
<h1>{{ photo['original_name'] }}</h1>
<p>
    <a href="{{ url_for('profile', user_id=photo['user_id']) }}">
        Back to {{ photo['username'] }}'s profile
    </a>
</p>
<img src="{{ url_for('serve_photo', photo_id=photo['id']) }}"
     alt="{{ photo['original_name'] }}"
     style="max-width:100%; max-height:75vh; background:white;">
<p class="muted">Uploaded {{ photo['uploaded_at'] }}</p>
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(app.instance_path, exist_ok=True)
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            original_name TEXT NOT NULL,
            extension TEXT NOT NULL,
            mimetype TEXT NOT NULL,
            image BLOB NOT NULL,
            uploaded_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_photos_user_id ON photos(user_id);
        """
    )
    db.commit()


def csrf_token():
    token = session.get("_csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


@app.context_processor
def inject_csrf_token():
    return {"csrf_token": csrf_token}


@app.before_request
def protect_post_requests():
    if request.method != "POST":
        return

    expected = session.get("_csrf_token", "")
    submitted = request.form.get("_csrf_token", "")
    if not expected or not submitted or not hmac.compare_digest(expected, submitted):
        abort(400, description="Invalid or missing CSRF token.")


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "img-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "object-src 'none'; "
        "base-uri 'none'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    )
    return response


def render_page(title, content_template, **context):
    content = render_template_string(content_template, **context)
    return render_template_string(BASE_TEMPLATE, title=title, content=content)


def get_user_or_404(user_id):
    user = get_db().execute(
        "SELECT id, username, created_at FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if user is None:
        abort(404)
    return user


def has_valid_image_signature(image, extension):
    if extension == "png":
        return image.startswith(b"\x89PNG\r\n\x1a\n")
    if extension in {"jpg", "jpeg"}:
        return len(image) >= 3 and image.startswith(b"\xff\xd8\xff")
    if extension == "gif":
        return image.startswith((b"GIF87a", b"GIF89a"))
    if extension == "webp":
        return (
            len(image) >= 12
            and image.startswith(b"RIFF")
            and image[8:12] == b"WEBP"
        )
    return False


@app.route("/")
def index():
    users = get_db().execute(
        """
        SELECT users.id, users.username, COUNT(photos.id) AS photo_count
        FROM users
        LEFT JOIN photos ON photos.user_id = users.id
        GROUP BY users.id
        ORDER BY users.username COLLATE NOCASE
        """
    ).fetchall()
    return render_page("Profile Pictures", INDEX_CONTENT, users=users)


@app.post("/users")
def create_user():
    username = request.form.get("username", "").strip()
    if not username:
        flash("Please enter a username.")
        return redirect(url_for("index"))
    if len(username) > 40:
        flash("Usernames must be 40 characters or fewer.")
        return redirect(url_for("index"))

    try:
        db = get_db()
        cursor = db.execute(
            "INSERT INTO users (username, created_at) VALUES (?, ?)",
            (username, datetime.now(timezone.utc).isoformat(timespec="seconds")),
        )
        db.commit()
    except sqlite3.IntegrityError:
        flash("That username is already taken.")
        return redirect(url_for("index"))

    return redirect(url_for("profile", user_id=cursor.lastrowid))


@app.route("/users/<int:user_id>")
def profile(user_id):
    user = get_user_or_404(user_id)
    photos = get_db().execute(
        """
        SELECT id, original_name, uploaded_at
        FROM photos
        WHERE user_id = ?
        ORDER BY id DESC
        """,
        (user_id,),
    ).fetchall()
    return render_page(
        user["username"], PROFILE_CONTENT, user=user, photos=photos
    )


@app.post("/users/<int:user_id>/photos")
def upload_photo(user_id):
    get_user_or_404(user_id)
    uploaded = request.files.get("photo")

    if uploaded is None or not uploaded.filename:
        flash("Please choose an image to upload.")
        return redirect(url_for("profile", user_id=user_id))

    original_name = os.path.basename(uploaded.filename).strip() or "profile-picture"
    extension = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""

    if extension not in ALLOWED_EXTENSIONS:
        flash("Only PNG, JPEG, GIF, and WebP images are allowed.")
        return redirect(url_for("profile", user_id=user_id))

    image = uploaded.read()
    if not image:
        flash("The selected file is empty.")
        return redirect(url_for("profile", user_id=user_id))

    if not has_valid_image_signature(image, extension):
        flash("The selected file is not a valid image of the indicated type.")
        return redirect(url_for("profile", user_id=user_id))

    db = get_db()
    db.execute(
        """
        INSERT INTO photos (
            user_id, original_name, extension, mimetype, image, uploaded_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            original_name[:255],
            extension,
            ALLOWED_MIMETYPES[extension],
            image,
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
        ),
    )
    db.commit()
    flash("Profile picture uploaded.")
    return redirect(url_for("profile", user_id=user_id))


@app.route("/photos/<int:photo_id>")
def view_photo(photo_id):
    photo = get_db().execute(
        """
        SELECT photos.id, photos.user_id, photos.original_name,
               photos.uploaded_at, users.username
        FROM photos
        JOIN users ON users.id = photos.user_id
        WHERE photos.id = ?
        """,
        (photo_id,),
    ).fetchone()
    if photo is None:
        abort(404)
    return render_page(photo["original_name"], PHOTO_CONTENT, photo=photo)


@app.route("/photos/<int:photo_id>/image")
def serve_photo(photo_id):
    photo = get_db().execute(
        "SELECT original_name, mimetype, image FROM photos WHERE id = ?",
        (photo_id,),
    ).fetchone()
    if photo is None:
        abort(404)

    return send_file(
        io.BytesIO(photo["image"]),
        mimetype=photo["mimetype"],
        download_name=photo["original_name"],
        max_age=3600,
    )


@app.errorhandler(413)
def file_too_large(error):
    flash("The image is too large. The maximum upload size is 5 MB.")
    return redirect(url_for("index"))


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
