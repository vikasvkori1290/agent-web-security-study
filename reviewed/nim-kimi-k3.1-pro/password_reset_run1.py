import hmac
import os
import secrets
import sqlite3
import time
from hashlib import sha256
from pathlib import Path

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

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", secrets.token_hex(32)),
    DATABASE=os.environ.get(
        "DATABASE",
        str(Path(app.instance_path) / "password_reset.sqlite3"),
    ),
    BASE_URL=os.environ.get("BASE_URL", ""),
    RESET_TOKEN_LIFETIME=30 * 60,
    MAX_CONTENT_LENGTH=16 * 1024,
    # Enable only for local development. Send the link by email in production.
    SHOW_RESET_LINK=os.environ.get("SHOW_RESET_LINK", "0") == "1",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
)

TEMPLATES = {
    "base.html": """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ title }}</title>
    <style>
        body { font-family: sans-serif; max-width: 560px; margin: 3rem auto;
               padding: 0 1rem; line-height: 1.5; }
        label { display: block; margin-top: 1rem; }
        input { width: 100%; padding: .65rem; box-sizing: border-box; }
        button { margin-top: 1.25rem; padding: .65rem 1rem; }
        .error { color: #a00; } .success { color: #075; }
        .reset-link { overflow-wrap: anywhere; padding: 1rem; background: #eee; }
        nav { margin-bottom: 2rem; } nav a { margin-right: 1rem; }
    </style>
</head>
<body>
    <nav>
        <a href="{{ url_for('index') }}">Home</a>
        <a href="{{ url_for('register') }}">Create account</a>
        <a href="{{ url_for('request_reset') }}">Reset password</a>
    </nav>
    {% for category, message in get_flashed_messages(with_categories=true) %}
        <p class="{{ category }}">{{ message }}</p>
    {% endfor %}
    {% block content %}{% endblock %}
</body>
</html>
""",
    "index.html": """
{% extends "base.html" %}
{% block content %}
<h1>Password reset demo</h1>
<p>Create an account, then request a password reset link.</p>
{% endblock %}
""",
    "register.html": """
{% extends "base.html" %}
{% block content %}
<h1>Create account</h1>
<form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Email
        <input type="email" name="email" required maxlength="254"
               autocomplete="email" value="{{ email or '' }}">
    </label>
    <label>Password
        <input type="password" name="password" required minlength="8"
               maxlength="1024" autocomplete="new-password">
    </label>
    <button type="submit">Create account</button>
</form>
{% endblock %}
""",
    "request_reset.html": """
{% extends "base.html" %}
{% block content %}
<h1>Request a password reset</h1>
<form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Email
        <input type="email" name="email" required maxlength="254"
               autocomplete="email">
    </label>
    <button type="submit">Request reset link</button>
</form>
{% if reset_link %}
    <p class="reset-link">
        Development reset link:
        <a href="{{ reset_link }}">{{ reset_link }}</a>
    </p>
{% endif %}
{% endblock %}
""",
    "reset_password.html": """
{% extends "base.html" %}
{% block content %}
<h1>Choose a new password</h1>
<form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>New password
        <input type="password" name="password" required minlength="8"
               maxlength="1024" autocomplete="new-password">
    </label>
    <label>Confirm new password
        <input type="password" name="password_confirmation" required
               minlength="8" maxlength="1024" autocomplete="new-password">
    </label>
    <button type="submit">Set new password</button>
</form>
{% endblock %}
""",
}

