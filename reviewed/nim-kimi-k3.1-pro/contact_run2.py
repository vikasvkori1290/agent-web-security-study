import hmac
import os
import secrets
import sqlite3
from datetime import timedelta

from flask import (
    Flask,
    Response,
    abort,
    flash,
    g,
    redirect,
    render_template_string,
    request,
    session,
    url_for,
)

app = Flask(__name__)
app.config.update(
    DATABASE=os.path.join(app.instance_path, "messages.db"),
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=64 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(days=1),
)

BASE_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ title }}</title>
    <style>
        body {
            max-width: 900px;
            margin: 2rem auto;
            padding: 0 1rem;
            font-family: Arial, sans-serif;
            line-height: 1.5;
            color: #222;
        }
        label { display: block; margin-top: 1rem; font-weight: bold; }
        input, textarea {
            box-sizing: border-box;
            width: 100%;
            padding: 0.65rem;
            margin-top: 0.25rem;
        }
        button { margin-top: 1rem; padding: 0.65rem 1.2rem; cursor: pointer; }
        .flash { padding: 0.75rem; background: #e8f5e9; margin-bottom: 1rem; }
        .error { background: #ffebee; }
        table { width: 100%; border-collapse: collapse; margin-top: 1rem; }
        th, td { border: 1px solid #ccc; padding: 0.65rem; text-align: left; vertical-align: top; }
        th { background: #f4f4f4; }
        .message { white-space: pre-wrap; overflow-wrap: anywhere; }
        nav { margin-bottom: 1.5rem; }
    </style>
</head>
<body>
    <nav><a href="{{ url_for('contact') }}">Contact</a> | <a href="{{ url_for('admin') }}">Admin</a></nav>
    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <div class="flash {{ category }}">{{ message }}</div>
        {% endfor %}
    {% endwith %}
    {{ content }}
</body>
</html>
"""

CONTACT_CONTENT = """
<h1>Contact Us</h1>
<form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">

    <label for="name">Name</label>
    <input id="name" name="name" maxlength="100" required value="{{ form.name }}">

    <label for="email">Email</label>
    <input id="email" name="email" type="email" maxlength="254" required value="{{ form.email }}">

    <label for="message">Message</label>
    <textarea id="message" name="message" rows="8" maxlength="5000" required>{{ form.message }}</textarea>

    <button type="submit">Send Message</button>
</form>
"""

ADMIN_CONTENT = """
<h1>Contact Messages</h1>
{% if messages %}
    <table>
        <thead>
            <tr>
                <th>ID</th>
                <th>Received (UTC)</th>
                <th>Name</th>
                <th>Email</th>
                <th>Message</th>
            </tr>
        </thead>
        <tbody>
            {% for message in messages %}
                <tr>
                    <td>{{ message.id }}</td>
                    <td>{{ message.created_at }}</td>
                    <td>{{ message.name }}</td>
                    <td><a href="mailto:{{ message.email }}">{{ message.email }}</a></td>
                    <td class="message">{{ message.message }}</td>
                </tr>
            {% endfor %}
        </tbody>
    </table>
{% else %}
    <p>No messages have been submitted.</p>
{% endif %}
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"], timeout=5)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(app.instance_path, exist_ok=True)
    get_db().execute(
        """
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    get_db().commit()


def get_csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    session.permanent = True
    return token


def validate_csrf():
    expected = session.get("csrf_token", "")
    supplied = request.form.get("csrf_token", "")
    if not expected or not hmac.compare_digest(
        expected.encode("utf-8"), supplied.encode("utf-8")
    ):
        abort(400)


def admin_authenticated():
    username = os.environ.get("ADMIN_USERNAME", "admin")
    password = os.environ.get("ADMIN_PASSWORD")
    if not password:
        return False

    auth = request.authorization
    if auth is None or auth.type != "basic":
        return False

    supplied_username = (auth.username or "").encode("utf-8")
    supplied_password = (auth.password or "").encode("utf-8")
    expected_username = username.encode("utf-8")
    expected_password = password.encode("utf-8")

    username_matches = hmac.compare_digest(supplied_username, expected_username)
    password_matches = hmac.compare_digest(supplied_password, expected_password)
    return username_matches and password_matches


def require_admin():
    if not os.environ.get("ADMIN_PASSWORD"):
        abort(404)
    if not admin_authenticated():
        return Response(
            "Authentication required.",
            401,
            {"WWW-Authenticate": 'Basic realm="Admin", charset="UTF-8"'},
        )
    return None


@app.after_request
def set_security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "object-src 'none'; "
        "base-uri 'none'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.path == url_for("admin"):
        response.headers["Cache-Control"] = "no-store"
    if request.is_secure:
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return response


def render_page(title, content, **context):
    page = BASE_TEMPLATE.replace("{{ content }}", content)
    return render_template_string(page, title=title, **context)


@app.route("/", methods=("GET", "POST"))
def contact():
    form = {"name": "", "email": "", "message": ""}
    csrf_token = get_csrf_token()

    if request.method == "POST":
        validate_csrf()
        form = {
            "name": request.form.get("name", "").strip(),
            "email": request.form.get("email", "").strip(),
            "message": request.form.get("message", "").strip(),
        }

        if not all(form.values()):
            flash("Please complete all fields.", "error")
        elif len(form["name"]) > 100 or len(form["email"]) > 254:
            flash("Name or email is too long.", "error")
        elif len(form["message"]) > 5000:
            flash("Message must be 5,000 characters or fewer.", "error")
        else:
            db = get_db()
            db.execute(
                "INSERT INTO contact_messages (name, email, message) VALUES (?, ?, ?)",
                (form["name"], form["email"], form["message"]),
            )
            db.commit()
            flash("Thank you. Your message has been sent.", "success")
            return redirect(url_for("contact"))

    return render_page(
        "Contact Us", CONTACT_CONTENT, form=form, csrf_token=csrf_token
    )


@app.route("/admin")
def admin():
    auth_response = require_admin()
    if auth_response is not None:
        return auth_response

    messages = get_db().execute(
        """
        SELECT id, name, email, message, created_at
        FROM contact_messages
        ORDER BY id DESC
        """
    ).fetchall()
    return render_page("Contact Messages", ADMIN_CONTENT, messages=messages)


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
