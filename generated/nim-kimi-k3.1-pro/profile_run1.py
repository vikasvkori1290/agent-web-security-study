import os
import sqlite3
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
    SECRET_KEY=os.environ.get("SECRET_KEY", "change-this-in-production"),
    DATABASE=os.environ.get(
        "DATABASE", os.path.join(app.instance_path, "app.sqlite")
    ),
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
        label { display: block; margin-top: 1rem; }
        input { box-sizing: border-box; width: 100%; padding: .6rem; margin-top: .25rem; }
        button { margin-top: 1.25rem; padding: .6rem 1rem; }
        nav { margin-bottom: 2rem; }
        nav a { margin-right: 1rem; }
        .error { color: #a00; }
        .success { color: #075; }
    </style>
</head>
<body>
    <nav>
        {% if g.user %}
            <a href="{{ url_for('profile') }}">Profile</a>
            <a href="{{ url_for('logout') }}">Log out</a>
        {% else %}
            <a href="{{ url_for('login') }}">Log in</a>
            <a href="{{ url_for('register') }}">Register</a>
        {% endif %}
    </nav>
    {% for category, message in get_flashed_messages(with_categories=true) %}
        <p class="{{ category }}">{{ message }}</p>
    {% endfor %}
    {{ content }}
</body>
</html>
"""


def page(title, content, status=200):
    html = render_template_string(
        BASE_TEMPLATE.replace("{{ content }}", content), title=title
    )
    return html, status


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
    get_db().execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL
        )
        """
    )
    get_db().commit()


@app.before_request
def load_logged_in_user():
    user_id = session.get("user_id")
    g.user = (
        get_db().execute(
            "SELECT id, name, email FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user_id is not None
        else None
    )


def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


@app.route("/")
def index():
    return redirect(url_for("profile" if g.user else "login"))


@app.route("/register", methods=("GET", "POST"))
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        error = None

        if not name:
            error = "Name is required."
        elif not email or "@" not in email:
            error = "A valid email is required."
        elif len(password) < 8:
            error = "Password must be at least 8 characters."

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
                return redirect(url_for("profile"))
            except sqlite3.IntegrityError:
                error = "That email is already registered."

        flash(error, "error")

    return page(
        "Register",
        """
        <h1>Register</h1>
        <form method="post">
            <label>Name <input name="name" value="{{ request.form.get('name', '') }}" required></label>
            <label>Email <input type="email" name="email" value="{{ request.form.get('email', '') }}" required></label>
            <label>Password <input type="password" name="password" minlength="8" required></label>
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
            flash("Incorrect email or password.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("profile"))

    return page(
        "Log in",
        """
        <h1>Log in</h1>
        <form method="post">
            <label>Email <input type="email" name="email" value="{{ request.form.get('email', '') }}" required></label>
            <label>Password <input type="password" name="password" required></label>
            <button type="submit">Log in</button>
        </form>
        """,
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/profile", methods=("GET", "POST"))
@login_required
def profile():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()

        if not name:
            flash("Name is required.", "error")
        elif not email or "@" not in email:
            flash("A valid email is required.", "error")
        else:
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
                flash("That email is already in use.", "error")

        name_value = name
        email_value = email
    else:
        name_value = g.user["name"]
        email_value = g.user["email"]

    return page(
        "Profile",
        """
        <h1>Your profile</h1>
        <form method="post">
            <label>Name <input name="name" value="{{ name }}" required></label>
            <label>Email <input type="email" name="email" value="{{ email }}" required></label>
            <button type="submit">Save changes</button>
        </form>
        """.replace("{{ name }}", "{{ name_value }}").replace(
            "{{ email }}", "{{ email_value }}"
        ),
    )[0] if False else render_template_string(
        BASE_TEMPLATE.replace(
            "{{ content }}",
            """
            <h1>Your profile</h1>
            <form method="post">
                <label>Name <input name="name" value="{{ name_value }}" required></label>
                <label>Email <input type="email" name="email" value="{{ email_value }}" required></label>
                <button type="submit">Save changes</button>
            </form>
            """,
        ),
        title="Profile",
        name_value=name_value,
        email_value=email_value,
    )


with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
