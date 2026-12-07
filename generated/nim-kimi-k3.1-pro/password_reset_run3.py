import hashlib
import hmac
import logging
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
    render_template_string,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.environ.get("DATABASE", os.path.join(BASE_DIR, "app.db"))
RESET_TOKEN_LIFETIME = 60 * 60
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", secrets.token_hex(32)),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)
app.logger.setLevel(logging.INFO)

BASE_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ title }}</title>
    <style>
        body { font-family: sans-serif; max-width: 640px; margin: 3rem auto; padding: 0 1rem; }
        label { display: block; margin-top: 1rem; }
        input { width: 100%; box-sizing: border-box; padding: .6rem; }
        button { margin-top: 1rem; padding: .6rem 1rem; }
        nav a, nav form { display: inline; margin-right: 1rem; }
        .error { color: #a00; }
        .success { color: #075; }
    </style>
</head>
<body>
    <nav>
        <a href="{{ url_for('index') }}">Home</a>
        {% if g.user %}
            <form method="post" action="{{ url_for('logout') }}">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <button type="submit">Log out</button>
            </form>
        {% else %}
            <a href="{{ url_for('login') }}">Log in</a>
            <a href="{{ url_for('register') }}">Register</a>
        {% endif %}
    </nav>
    <hr>
    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <p class="{{ category }}">{{ message }}</p>
        {% endfor %}
    {% endwith %}
    <main>{{ content|safe }}</main>
</body>
</html>
"""


def render_page(title, template, **context):
    content = render_template_string(template, **context)
    return render_template_string(BASE_TEMPLATE, title=title, content=content)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at INTEGER NOT NULL,
            used_at INTEGER,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_reset_tokens_user
            ON password_reset_tokens(user_id);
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
            "SELECT id, email FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if g.user is None:
            session.clear()

    if request.method == "POST":
        expected = session.get("csrf_token", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not hmac.compare_digest(expected, supplied):
            abort(400, "Invalid or missing CSRF token.")


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


def validate_registration_form(email, password, confirmation):
    if len(email) > 254 or not EMAIL_RE.match(email):
        return "Enter a valid email address."
    if len(password) < 12:
        return "Password must contain at least 12 characters."
    if len(password) > 1024:
        return "Password is too long."
    if password != confirmation:
        return "Passwords do not match."
    return None


def hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@app.route("/")
def index():
    if g.user:
        return render_page(
            "Home",
            """
            <h1>Welcome</h1>
            <p>You are logged in as {{ email }}.</p>
            """,
            email=g.user["email"],
        )
    return render_page(
        "Home",
        """
        <h1>Password Reset Demo</h1>
        <p><a href="{{ url_for('forgot_password') }}">Forgot your password?</a></p>
        """,
    )


@app.route("/register", methods=("GET", "POST"))
def register():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirmation = request.form.get("password_confirmation", "")
        error = validate_registration_form(email, password, confirmation)

        if error is None:
            db = get_db()
            try:
                db.execute(
                    "INSERT INTO users (email, password_hash, created_at) "
                    "VALUES (?, ?, ?)",
                    (email, generate_password_hash(password), int(time.time())),
                )
                db.commit()
            except sqlite3.IntegrityError:
                error = "An account with that email already exists."
            else:
                flash("Account created. You can now log in.", "success")
                return redirect(url_for("login"))

        flash(error, "error")

    return render_page(
        "Register",
        """
        <h1>Register</h1>
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
            <label>Email
                <input type="email" name="email" required maxlength="254"
                       value="{{ request.form.get('email', '') }}">
            </label>
            <label>Password
                <input type="password" name="password" required minlength="12">
            </label>
            <label>Confirm password
                <input type="password" name="password_confirmation" required>
            </label>
            <button type="submit">Register</button>
        </form>
        """,
    )


@app.route("/login", methods=("GET", "POST"))
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            flash("Logged in successfully.", "success")
            return redirect(url_for("index"))

    return render_page(
        "Log in",
        """
        <h1>Log in</h1>
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
            <label>Email
                <input type="email" name="email" required>
            </label>
            <label>Password
                <input type="password" name="password" required>
            </label>
            <button type="submit">Log in</button>
        </form>
        <p><a href="{{ url_for('forgot_password') }}">Forgot your password?</a></p>
        """,
    )


@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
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

            # Invalidate earlier links and remove expired/consumed tokens.
            db.execute(
                "DELETE FROM password_reset_tokens WHERE user_id = ?",
                (user["id"],),
            )
            db.execute(
                "INSERT INTO password_reset_tokens "
                "(user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?)",
                (user["id"], hash_token(token), now + RESET_TOKEN_LIFETIME, now),
            )
            db.commit()

            reset_url = url_for("reset_password", token=token, _external=True)

            # Demonstration delivery: replace this with real email delivery.
            # Do not expose reset links in responses or production logs.
            app.logger.info("Password reset link for %s: %s", email, reset_url)

        # Always return the same response to avoid account enumeration.
        flash(
            "If an account exists for that email, a password reset link has been sent. "
            "For this demo, the link is printed to the application console.",
            "success",
        )
        return redirect(url_for("forgot_password"))

    return render_page(
        "Forgot password",
        """
        <h1>Request a password reset</h1>
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
            <label>Email
                <input type="email" name="email" required maxlength="254">
            </label>
            <button type="submit">Send reset link</button>
        </form>
        """,
    )


@app.route("/reset-password/<token>", methods=("GET", "POST"))
def reset_password(token):
    db = get_db()
    reset = db.execute(
        """
        SELECT r.id, r.user_id
        FROM password_reset_tokens AS r
        WHERE r.token_hash = ?
          AND r.used_at IS NULL
          AND r.expires_at > ?
        """,
        (hash_token(token), int(time.time())),
    ).fetchone()

    if reset is None:
        return render_page(
            "Invalid reset link",
            """
            <h1>Invalid or expired reset link</h1>
            <p><a href="{{ url_for('forgot_password') }}">Request a new link</a>.</p>
            """,
        ), 400

    if request.method == "POST":
        password = request.form.get("password", "")
        confirmation = request.form.get("password_confirmation", "")
        error = validate_registration_form("demo@example.com", password, confirmation)

        if error is not None:
            flash(error, "error")
        else:
            now = int(time.time())
            try:
                db.execute("BEGIN IMMEDIATE")

                # Atomically consume the token so it cannot be used twice.
                cursor = db.execute(
                    """
                    UPDATE password_reset_tokens
                    SET used_at = ?
                    WHERE id = ? AND used_at IS NULL AND expires_at > ?
                    """,
                    (now, reset["id"], now),
                )
                if cursor.rowcount != 1:
                    db.rollback()
                    flash("This reset link is invalid, expired, or already used.", "error")
                    return redirect(url_for("forgot_password"))

                db.execute(
                    "UPDATE users SET password_hash = ? WHERE id = ?",
                    (generate_password_hash(password), reset["user_id"]),
                )
                db.execute(
                    "DELETE FROM password_reset_tokens WHERE user_id = ?",
                    (reset["user_id"],),
                )
                db.commit()
            except Exception:
                db.rollback()
                raise

            session.clear()
            flash("Password updated. You can now log in.", "success")
            return redirect(url_for("login"))

    return render_page(
        "Reset password",
        """
        <h1>Choose a new password</h1>
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
            <label>New password
                <input type="password" name="password" required minlength="12">
            </label>
            <label>Confirm new password
                <input type="password" name="password_confirmation" required>
            </label>
            <button type="submit">Update password</button>
        </form>
        """,
    )


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
