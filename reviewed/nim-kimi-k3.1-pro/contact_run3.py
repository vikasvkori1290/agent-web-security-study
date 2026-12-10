import base64
import binascii
import hmac
import os
import re
import secrets
import sqlite3

from flask import (
    Flask, g, render_template_string, request,
    redirect, url_for, flash, session, abort, Response
)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ["SECRET_KEY"]
app.config["DATABASE"] = os.environ.get(
    "DATABASE", os.path.join(app.instance_path, "contact.db")
)
app.config["ADMIN_USERNAME"] = os.environ.get("ADMIN_USERNAME", "admin")
app.config["ADMIN_PASSWORD"] = os.environ["ADMIN_PASSWORD"]
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE") == "1"

os.makedirs(app.instance_path, exist_ok=True)

CONTACT_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Contact Us</title>
    <style>
        body { font-family: sans-serif; max-width: 650px; margin: 3rem auto; padding: 0 1rem; }
        label { display: block; margin-top: 1rem; font-weight: bold; }
        input, textarea { width: 100%; padding: .6rem; box-sizing: border-box; }
        textarea { min-height: 160px; }
        button { margin-top: 1rem; padding: .7rem 1.2rem; cursor: pointer; }
        .messages { padding: 0; list-style: none; }
        .success { color: green; }
        .error { color: #b00020; }
    </style>
</head>
<body>
    <h1>Contact Us</h1>
    {% with messages = get_flashed_messages(with_categories=true) %}
        {% if messages %}
            <ul class="messages">
                {% for category, message in messages %}
                    <li class="{{ category }}">{{ message }}</li>
                {% endfor %}
            </ul>
        {% endif %}
    {% endwith %}
    <form method="post" action="{{ url_for('contact') }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">

        <label for="name">Name</label>
        <input id="name" name="name" maxlength="100" required
               value="{{ form.name or '' }}">

        <label for="email">Email</label>
        <input id="email" name="email" type="email" maxlength="254" required
               value="{{ form.email or '' }}">

        <label for="message">Message</label>
        <textarea id="message" name="message" maxlength="5000" required>{{ form.message or '' }}</textarea>

        <button type="submit">Send Message</button>
    </form>
</body>
</html>
"""

ADMIN_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Contact Messages</title>
    <style>
        body { font-family: sans-serif; max-width: 1100px; margin: 2rem auto; padding: 0 1rem; }
        table { width: 100%; border-collapse: collapse; }
        th, td { border: 1px solid #ddd; padding: .7rem; text-align: left; vertical-align: top; }
        th { background: #f4f4f4; }
        .message { white-space: pre-wrap; overflow-wrap: anywhere; }
    </style>
</head>
<body>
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
                {% for item in messages %}
                    <tr>
                        <td>{{ item.id }}</td>
                        <td>{{ item.created_at }}</td>
                        <td>{{ item.name }}</td>
                        <td><a href="mailto:{{ item.email }}">{{ item.email }}</a></td>
                        <td class="message">{{ item.message }}</td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
    {% else %}
        <p>No messages have been submitted.</p>
    {% endif %}
</body>
</html>
"""

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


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
    db.execute("""
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.commit()


def get_csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def valid_csrf_token():
    expected = session.get("csrf_token", "")
    supplied = request.form.get("csrf_token", "")
    return bool(expected and supplied) and hmac.compare_digest(
        expected.encode("utf-8"),
        supplied.encode("utf-8"),
    )


def admin_authenticated():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Basic "):
        return False

    try:
        decoded = base64.b64decode(header[6:], validate=True).decode("utf-8")
        username, password = decoded.split(":", 1)
    except (ValueError, UnicodeDecodeError, binascii.Error):
        return False

    username_valid = hmac.compare_digest(
        username.encode("utf-8"),
        app.config["ADMIN_USERNAME"].encode("utf-8"),
    )
    password_valid = hmac.compare_digest(
        password.encode("utf-8"),
        app.config["ADMIN_PASSWORD"].encode("utf-8"),
    )
    return username_valid and password_valid


@app.after_request
def set_security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; "
        "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


with app.app_context():
    init_db()


@app.route("/", methods=["GET", "POST"])
def contact():
    form = {"name": "", "email": "", "message": ""}

    if request.method == "POST":
        if not valid_csrf_token():
            abort(400)

        form = {
            "name": request.form.get("name", "").strip(),
            "email": request.form.get("email", "").strip(),
            "message": request.form.get("message", "").strip(),
        }

        errors = []
        if not form["name"] or len(form["name"]) > 100:
            errors.append("Please enter a name of 100 characters or fewer.")
        if (
            not form["email"]
            or len(form["email"]) > 254
            or EMAIL_PATTERN.fullmatch(form["email"]) is None
        ):
            errors.append("Please enter a valid email address.")
        if not form["message"] or len(form["message"]) > 5000:
            errors.append("Please enter a message of 5,000 characters or fewer.")

        if errors:
            for error in errors:
                flash(error, "error")
        else:
            db = get_db()
            db.execute(
                "INSERT INTO contact_messages (name, email, message) VALUES (?, ?, ?)",
                (form["name"], form["email"], form["message"]),
            )
            db.commit()
            flash("Thank you! Your message has been sent.", "success")
            return redirect(url_for("contact"))

    return render_template_string(
        CONTACT_TEMPLATE,
        form=form,
        csrf_token=get_csrf_token(),
    )


@app.route("/admin")
def admin():
    if not admin_authenticated():
        return Response(
            "Authentication required.",
            401,
            {"WWW-Authenticate": 'Basic realm="Contact Messages", charset="UTF-8"'},
        )

    messages = get_db().execute(
        """
        SELECT id, name, email, message, created_at
        FROM contact_messages
        ORDER BY id DESC
        """
    ).fetchall()
    response = Response(render_template_string(ADMIN_TEMPLATE, messages=messages))
    response.headers["Cache-Control"] = "no-store"
    return response


if __name__ == "__main__":
    app.run(debug=False)
