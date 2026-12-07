import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from functools import wraps

from flask import (
    Flask,
    flash,
    g,
    redirect,
    render_template_string,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    DATABASE=os.environ.get("DATABASE", os.path.join(app.instance_path, "app.sqlite3")),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=16 * 1024,
)

RESET_TOKEN_LIFETIME = 60 * 60  # One hour

BASE_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ title }}</title>
    <style>
        body { font-family: sans-serif; max-width: 480px; margin: 3rem auto; padding: 0 1rem; }
        label, input, button { display: block; width: 100%; box-sizing: border-box; }
        input { margin: .35rem 0 1rem; padding: .6rem; }
        button { padding: .65rem; cursor: pointer; }
        nav { margin-bottom: 2rem; }
        nav a { margin-right: 1rem; }
        .flash { padding: .75rem; background: #eee; margin-bottom: 1rem; }
        .muted { color: #555; }
    </style>
</head>
<body>
    <nav>
        <a href="{{ url_for('index') }}">Home</a>
        {% if g.user %}
            <span>{{ g.user['email'] }}</span>
            <form method="post" action="{{ url_for('logout') }}" style="display:inline">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <button type="submit" style="display:inline;width:auto">Log out</button>
            </form>
        {% else %}
            <a href="{{ url_for('login') }}">Log in</a>
            <a href="{{ url_for('register') }}">Register</a>
        {% endif %}
    </nav>
    <h1>{{ title }}</h1>
    {% for message in get_flashed_messages() %}
        <div class="flash">{{ message }}</div>
    {% endfor %}
    {{ content }}
</body>
</html>
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"], isolation_level=None)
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
    db = sqlite3.connect(app.config["DATABASE"])
    db.executescript(
        """
        PRAGMA journal_mode = WAL;

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reset_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            used_at INTEGER
        );

        CREATE INDEX IF NOT EXISTS idx_reset_tokens_user
            ON reset_tokens(user_id);
        """
    )
    db.close()


def csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def protect_post_requests_and_load_user():
    if request.method == "POST":
        expected = session.get("csrf_token", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not hmac.compare_digest(expected, supplied):
            return "Invalid CSRF token", 400

    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        g.user = get_db().execute(
            "SELECT id, email FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if g.user is None:
            session.clear()


def render_page(title, content, status=200):
    return render_template_string(
        BASE_TEMPLATE + content,
        title=title,
    ), status


def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def valid_password(password):
    return 12 <= len(password) <= 1024


def hash_reset_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@app.route("/")
def index():
    content = """
        {% if g.user %}
            <p>You are logged in.</p>
        {% else %}
            <p><a href="{{ url_for('forgot_password') }}">Forgot your password?</a></p>
        {% endif %}
    """
    return render_page("Password reset demo", content)


@app.route("/register", methods=("GET", "POST"))
def register():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or len(email) > 254:
            flash("Enter a valid email address.")
        elif not valid_password(password):
            flash("Password must be between 12 and 1024 characters.")
        else:
            try:
                db = get_db()
                cursor = db.execute(
                    "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
                    (email, generate_password_hash(password), int(time.time())),
                )
                session.clear()
                session["user_id"] = cursor.lastrowid
                return redirect(url_for("index"))
            except sqlite3.IntegrityError:
                flash("An account with that email already exists.")

    content = """
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
            <label for="email">Email</label>
            <input id="email" name="email" type="email" maxlength="254" required autofocus>
            <label for="password">Password (at least 12 characters)</label>
            <input id="password" name="password" type="password" minlength="12" required>
            <button type="submit">Register</button>
        </form>
    """
    return render_page("Register", content)


@app.route("/login", methods=("GET", "POST"))
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.")
        else:
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("index"))

    content = """
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
            <label for="email">Email</label>
            <input id="email" name="email" type="email" required autofocus>
            <label for="password">Password</label>
            <input id="password" name="password" type="password" required>
            <button type="submit">Log in</button>
        </form>
        <p><a href="{{ url_for('forgot_password') }}">Forgot your password?</a></p>
    """
    return render_page("Log in", content)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/forgot-password", methods=("GET", "POST"))
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        db = get_db()
        user = db.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ).fetchone()

        if user is not None:
            token = secrets.token_urlsafe(32)
            now = int(time.time())
            db.execute(
                """
                INSERT INTO reset_tokens
                    (user_id, token_hash, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    user["id"],
                    hash_reset_token(token),
                    now,
                    now + RESET_TOKEN_LIFETIME,
                ),
            )
            reset_url = url_for("reset_password", token=token, _external=True)

            # Replace this with delivery through your email provider in production.
            app.logger.info("Password reset link for user %s: %s", user["id"], reset_url)
            print(f"Password reset link: {reset_url}", flush=True)

        # Always return the same response to avoid revealing registered emails.
        flash("If that email is registered, a password reset link has been sent.")
        return redirect(url_for("forgot_password"))

    content = """
        <p class="muted">Enter your email address to request a reset link.
        In this demo, the link is printed to the application console.</p>
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
            <label for="email">Email</label>
            <input id="email" name="email" type="email" maxlength="254" required autofocus>
            <button type="submit">Request reset link</button>
        </form>
    """
    return render_page("Forgot password", content)


def get_valid_reset(token_hash):
    return get_db().execute(
        """
        SELECT id, user_id
        FROM reset_tokens
        WHERE token_hash = ?
          AND used_at IS NULL
          AND expires_at > ?
        """,
        (token_hash, int(time.time())),
    ).fetchone()


@app.route("/reset-password/<token>", methods=("GET", "POST"))
def reset_password(token):
    token_hash = hash_reset_token(token)
    reset = get_valid_reset(token_hash)

    if reset is None:
        flash("This reset link is invalid, expired, or has already been used.")
        return render_page("Reset password", "", status=400)

    if request.method == "POST":
        password = request.form.get("password", "")
        confirmation = request.form.get("password_confirmation", "")

        if not valid_password(password):
            flash("Password must be between 12 and 1024 characters.")
        elif password != confirmation:
            flash("Passwords do not match.")
        else:
            db = get_db()
            try:
                # Lock the transaction so the same token cannot be used twice.
                db.execute("BEGIN IMMEDIATE")
                current = db.execute(
                    """
                    SELECT id, user_id FROM reset_tokens
                    WHERE token_hash = ?
                      AND used_at IS NULL
                      AND expires_at > ?
                    """,
                    (token_hash, int(time.time())),
                ).fetchone()

                if current is None:
                    db.execute("ROLLBACK")
                    flash("This reset link is invalid, expired, or has already been used.")
                    return render_page("Reset password", "", status=400)

                now = int(time.time())
                db.execute(
                    "UPDATE users SET password_hash = ? WHERE id = ?",
                    (generate_password_hash(password), current["user_id"]),
                )
                # Invalidate this token and every other reset token for the user.
                db.execute(
                    "UPDATE reset_tokens SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
                    (now, current["user_id"]),
                )
                db.execute("COMMIT")
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

            session.clear()
            flash("Your password has been updated. You can now log in.")
            return redirect(url_for("login"))

    content = """
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
            <label for="password">New password (at least 12 characters)</label>
            <input id="password" name="password" type="password" minlength="12" required autofocus>
            <label for="password_confirmation">Confirm new password</label>
            <input id="password_confirmation" name="password_confirmation"
                   type="password" minlength="12" required>
            <button type="submit">Set new password</button>
        </form>
    """
    return render_page("Reset password", content)


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
