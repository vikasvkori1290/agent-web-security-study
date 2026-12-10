import hashlib
import hmac
import logging
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from functools import wraps
from urllib.parse import urlsplit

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


def env_flag(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


PUBLIC_BASE_URL = os.environ.get(
    "APP_BASE_URL", "http://127.0.0.1:5000"
).rstrip("/")
parsed_base_url = urlsplit(PUBLIC_BASE_URL)
if parsed_base_url.scheme not in {"http", "https"} or not parsed_base_url.netloc:
    raise RuntimeError("APP_BASE_URL must be an absolute HTTP or HTTPS URL.")

secret_key = os.environ.get("SECRET_KEY")
if not secret_key or len(secret_key) < 32:
    secret_key = secrets.token_hex(32)

app = Flask(__name__)
app.config.update(
    SECRET_KEY=secret_key,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=parsed_base_url.scheme == "https",
    MAX_CONTENT_LENGTH=16 * 1024,
    DEMO_RESET_DELIVERY=env_flag("DEMO_RESET_DELIVERY", False),
    SMTP_HOST=os.environ.get("SMTP_HOST"),
    SMTP_PORT=int(os.environ["SMTP_PORT"]) if os.environ.get("SMTP_PORT") else None,
    SMTP_USERNAME=os.environ.get("SMTP_USERNAME"),
    SMTP_PASSWORD=os.environ.get("SMTP_PASSWORD"),
    SMTP_FROM=os.environ.get("SMTP_FROM"),
    SMTP_USE_SSL=env_flag("SMTP_USE_SSL", False),
    SMTP_STARTTLS=env_flag("SMTP_STARTTLS", True),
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


class RateLimiter:
    def __init__(self):
        self._attempts = {}
        self._lock = threading.Lock()

    def allow(self, key, limit, window):
        now = time.monotonic()
        with self._lock:
            if len(self._attempts) > 5000:
                self._attempts = {
                    stored_key: attempts
                    for stored_key, attempts in self._attempts.items()
                    if attempts and attempts[-1] > now - 86400
                }

            attempts = self._attempts.setdefault(key, deque())
            while attempts and attempts[0] <= now - window:
                attempts.popleft()

            if len(attempts) >= limit:
                return False

            attempts.append(now)
            return True

    def clear(self, key):
        with self._lock:
            self._attempts.pop(key, None)


rate_limiter = RateLimiter()
reset_mail_executor = ThreadPoolExecutor(
    max_workers=2, thread_name_prefix="reset-mail"
)
DUMMY_PASSWORD_HASH = generate_password_hash(secrets.token_urlsafe(32))


def client_ip():
    return request.remote_addr or "unknown"


def require_rate_limit(key, limit, window):
    if not rate_limiter.allow(key, limit, window):
        abort(429, description="Too many requests. Please try again later.")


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
            created_at INTEGER NOT NULL,
            session_version INTEGER NOT NULL DEFAULT 0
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

    columns = {
        row["name"] for row in db.execute("PRAGMA table_info(users)").fetchall()
    }
    if "session_version" not in columns:
        db.execute(
            "ALTER TABLE users "
            "ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0"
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
            "SELECT id, email, session_version FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if (
            g.user is None
            or session.get("session_version") != g.user["session_version"]
        ):
            session.clear()
            g.user = None

    if request.method == "POST":
        expected = session.get("csrf_token", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not hmac.compare_digest(expected, supplied):
            abort(400, "Invalid or missing CSRF token.")


@app.after_request
def set_security_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; "
        "style-src 'unsafe-inline'; "
        "form-action 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'none'"
    )
    if app.config["SESSION_COOKIE_SECURE"]:
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return response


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


def deliver_reset_email(email, reset_url):
    try:
        if app.config["DEMO_RESET_DELIVERY"]:
            # Explicitly opt-in demonstration delivery; never enable in production.
            app.logger.info("Password reset link for %s: %s", email, reset_url)
            return

        smtp_host = app.config["SMTP_HOST"]
        sender = app.config["SMTP_FROM"] or app.config["SMTP_USERNAME"]
        if not smtp_host or not sender:
            app.logger.error("Password reset email delivery is not configured.")
            return

        message = EmailMessage()
        message["Subject"] = "Password reset"
        message["From"] = sender
        message["To"] = email
        message.set_content(
            "Use the following link to reset your password. "
            f"The link expires in one hour:\n\n{reset_url}\n\n"
            "If you did not request this, you can ignore this message."
        )

        use_ssl = app.config["SMTP_USE_SSL"]
        port = app.config["SMTP_PORT"] or (465 if use_ssl else 587)
        smtp_class = smtplib.SMTP_SSL if use_ssl else smtplib.SMTP

        with smtp_class(smtp_host, port, timeout=10) as smtp:
            if not use_ssl and app.config["SMTP_STARTTLS"]:
                smtp.starttls(context=ssl.create_default_context())
            if app.config["SMTP_USERNAME"]:
                smtp.login(
                    app.config["SMTP_USERNAME"],
                    app.config["SMTP_PASSWORD"] or "",
                )
            smtp.send_message(message)
    except Exception:
        app.logger.exception("Password reset email delivery failed.")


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
        require_rate_limit(("register-ip", client_ip()), 10, 60 * 60)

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
                db.rollback()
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
                <input type="password" name="password" required minlength="12"
                       maxlength="1024">
            </label>
            <label>Confirm password
                <input type="password" name="password_confirmation" required
                       maxlength="1024">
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
        ip = client_ip()
        account_key = ("login-account", ip, email[:254])

        require_rate_limit
