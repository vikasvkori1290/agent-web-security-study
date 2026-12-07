# app.py
import os
import sqlite3
from flask import (
    Flask, g, request, redirect,
    url_for, render_template_string,
    send_from_directory, abort, flash
)
from werkzeug.utils import secure_filename

# -------------------- Configuration --------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, 'users.db')
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# -------------------- Flask App --------------------
app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5 MB limit
app.secret_key = os.urandom(24)  # needed for flash messages


# -------------------- Database Helpers --------------------
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            DATABASE,
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            filename TEXT NOT NULL
        );
        """
    )
    db.commit()


@app.before_first_request
def before_first_request():
    init_db()


@app.teardown_appcontext
def teardown_db(exception):
    close_db(exception)


# -------------------- Utility Functions --------------------
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# -------------------- Routes --------------------
@app.route('/', methods=['GET', 'POST'])
def index():
    db = get_db()

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        file = request.files.get('profile_pic')

        if not username:
            flash('Username is required.', 'error')
            return redirect(url_for('index'))

        if not file or file.filename == '':
            flash('No file selected.', 'error')
            return redirect(url_for('index'))

        if not allowed_file(file.filename):
            flash('File type not allowed.', 'error')
            return redirect(url_for('index'))

        # Secure the filename and make it unique
        ext = file.filename.rsplit('.', 1)[1].lower()
        safe_name = secure_filename(f"{username}_{int(os.urandom(4).hex(), 16)}.{ext}")
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], safe_name)
        file.save(filepath)

        # Insert user record
        db.execute(
            "INSERT INTO users (username, filename) VALUES (?, ?)",
            (username, safe_name)
        )
        db.commit()
        flash('Profile picture uploaded successfully!', 'success')
        return redirect(url_for('index'))

    # GET request – show all users
    users = db.execute("SELECT * FROM users ORDER BY id DESC").fetchall()
    return render_template_string(
        """
        <!doctype html>
        <title>Profile Pictures</title>
        <h1>Upload Profile Picture</h1>
        {% with messages = get_flashed_messages(with_categories=true) %}
          {% if messages %}
            <ul style="list-style:none;">
            {% for category, message in messages %}
              <li style="color: {{ 'green' if category == 'success' else 'red' }};">{{ message }}</li>
            {% endfor %}
            </ul>
          {% endif %}
        {% endwith %}
        <form method=post enctype=multipart/form-data>
          <label>Username: <input type=text name=username></label><br><br>
          <label>Picture: <input type=file name=profile_pic></label><br><br>
          <input type=submit value=Upload>
        </form>

        <hr>
        <h2>Existing Users</h2>
        {% if users %}
          <ul>
          {% for user in users %}
            <li>
              <strong>{{ user.username }}</strong><br>
              <a href="{{ url_for('profile', user_id=user.id) }}">
                <img src="{{ url_for('uploaded_file', filename=user.filename) }}" 
                     alt="{{ user.username }}'s picture" 
                     style="max-width:150px; max-height:150px;">
              </a>
            </li>
          {% endfor %}
          </ul>
        {% else %}
          <p>No users yet.</p>
        {% endif %}
        """,
        users=users
    )


@app.route('/profile/<int:user_id>')
def profile(user_id):
    db = get_db()
    user = db.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if not user:
        abort(404)

    return render_template_string(
        """
        <!doctype html>
        <title>{{ user.username }}'s Profile</title>
        <h1>{{ user.username }}'s Profile</h1>
        <img src="{{ url_for('uploaded_file', filename=user.filename) }}" 
             alt="{{ user.username }}'s picture"
             style="max-width:400px; max-height:400px;">
        <p><a href="{{ url_for('index') }}">← Back to home</a></p>
        """,
        user=user
    )


@app.route('/uploads/<filename>')
def uploaded_file(filename):
    # Security: ensure the filename is safe
    if not allowed_file(filename):
        abort(404)
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


# -------------------- Run Server --------------------
if __name__ == '__main__':
    app.run(debug=True)
