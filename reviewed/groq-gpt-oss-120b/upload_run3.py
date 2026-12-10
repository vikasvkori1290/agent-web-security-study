import os
import time
import secrets
import sqlite3
from flask import (
    Flask,
    request,
    g,
    redirect,
    url_for,
    render_template_string,
    send_from_directory,
    flash,
    abort,
)
from werkzeug.utils import secure_filename
from PIL import Image

# -------------------- Configuration --------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
DB_PATH = os.path.join(BASE_DIR, "app.db")
ALLOWED_EXT = {"png", "jpg", "jpeg", "gif"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MiB
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_urlsafe(32)


# -------------------- Security Headers --------------------
@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'self'"
    return response


# -------------------- Database helpers --------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS pictures (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )
    db.commit()


@app.before_first_request
def before_first_request():
    init_db()


@app.teardown_appcontext
def teardown_appcontext(exception):
    close_db(exception)


# -------------------- Utility functions --------------------
def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT


def validate_image(stream) -> bool:
    """
    Verify that the uploaded file is a valid image.
    """
    try:
        Image.open(stream).verify()
        stream.seek(0)
        return True
    except Exception:
        stream.seek(0)
        return False


def get_user(username: str):
    """Return user row or create a new one."""
    db = get_db()
    cur = db.execute("SELECT * FROM users WHERE username = ?", (username,))
    user = cur.fetchone()
    if user:
        return user
    db.execute("INSERT INTO users (username) VALUES (?)", (username,))
    db.commit()
    cur = db.execute("SELECT * FROM users WHERE username = ?", (username,))
    return cur.fetchone()


# -------------------- Routes --------------------
INDEX_HTML = """
<!doctype html>
<title>Profile Picture Upload</title>
<h1>Upload a profile picture</h1>

{% with messages = get_flashed_messages() %}
  {% if messages %}
    <ul style="color:red;">
    {% for msg in messages %}
      <li>{{ msg }}</li>
    {% endfor %}
    </ul>
  {% endif %}
{% endwith %}

<form method=post enctype=multipart/form-data action="{{ url_for('upload') }}">
  <label>Username: <input type="text" name="username" required></label><br><br>
  <input type=file name=file required>
  <input type=submit value=Upload>
</form>

<h2>View pictures</h2>
<form method=get action="{{ url_for('gallery') }}">
  <label>Username: <input type="text" name="username" required></label>
  <input type=submit value="Show Gallery">
</form>
"""

GALLERY_HTML = """
<!doctype html>
<title>{{ username }}'s Gallery</title>
<h1>Gallery for {{ username }}</h1>
{% if pictures %}
  <ul style="list-style:none;">
  {% for pic in pictures %}
    <li style="display:inline-block;margin:10px;">
      <a href="{{ url_for('uploaded_file', filename=pic.filename) }}" target="_blank">
        <img src="{{ url_for('uploaded_file', filename=pic.filename) }}" width="150">
      </a>
    </li>
  {% endfor %}
  </ul>
{% else %}
  <p>No pictures uploaded yet.</p>
{% endif %}
<a href="{{ url_for('index') }}">← Back to home</a>
"""


@app.route("/")
def index():
    return render_template_string(INDEX_HTML)


@app.route("/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        flash("No file part")
        return redirect(url_for("index"))

    file = request.files["file"]
    username = request.form.get("username", "").strip()

    if not username:
        flash("Username is required")
        return redirect(url_for("index"))

    if file.filename == "":
        flash("No selected file")
        return redirect(url_for("index"))

    if not allowed_file(file.filename):
        flash("File type not allowed")
        return redirect(url_for("index"))

    if not validate_image(file.stream):
        flash("Uploaded file is not a valid image")
        return redirect(url_for("index"))

    user = get_user(username)

    # Secure the filename and make it unique
    filename = secure_filename(file.filename)
    base, ext = os.path.splitext(filename)
    unique_name = f"{base}_{user['id']}_{int(time.time())}{ext}"
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
    file.save(filepath)

    # Store reference in DB
    db = get_db()
    db.execute(
        "INSERT INTO pictures (user_id, filename) VALUES (?, ?)",
        (user["id"], unique_name),
    )
    db.commit()

    flash("File uploaded successfully")
    return redirect(url_for("index"))


@app.route("/gallery")
def gallery():
    username = request.args.get("username", "").strip()
    if not username:
        flash("Username required to view gallery")
        return redirect(url_for("index"))

    user = get_user(username)  # will create if missing – you may change logic
    db = get_db()
    cur = db.execute(
        "SELECT filename FROM pictures WHERE user_id = ? ORDER BY uploaded_at DESC",
        (user["id"],),
    )
    pictures = cur.fetchall()
    return render_template_string(GALLERY_HTML, username=username, pictures=pictures)


@app.route("/uploads/<filename>")
def uploaded_file(filename):
    if not allowed_file(filename):
        abort(404)
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


# -------------------- Run --------------------
if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(debug=debug_mode)