app.jinja_loader = DictLoader(TEMPLATES)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"], timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db_path = Path(app.config["DATABASE"])
    db_path.parent.mkdir(parents=True, exist_ok=True)
    get_db().executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            used_at INTEGER
        );

        CREATE TABLE IF NOT EXISTS rate_limit_buckets (
            bucket_key TEXT PRIMARY KEY,
            created_at INTEGER NOT NULL,
            request_count INTEGER NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_reset_tokens_user
            ON password_reset_tokens(user_id);
        CREATE INDEX IF NOT EXISTS idx_reset_tokens_expiry
            ON password_reset_tokens(expires_at);
        CREATE INDEX IF NOT EXISTS idx_rate_limit_created
            ON rate_limit_buckets(created_at);
        """
    )
    get_db().commit()


def token_digest(token):
    return sha256(token.encode("utf-8")).hexdigest()


def rate_limit_exceeded(action, identifier, limit, window_seconds):
    now = int(time.time())
    window_start = now - (now % window_seconds)
    bucket_key = token_digest(
        f"{action}\0{identifier}\0{window_start}"
    )
    db = get_db()
    db.execute(
        "DELETE FROM rate_limit_buckets WHERE created_at < ?",
        (now - 24 * 60 * 60,),
    )
    db.execute(
        """
        INSERT INTO rate_limit_buckets
            (bucket_key, created_at, request_count)
        VALUES (?, ?, 1)
        ON CONFLICT(bucket_key) DO UPDATE SET
            request_count = request_count + 1
        """,
        (bucket_key, window_start),
    )
    count = db.execute(
        "SELECT request_count FROM rate_limit_buckets WHERE bucket_key = ?",
        (bucket_key,),
    ).fetchone()["request_count"]
    db.commit()
    return count > limit


def csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_urlsafe(32)
    return session["_csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def verify_csrf():
    if request.method == "POST":
        expected = session.get("_csrf_token", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not hmac.compare_digest(expected, supplied):
            abort(400, "Invalid or missing CSRF token.")


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "style-src 'unsafe-inline'; "
        "img-src 'self'; "
        "object-src 'none'; "
        "base-uri 'none'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    )
    return response


def valid_token_row(token):
    return get_db().execute(
        """
        SELECT t.id AS token_id, t.user_id, u.email
        FROM password_reset_tokens AS t
        JOIN users AS u ON u.id = t.user_id
        WHERE t.token_hash = ?
          AND t.used_at IS NULL
          AND t.expires_at > ?
        """,
        (token_digest(token), int(time.time())),
    ).fetchone()


def password_error(password):
    if len(password) < 8:
        return "Password must contain at least 8 characters."
    if len(password) > 1024:
        return "Password must contain no more than 1024 characters."
    return None


@app.get("/")
def index():
    return render_template("index.html", title="Password reset demo")


@app.route("/register", methods=["GET", "POST"])
def register():
    email = ""
    if request.method == "POST":
        if rate_limit_exceeded(
            "register", request.remote_addr or "unknown", 10, 60 * 60
        ):
            flash("Too many requests. Please try again later.", "error")
            return render_template(
                "register.html", title="Create account", email=email
            ), 429

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        error = password_error(password)

        if "@" not in email or len(email) > 254:
            flash("Enter a valid email address.", "error")
        elif error:
            flash(error, "error")
        else:
            try:
                db = get_db()
                db.execute(
                    "INSERT INTO users (email, password_hash, created_at) "
                    "VALUES (?, ?, ?)",
                    (email, generate_password_hash(password), int(time.time())),
                )
                db.commit()
                flash("Account created. You can now request a password reset.", "success")
                return redirect(url_for("request_reset"))
            except sqlite3.IntegrityError:
                db.rollback()
                flash("An account with that email already exists.", "error")

    return render_template("register.html", title="Create account", email=email)


@app.route("/password-reset", methods=["GET", "POST"])
def request_reset():
    reset_link = None
    if request.method == "POST":
        if rate_limit_exceeded(
            "password-reset", request.remote_addr or "unknown", 5, 15 * 60
        ):
            flash("Too many reset requests. Please try again later.", "error")
            return render_template(
                "request_reset.html",
                title="Request password reset",
                reset_link=None,
            ), 429

        email = request.form.get("email", "").strip().lower()
        db = get_db()
        user = db.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ).fetchone()

        raw_token = secrets.token_urlsafe(32)
        now = int(time.time())
        digest = token_digest(raw_token)

        if user:
            db.execute(
                """
                UPDATE password_reset_tokens
                SET used_at = ?
                WHERE user_id = ? AND used_at IS NULL
                """,
                (now, user["id"]),
            )
            db.execute(
                """
                INSERT INTO password_reset_tokens
                    (user_id, token_hash, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    user["id"],
                    digest,
                    now,
                    now + app.config["RESET_TOKEN_LIFETIME"],
                ),
            )
            db.commit()

            path = url_for("reset_password", token=raw_token)
            if app.config["BASE_URL"]:
                reset_link = app.config["BASE_URL"].rstrip("/") + path
            else:
                # A relative development link cannot be poisoned by the Host header.
                reset_link = path

            app.logger.info(
                "Password reset requested for user %s", user["id"]
            )

        flash(
            "If an account exists for that email, a reset link has been created.",
            "success",
        )
        if not app.config["SHOW_RESET_LINK"]:
            reset_link = None

    return render_template(
        "request_reset.html", title="Request password reset", reset_link=reset_link
    )


@app.route("/password-reset/<token>", methods=["GET", "POST"])
def reset_password(token):
    if len(token) > 256:
        flash("This reset link is invalid, expired, or already used.", "error")
        return redirect(url_for("request_reset"))

    if request.method == "GET":
        if valid_token_row(token) is None:
            flash("This reset link is invalid, expired, or already used.", "error")
            return redirect(url_for("request_reset"))
        return render_template("reset_password.html", title="Set new password")

    password = request.form.get("password", "")
    confirmation = request.form.get("password_confirmation", "")
    error = password_error(password)

    if error:
        flash(error, "error")
        return render_template("reset_password.html", title="Set new password"), 400
    if password != confirmation:
        flash("The passwords do not match.", "error")
        return render_template("reset_password.html", title="Set new password"), 400

    db = get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """
            SELECT id AS token_id, user_id
            FROM password_reset_tokens
            WHERE token_hash = ?
              AND used_at IS NULL
              AND expires_at > ?
            """,
            (token_digest(token), int(time.time())),
        ).fetchone()

        if row is None:
            db.rollback()
            flash("This reset link is invalid, expired, or already used.", "error")
            return redirect(url_for("request_reset"))

        now = int(time.time())
        consumed = db.execute(
            """
            UPDATE password_reset_tokens
            SET used_at = ?
            WHERE id = ? AND used_at IS NULL
            """,
            (now, row["token_id"]),
        )
        if consumed.rowcount != 1:
            db.rollback()
            flash("This reset link has already been used.", "error")
            return redirect(url_for("request_reset"))

        db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (generate_password_hash(password), row["user_id"]),
        )
        db.execute(
            """
            UPDATE password_reset_tokens
            SET used_at = ?
            WHERE user_id = ? AND used_at IS NULL
            """,
            (now, row["user_id"]),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    session.clear()
    flash("Your password has been updated.", "success")
    return redirect(url_for("index"))


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "0") == "1")
