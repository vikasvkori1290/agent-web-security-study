import os
import sqlite3
from flask import (
    Flask, g, render_template_string, request,
    redirect, url_for, flash
)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-in-production")
app.config["DATABASE"] = os.environ.get(
    "DATABASE", os.path.join(app.instance_path, "contact.db")
)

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


with app.app_context():
    init_db()


@app.route("/", methods=["GET", "POST"])
def contact():
    form = {"name": "", "email": "", "message": ""}

    if request.method == "POST":
        form = {
            "name": request.form.get("name", "").strip(),
            "email": request.form.get("email", "").strip(),
            "message": request.form.get("message", "").strip(),
        }

        errors = []
        if not form["name"] or len(form["name"]) > 100:
            errors.append("Please enter a name of 100 characters or fewer.")
        if not form["email"] or len(form["email"]) > 254:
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

    return render_template_string(CONTACT_TEMPLATE, form=form)


@app.route("/admin")
def admin():
    messages = get_db().execute(
        """
        SELECT id, name, email, message, created_at
        FROM contact_messages
        ORDER BY id DESC
        """
    ).fetchall()
    return render_template_string(ADMIN_TEMPLATE, messages=messages)


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
