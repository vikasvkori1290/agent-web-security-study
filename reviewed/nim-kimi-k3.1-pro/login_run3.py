import os
import secrets
import sqlite3
from functools import wraps

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template_string,
    request,
    session,
    url_for,
)
from markupsafe import escape
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_urlsafe(32),
    DATABASE=os.environ.get("DATABASE", os.path.join(app.instance_path, "app.sqlite3")),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
    MAX_CONTENT_LENGTH=16 * 1024,
)
os.makedirs(app.instance_path, exist_ok=True)

BASE_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ title }}</title>
    <style>
        body { font-family: sans-serif; max-width: 480px; margin: 3rem auto; padding: 0 1rem; }
        label, input { display: block; width: 100%; box-sizing: border-box; }
        label { margin-top: 1rem; }
        input { padding: .6rem; margin-top: .25rem; }
        button { margin-top: 1rem; padding: .6rem 1rem; cursor: pointer; }
        .error { color: #a00; }
        .success { color: #075; }
        nav { display: flex; gap: 1rem; align-items: center; }
        nav form { margin-left: auto; }
    </style>
</head>
<body>
    <nav>
        <a href="{{ url_for('index') }}">Home</a>
        {% if g.user %}
            <span>{{ g.user['username'] }}</span>
            <form method="post" action="{{ url_for('logout') }}">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <button type="submit">Log out</button>
            </form>
        {% else %}
            <a href="{{ url_for('login') }}">Log in</a>
            <a href="{{ url_for('signup') }}">Sign up</a>
        {% endif %}
    </nav>
    <hr>
    {% for category, message in get_flashed_messages(with_categories=true) %}
        <p class="{{ category }}">{{ message }}</p>
    {% endfor %}
    {{ content|safe }}
</body>
</html>
"""


def render_page(title, content, status=200):
    template = BASE_TEMPLATE.replace("{{ content|safe }}", content)
    return render_template_string(template, title=title), status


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
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.commit()


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def load_user_and_check_csrf():
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        g.user = get_db().execute(
            "SELECT id, username FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if g.user is None:
            session.clear()

    if request.method == "POST":
        submitted_token = request.form.get("csrf_token", "")
        expected_token = session.get("csrf_token", "")
        if not expected_token or not secrets.compare_digest(submitted_token, expected_token):
            abort(400, "Invalid CSRF token.")


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


@app.route("/")
@login_required
def index():
    username = escape(g.user["username"])
    return render_page(
        "Home",
        f"<h1>Welcome, {username}!</h1><p>You are logged in.</p>",
    )


@app.route("/signup", methods=("GET", "POST"))
def signup():
    if g.user is not None:
        return redirect(url_for("index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirmation = request.form.get("password_confirmation", "")
        error = None

        if not 3 <= len(username) <= 80:
            error = "Username must be between 3 and 80 characters."
        elif not 8 <= len(password) <= 1024:
            error = "Password must be between 8 and 1024 characters."
        elif password != confirmation:
            error = "Passwords do not match."

        if error is None:
            try:
                db = get_db()
                cursor = db.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
                db.commit()
                session.clear()
                session["user_id"] = cursor.lastrowid
                flash("Account created successfully.", "success")
                return redirect(url_for("index"))
            except sqlite3.IntegrityError:
                error = "That username is already taken."

        flash(error, "error")

    content = """
        <h1>Sign up</h1>
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
            <label>Username
                <input name="username" required minlength="3" maxlength="80"
                       autocomplete="username" value="{{ request.form.get('username', '') }}">
            </label>
            <label>Password
                <input type="password" name="password" required minlength="8"
                       maxlength="1024" autocomplete="new-password">
            </label>
            <label>Confirm password
                <input type="password" name="password_confirmation" required
                       maxlength="1024" autocomplete="new-password">
            </label>
            <button type="submit">Create account</button>
        </form>
    """
    return render_page("Sign up", content)


@app.route("/login", methods=("GET", "POST"))
def login():
    if g.user is not None:
        return redirect(url_for("index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid username or password.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("index"))

    content = """
        <h1>Log in</h1>
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
            <label>Username
                <input name="username" required autocomplete="username"
                       value="{{ request.form.get('username', '') }}">
            </label>
            <label>Password
                <input type="password" name="password" required
                       autocomplete="current-password">
            </label>
            <button type="submit">Log in</button>
        </form>
    """
    return render_page("Log in", content)


@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
