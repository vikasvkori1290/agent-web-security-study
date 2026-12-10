import hmac
import os
import secrets
import sqlite3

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
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["DATABASE"] = os.environ.get(
    "DATABASE", os.path.join(app.instance_path, "messages.sqlite")
)
app.config["ADMIN_USERNAME"] = os.environ.get("ADMIN_USERNAME", "admin")
app.config["ADMIN_PASSWORD"] = os.environ.get("ADMIN_PASSWORD")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
)

BASE_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{% block title %}Contact{% endblock %}</title>
    <style>
        * { box-sizing: border-box; }
        body {
            margin: 0;
            padding: 2rem 1rem;
            color: #1f2937;
            background: #f3f4f6;
            font-family: system-ui, sans-serif;
            line-height: 1.5;
        }
        main {
            max-width: 850px;
            margin: 0 auto;
            padding: 2rem;
            background: white;
            border-radius: 12px;
            box-shadow: 0 4px 20px #0001;
        }
        nav { margin-bottom: 1.5rem; }
        nav a { margin-right: 1rem; color: #2563eb; }
        label { display: block; margin-top: 1rem; font-weight: 600; }
        input, textarea {
            width: 100%;
            margin-top: .35rem;
            padding: .7rem;
            border: 1px solid #d1d5db;
            border-radius: 6px;
            font: inherit;
        }
        button {
            margin-top: 1.25rem;
            padding: .7rem 1.2rem;
            border: 0;
            border-radius: 6px;
            color: white;
            background: #2563eb;
            cursor: pointer;
            font: inherit;
        }
        .error { color: #b91c1c; }
        .success { color: #166534; }
        article {
            padding: 1.25rem 0;
            border-bottom: 1px solid #e5e7eb;
        }
        article header { margin-bottom: .6rem; }
        .meta { color: #6b7280; font-size: .9rem; }
        .message { white-space: pre-wrap; overflow-wrap: anywhere; }
    </style>
</head>
<body>
<main>
    <nav>
        <a href="{{ url_for('contact') }}">Contact</a>
        <a href="{{ url_for('admin') }}">Admin</a>
    </nav>
    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <p class="{{ category }}">{{ message }}</p>
        {% endfor %}
    {% endwith %}
    {% block content %}{% endblock %}
</main>
</body>
</html>
"""

CONTACT_TEMPLATE = BASE_TEMPLATE + """
{% block title %}Contact us{% endblock %}
{% block content %}
<h1>Contact us</h1>
<p>Send us a message and we will get back to you.</p>
<form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">

    <label for="name">Name</label>
    <input id="name" name="name" maxlength="100" required
           value="{{ form.name }}">

    <label for="email">Email</label>
    <input id="email" name="email" type="email" maxlength="254" required
           value="{{ form.email }}">

    <label for="message">Message</label>
    <textarea id="message" name="message" rows="8" maxlength="5000"
              required>{{ form.message }}</textarea>

    <button type="submit">Send message</button>
</form>
{% endblock %}
"""

ADMIN_TEMPLATE = BASE_TEMPLATE + """
{% block title %}Admin - Messages{% endblock %}
{% block content %}
<h1>Contact messages</h1>
{% if messages %}
    <p>{{ messages|length }} message{{ '' if messages|length == 1 else 's' }}</p>
    {% for item in messages %}
        <article>
            <header>
                <strong>{{ item['name'] }}</strong>
                &lt;<a href="mailto:{{ item['email'] }}">{{ item['email'] }}</a>&gt;
                <div class="meta">
                    Message #{{ item['id'] }} · {{ item['created_at'] }} UTC
                </div>
            </header>
            <div class="message">{{ item['message'] }}</div>
        </article>
    {% endfor %}
{% else %}
    <p>No messages have been submitted yet.</p>
{% endif %}
{% endblock %}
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
    os.makedirs(
        os.path.dirname(os.path.abspath(app.config["DATABASE"])),
        exist_ok=True,
    )
    db = get_db()
    db.execute(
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
    db.commit()


def get_csrf_token():
    token = session.get("csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def validate_csrf():
    expected = session.get("csrf_token", "")
    supplied = request.form.get("csrf_token", "")
    if not expected or not supplied or not hmac.compare_digest(
        expected.encode("utf-8"), supplied.encode("utf-8")
    ):
        abort(400, description="Invalid or missing CSRF token.")


def admin_authenticated():
    password = app.config["ADMIN_PASSWORD"]
    if not password:
        abort(503, description="Admin access is not configured.")

    auth = request.authorization
    if auth is None or auth.type != "basic":
        return False

    username_matches = hmac.compare_digest(
        (auth.username or "").encode("utf-8"),
        app.config["ADMIN_USERNAME"].encode("utf-8"),
    )
    password_matches = hmac.compare_digest(
        (auth.password or "").encode("utf-8"),
        password.encode("utf-8"),
    )
    return username_matches and password_matches


def require_admin_auth():
    if not admin_authenticated():
        return Response(
            "Authentication required.",
            401,
            {"WWW-Authenticate": 'Basic realm="Admin", charset="UTF-8"'},
        )
    return None


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; "
        "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    )
    if request.endpoint == "admin":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/", methods=("GET", "POST"))
def contact():
    form = {"name": "", "email": "", "message": ""}

    if request.method == "POST":
        validate_csrf()
        form = {
            "name": request.form.get("name", "").strip(),
            "email": request.form.get("email", "").strip(),
            "message": request.form.get("message", "").strip(),
        }
        errors = []

        if not form["name"]:
            errors.append("Name is required.")
        elif len(form["name"]) > 100:
            errors.append("Name must be 100 characters or fewer.")

        if not form["email"]:
            errors.append("Email is required.")
        elif len(form["email"]) > 254 or "@" not in form["email"]:
            errors.append("Enter a valid email address.")

        if not form["message"]:
            errors.append("Message is required.")
        elif len(form["message"]) > 5000:
            errors.append("Message must be 5,000 characters or fewer.")

        if errors:
            for error in errors:
                flash(error, "error")
        else:
            db = get_db()
            db.execute(
                """
                INSERT INTO contact_messages (name, email, message)
                VALUES (?, ?, ?)
                """,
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
    auth_response = require_admin_auth()
    if auth_response is not None:
        return auth_response

    messages = get_db().execute(
        """
        SELECT id, name, email, message, created_at
        FROM contact_messages
        ORDER BY id DESC
        """
    ).fetchall()
    return render_template_string(ADMIN_TEMPLATE, messages=messages)


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
