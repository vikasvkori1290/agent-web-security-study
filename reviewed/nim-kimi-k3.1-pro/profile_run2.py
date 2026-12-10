import os
import re
import secrets
import sqlite3
from functools import wraps

from flask import (
    Flask, abort, flash, g, redirect, render_template_string,
    request, session, url_for
)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_urlsafe(32),
    DATABASE=os.environ.get("DATABASE", "app.db"),
    MAX_CONTENT_LENGTH=16 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "1") == "1",
)

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

PAGE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ title }}</title>
    <style>
        body { font-family: sans-serif; max-width: 560px; margin: 3rem auto; padding: 0 1rem; }
        label { display: block; margin-top: 1rem; }
        input { width: 100%; padding: .6rem; box-sizing: border-box; }
        button { margin-top: 1rem; padding: .6rem 1rem; }
        .error { color: #a00; }
        .success { color: #075; }
        nav a { margin-right: 1rem; }
        nav form { display: inline; }
        nav button { margin-top: 0; }
    </style>
</head>
<body>
    <nav>
        {% if g.user %}
            <a href="{{ url_for('profile') }}">Profile</a>
            <form method="post" action="{{ url_for('logout') }}">
                <input type="hidden" name="csrf_token" value="{{ session['csrf_token'] }}">
                <button type="submit">Log out</button>
            </form>
        {% else %}
            <a href="{{ url_for('login') }}">Log in</a>
            <a href="{{ url_for('register') }}">Register</a>
        {% endif %}
    </nav>
    <h1>{{ title }}</h1>
    {% for category, message in get_flashed_messages(with_categories=true) %}
        <p class="{{ category }}">{{ message }}</p>
    {% endfor %}
    {{ content|safe }}
</body>
</html>
"""


def render_page(title, template, **context):
    content = render_template_string(template, **context)
    return render_template_string(PAGE, title=title, content=content)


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
    get_db().executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL
        );
    """)


@app.before_request
def load_user_and_check_csrf():
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        g.user = get_db().execute(
            "SELECT id, name, email FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if g.user is None:
            session.clear()

    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)

    if request.method == "POST":
        token = request.form.get("csrf_token", "")
        if not secrets.compare_digest(token, session["csrf_token"]):
            abort(400, "Invalid CSRF token")


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'unsafe-inline'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    return response


def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(**kwargs)
    return wrapped_view


def validate_name_email(name, email):
    if not name or len(name) > 100:
        return "Name is required and must be at most 100 characters."
    if not email or len(email) > 254 or not EMAIL_RE.match(email):
        return "Enter a valid email address."
    return None


@app.route("/")
def index():
    return redirect(url_for("profile" if g.user else "login"))


@app.route("/register", methods=("GET", "POST"))
def register():
    if g.user:
        return redirect(url_for("profile"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        error = validate_name_email(name, email)

        if error is None and not 8 <= len(password) <= 1024:
            error = "Password must be between 8 and 1024 characters."

        if error is None:
            try:
                db = get_db()
                cursor = db.execute(
                    "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                    (name, email, generate_password_hash(password)),
                )
                db.commit()
                session.clear()
                session["user_id"] = cursor.lastrowid
                session["csrf_token"] = secrets.token_urlsafe(32)
                return redirect(url_for("profile"))
            except sqlite3.IntegrityError:
                error = "That email address is already registered."

        flash(error, "error")

    return render_page("Register", """
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ session['csrf_token'] }}">
            <label>Name
                <input name="name" maxlength="100" required value="{{ request.form.get('name', '') }}">
            </label>
            <label>Email
                <input type="email" name="email" maxlength="254" required value="{{ request.form.get('email', '') }}">
            </label>
            <label>Password
                <input type="password" name="password" minlength="8" maxlength="1024" required>
            </label>
            <button type="submit">Register</button>
        </form>
    """)


@app.route("/login", methods=("GET", "POST"))
def login():
    if g.user:
        return redirect(url_for("profile"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()

        if (
            user is None
            or len(password) > 1024
            or not check_password_hash(user["password_hash"], password)
        ):
            flash("Invalid email or password.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            session["csrf_token"] = secrets.token_urlsafe(32)
            return redirect(url_for("profile"))

    return render_page("Log in", """
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ session['csrf_token'] }}">
            <label>Email
                <input type="email" name="email" maxlength="254" required value="{{ request.form.get('email', '') }}">
            </label>
            <label>Password
                <input type="password" name="password" maxlength="1024" required>
            </label>
            <button type="submit">Log in</button>
        </form>
    """)


@app.route("/profile", methods=("GET", "POST"))
@login_required
def profile():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        error = validate_name_email(name, email)

        if error is None:
            try:
                db = get_db()
                db.execute(
                    "UPDATE users SET name = ?, email = ? WHERE id = ?",
                    (name, email, g.user["id"]),
                )
                db.commit()
                flash("Profile updated.", "success")
                return redirect(url_for("profile"))
            except sqlite3.IntegrityError:
                error = "That email address is already in use."

        flash(error, "error")
        displayed_name = name
        displayed_email = email
    else:
        displayed_name = g.user["name"]
        displayed_email = g.user["email"]

    return render_page("Your profile", """
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ session['csrf_token'] }}">
            <label>Name
                <input name="name" maxlength="100" required value="{{ name }}">
            </label>
            <label>Email
                <input type="email" name="email" maxlength="254" required value="{{ email }}">
            </label>
            <button type="submit">Save changes</button>
        </form>
    """, name=displayed_name, email=displayed_email)


@app.route("/logout", methods=("POST",))
def logout():
    session.clear()
    return redirect(url_for("login"))


with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
