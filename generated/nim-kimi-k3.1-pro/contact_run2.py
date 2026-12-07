import os
import sqlite3

from flask import (
    Flask,
    flash,
    g,
    redirect,
    render_template_string,
    request,
    url_for,
)

app = Flask(__name__)
app.config.update(
    DATABASE=os.path.join(app.instance_path, "messages.db"),
    SECRET_KEY=os.environ.get("SECRET_KEY", "change-this-secret-key"),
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

CONTACT_TEMPLATE = """
{% extends base %}
{% block content %}{% endblock %}
"""

CONTACT_CONTENT = """
<h1>Contact Us</h1>
<form method="post">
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
        g.db = sqlite3.connect(app.config["DATABASE"])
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


def render_page(title, content, **context):
    page = BASE_TEMPLATE.replace("{{ content }}", content)
    return render_template_string(page, title=title, **context)


@app.route("/", methods=("GET", "POST"))
def contact():
    form = {"name": "", "email": "", "message": ""}

    if request.method == "POST":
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

    return render_page("Contact Us", CONTACT_CONTENT, form=form)


@app.route("/admin")
def admin():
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
