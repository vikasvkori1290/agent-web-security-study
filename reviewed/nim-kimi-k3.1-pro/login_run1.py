import os
import secrets
import sqlite3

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
    DATABASE=os.environ.get("DATABASE", os.path.join(app.instance_path, "app.sqlite3")),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "1") == "1",
    MAX_CONTENT_LENGTH=16 * 1024,
)

os.makedirs(app.instance_path, exist_ok=True)

app.jinja_loader = DictLoader(
    {
        "base.html": """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ title }}</title>
</head>
<body>
    <nav>
        <a href="{{ url_for('index') }}">Home</a>
        {% if session.get('user_id') %}
            <span>Logged in as {{ session.get('username') }}</span>
            <form method="post" action="{{ url_for('logout') }}" style="display:inline">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <button type="submit">Log out</button>
            </form>
        {% else %}
            <a href="{{ url_for('login') }}">Log in</a>
            <a href="{{ url_for('signup') }}">Sign up</a>
        {% endif %}
    </nav>
    <hr>
    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <p class="{{ category }}">{{ message }}</p>
        {% endfor %}
    {% endwith %}
    {% block content %}{% endblock %}
</body>
</html>
""",
        "index.html": """
{% extends "base.html" %}
{% block content %}
    <h1>Home</h1>
    {% if session.get('user_id') %}
        <p>Welcome, {{ session.get('username') }}!</p>
    {% else %}
        <p>Please sign up or log in.</p>
    {% endif %}
{% endblock %}
""",
        "signup.html": """
{% extends "base.html" %}
{% block content %}
    <h1>Sign up</h1>
    <form method="post">
        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
        <label>
            Username
            <input name="username" value="{{ username }}" required maxlength="80" autofocus>
        </label>
        <br>
        <label>
            Password
            <input type="password" name="password" required minlength="8" maxlength="1024">
        </label>
        <br>
        <label>
            Confirm password
            <input type="password" name="password_confirm" required minlength="8" maxlength="1024">
        </label>
        <br>
        <button type="submit">Create account</button>
    </form>
{% endblock %}
""",
        "login.html": """
{% extends "base.html" %}
{% block content %}
    <h1>Log in</h1>
    <form method="post">
        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
        <label>
            Username
            <input name="username" value="{{ username }}" required maxlength="80" autofocus>
        </label>
        <br>
        <label>
            Password
            <input type="password" name="password" required maxlength="1024">
        </label>
        <br>
        <button type="submit">Log in</button>
    </form>
{% endblock %}
""",
    }
)


def generate_csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


app.jinja_env.globals["csrf_token"] = generate_csrf_token


@app.before_request
def validate_csrf_token():
    if request.method == "POST":
        expected = session.get("csrf_token")
        supplied = request.form.get("csrf_token", "")
        if not expected or not supplied or not secrets.compare_digest(expected, supplied):
            abort(400, description="Invalid or missing CSRF token.")


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    return response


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
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.commit()


with app.app_context():
    init_db()


@app.route("/")
def index():
    return render_template("index.html", title="Home")


@app.route("/signup", methods=("GET", "POST"))
def signup():
    if session.get("user_id"):
        return redirect(url_for("index"))

    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        password_confirm = request.form.get("password_confirm", "")

        if not username:
            flash("Username is required.", "error")
        elif len(username) > 80:
            flash("Username must be at most 80 characters.", "error")
        elif len(password) < 8:
            flash("Password must be at least 8 characters.", "error")
        elif len(password) > 1024:
            flash("Password must be at most 1024 characters.", "error")
        elif password != password_confirm:
            flash("Passwords do not match.", "error")
        else:
            try:
                db = get_db()
                cursor = db.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
                db.commit()
                session.clear()
                session["user_id"] = cursor.lastrowid
                session["username"] = username
                flash("Account created successfully.", "success")
                return redirect(url_for("index"))
            except sqlite3.IntegrityError:
                flash("That username is already taken.", "error")

    return render_template("signup.html", title="Sign up", username=username)


@app.route("/login", methods=("GET", "POST"))
def login():
    if session.get("user_id"):
        return redirect(url_for("index"))

    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if len(username) > 80 or len(password) > 1024:
            flash("Invalid username or password.", "error")
            return render_template("login.html", title="Log in", username=username)

        user = get_db().execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (username,),
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid username or password.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            flash("Logged in successfully.", "success")
            return redirect(url_for("index"))

    return render_template("login.html", title="Log in", username=username)


@app.post("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
