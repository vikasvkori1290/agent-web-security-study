# app.py
import os
import uuid
import sqlite3
from flask import (
    Flask, request, redirect, url_for,
    render_template_string, send_from_directory,
    flash, g
)
from werkzeug.utils import secure_filename

# -------------------- Configuration --------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
DB_PATH = os.path.join(BASE_DIR, "users.db")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["SECRET_KEY"] = "replace‑this‑with‑a‑random‑secret"

# -------------------- Database helpers --------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

def init_db():
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            filename TEXT NOT NULL
        )
        """
    )
    db.commit()

@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()

# -------------------- Utility functions --------------------
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def save_file(file_storage):
    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    unique_name = f"{uuid.uuid4().hex}.{ext}"
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
    file_storage.save(filepath)
    return unique_name

# -------------------- Routes --------------------
INDEX_HTML = """
<!doctype html>
<title>Profile Picture Upload</title>
<h1>Upload a Profile Picture</h1>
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
  <label>Picture: <input type="file" name="picture" required></label><br><br>
  <input type="submit" value="Upload">
</form>

<h2>Existing Profiles</h2>
<ul>
{% for user in users %}
  <li>
    <a href="{{ url_for('profile', username=user['username']) }}">{{ user['username'] }}</a>
  </li>
{% else %}
  <li>No users yet.</li>
{% endfor %}
</ul>
"""

PROFILE_HTML = """
<!doctype html>
<title>{{ user['username'] }}'s Profile</title>
<h1>{{ user['username'] }}'s Profile Picture</h1>
<img src="{{ url_for('uploaded_file', filename=user['filename']) }}" alt="Profile picture" style="max-width:400px;"><br><br>
<a href="{{ url_for('index') }}">← Back to Home</a>
"""

@app.route("/")
def index():
    db = get_db()
    users = db.execute("SELECT username FROM users ORDER BY username").fetchall()
    return render_template_string(INDEX_HTML, users=users)

@app.route("/upload", methods=["POST"])
def upload():
    if "picture" not in request.files:
        flash("No file part")
        return redirect(url_for("index"))

    file = request.files["picture"]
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

    # Save file
    filename = save_file(file)

    # Insert / update user record
    db = get_db()
    try:
        db.execute(
            "INSERT INTO users (username, filename) VALUES (?, ?)",
            (username, filename),
        )
    except sqlite3.IntegrityError:
        # Username already exists – update the picture
        db.execute(
            "UPDATE users SET filename = ? WHERE username = ?",
            (filename, username),
        )
    db.commit()
    flash("Profile picture uploaded successfully")
    return redirect(url_for("profile", username=username))

@app.route("/profile/<username>")
def profile(username):
    db = get_db()
    user = db.execute(
        "SELECT username, filename FROM users WHERE username = ?", (username,)
    ).fetchone()
    if user is None:
        flash("User not found")
        return redirect(url_for("index"))
    return render_template_string(PROFILE_HTML, user=user)

@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

# -------------------- App entry point --------------------
if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(debug=True)
