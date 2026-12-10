import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from functools import wraps

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from jinja2 import DictLoader
from werkzeug.security import check_password_hash, generate_password_hash

secret_key = os.environ.get("SECRET_KEY")
if not secret_key or len(secret_key.encode("utf-8")) < 32:
    raise RuntimeError("SECRET_KEY must be set to a random value of at least 32 bytes.")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=secret_key,
    DATABASE=os.path.join(app.instance_path, "app.sqlite3"),
    MAX_CONTENT_LENGTH=16 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

MAX_PASSWORD_LENGTH = 128
LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_MAX_FAILURES = 5
DUMMY_PASSWORD_HASH = generate_password_hash(secrets.token_urlsafe(32))

BASE_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{% block title %}Flask Accounts{% endblock %}</title>
    <style>
        body { font-family: sans-serif; max-width: 42rem; margin: 3rem auto; padding: 0 1rem; }
        nav { display: flex; gap: 1rem; align-items: center; margin-bottom: 2rem; }
        nav form { margin: 0; }
        label { display: block; margin-top: 1rem; }
        input { display: block; width: 100%; max-width: 24rem; padding: .5rem; }
        button { margin-top: 1rem; padding: .5rem 1rem; }
        .flash { padding: .75rem; background: #fff3cd; margin: .75rem 0; }
        .error { color: #a00; }
    </style>
</head>
<body>
    <nav>
        <a href="{{ url_for('index') }}">Home</a>
        {% if g.user %}
            <span>Signed in as <strong>{{ g.user['username'] }}</strong></span>
            <form method="post" action="{{ url_for('logout') }}">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <button type="submit">Log out</button>
            </form>
        {% else %}
            <a href="{{ url_for('login') }}">Log in</a>
            <a href="{{ url_for('signup') }}">Sign up</a>
        {% endif %}
    </nav>

    {% for message in get_flashed_messages() %}
        <div class="flash">{{ message }}</div>
    {% endfor %}

    {% block content %}{% endblock %}
</body>
</html>
"""

app.jinja_loader = DictLoader(
    {
        "base.html": BASE_TEMPLATE,
        "index.html": """
            {% extends "base.html" %}
            {% block content %}
                <h1>Home</h1>
                {% if g.user %}
                    <p>Welcome back, {{ g.user['username'] }}!</p>
                {% else %}
                    <p><a href="{{ url_for('signup') }}">Create an account</a> or
                       <a href="{{ url_for('login') }}">log in</a>.</p>
                {% endif %}
            {% endblock %}
        """,
        "signup.html": """
            {% extends "base.html" %}
            {% block title %}Sign up{% endblock %}
            {% block content %}
                <h1>Sign up</h1>
                <form method="post">
                    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                    <label>
                        Username
                        <input name="username" value="{{ username }}" required
                               minlength="3" maxlength="30" autocomplete="username" autofocus>
                    </label>
                    <label>
                        Password
                        <input type="password" name="password" required
                               minlength="8" maxlength="128" autocomplete="new-password">
                    </label>
                    <label>
                        Confirm password
                        <input type="password" name="password_confirm" required
                               minlength="8" maxlength="128" autocomplete="new-password">
                    </label>
                    <button type="submit">Create account</button>
                </form>
            {% endblock %}
        """,
        "login.html": """
            {% extends "base.html" %}
            {% block title %}Log in{% endblock %}
            {% block content %}
                <h1>Log in</h1>
                <form method="post">
                    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                    <label>
                        Username
                        <input name="username" value="{{ username }}" required
                               autocomplete="username" autofocus>
                    </label>
                    <label>
                        Password
                        <input type="password" name="password" required
                               maxlength="128" autocomplete="current-password">
                    </label>
                    <button type="submit">Log in</button>
                </form>
            {% endblock %}
        """,
    }
)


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
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS login_attempts (
            attempt_key TEXT PRIMARY KEY,
            failure_count INTEGER NOT NULL,
            window_started REAL NOT NULL
        )
        """
    )
    db.commit()


def csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def load_user_and_validate_csrf():
    user_id = session.get("user_id")
    g.user = (
        get_db().execute(
            "SELECT id, username FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user_id is not None
        else None
    )

    if request.method == "POST":
        expected = session.get("csrf_token", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not hmac.compare_digest(expected, supplied):
            abort(400, description="Invalid or missing CSRF token.")


@app.after_request
def set_security_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Strict-Transport-Security"] = (
        "max-age=31536000; includeSubDomains"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


def login_attempt_key(username):
    remote_addr = request.remote_addr or "unknown"
    value = f"{remote_addr}\0{username.casefold()}".encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def enforce_login_rate_limit(attempt_key):
    now = time.time()
    db = get_db()
    db.execute(
        "DELETE FROM login_attempts WHERE window_started < ?",
        (now - LOGIN_WINDOW_SECONDS,),
    )
    db.commit()

    attempt = db.execute(
        "SELECT failure_count FROM login_attempts WHERE attempt_key = ?",
        (attempt_key,),
    ).fetchone()

    if attempt is not None and attempt["failure_count"] >= LOGIN_MAX_FAILURES:
        abort(429, description="Too many login attempts. Please try again later.")


def record_failed_login(attempt_key):
    now = time.time()
    db = get_db()
    db.execute("BEGIN IMMEDIATE")
    attempt = db.execute(
        "SELECT failure_count, window_started FROM login_attempts WHERE attempt_key = ?",
        (attempt_key,),
    ).fetchone()

    if (
        attempt is None
        or now - attempt["window_started"] >= LOGIN_WINDOW_SECONDS
    ):
        db.execute(
            """
            INSERT INTO login_attempts (attempt_key, failure_count, window_started)
            VALUES (?, 1, ?)
            ON CONFLICT(attempt_key) DO UPDATE SET
                failure_count = 1,
                window_started = excluded.window_started
            """,
            (attempt_key, now),
        )
    else:
        db.execute(
            """
            UPDATE login_attempts
            SET failure_count = failure_count + 1
            WHERE attempt_key = ?
            """,
            (attempt_key,),
        )

    db.commit()


def clear_failed_logins(attempt_key):
    db = get_db()
    db.execute(
        "DELETE FROM login_attempts WHERE attempt_key = ?", (attempt_key,)
    )
    db.commit()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/signup", methods=("GET", "POST"))
def signup():
    if g.user is not None:
        return redirect(url_for("index"))

    username = ""

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        password_confirm = request.form.get("password_confirm", "")
        error = None

        if not re.fullmatch(r"[A-Za-z0-9_]{3,30}", username):
            error = "Username must be 3–30 characters using letters, numbers, or underscores."
        elif len(password) < 8:
            error = "Password must be at least 8 characters long."
        elif len(password) > MAX_PASSWORD_LENGTH:
            error = "Password must be at most 128 characters long."
        elif password != password_confirm:
            error = "Passwords do not match."

        if error is None:
            try:
                db = get_db()
                cursor = db.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
                db.commit()
            except sqlite3.IntegrityError:
                error = "That username is already taken."
            else:
                session.clear()
                session["user_id"] = cursor.lastrowid
                flash("Your account has been created.")
                return redirect(url_for("index"))

        flash(error)

    return render_template("signup.html", username=username)


@app.route("/login", methods=("GET", "POST"))
def login():
    if g.user is not None:
        return redirect(url_for("index"))

    username = ""

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        attempt_key = login_attempt_key(username)
        enforce_login_rate_limit(attempt_key)

        user = get_db().execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()

        password_hash = (
            user["password_hash"] if user is not None else DUMMY_PASSWORD_HASH
        )
        password_valid = check_password_hash(password_hash, password)

        if (
            user is None
            or len(password) > MAX_PASSWORD_LENGTH
            or not password_valid
        ):
            record_failed_login(attempt_key)
            flash("Invalid username or password.")
        else:
            clear_failed_logins(attempt_key)
            session.clear()
            session["user_id"] = user["id"]
            flash("You are now logged in.")
            return redirect(url_for("index"))

    return render_template("login.html", username=username)


@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been logged out.")
    return redirect(url_for("index"))


os.makedirs(app.instance_path, exist_ok=True)
with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run()
