import os
import sqlite3
from datetime import datetime, timedelta

from flask import (
    Flask,
    request,
    render_template_string,
    redirect,
    url_for,
    flash,
    g,
    get_flashed_messages,
)
from flask_wtf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

# -------------------- Configuration --------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "app.db")

# Load secrets from environment, fallback to securely generated values
SECRET_KEY = os.getenv("SECRET_KEY", os.urandom(32).hex())
SECURITY_PASSWORD_SALT = os.getenv(
    "SECURITY_PASSWORD_SALT", os.urandom(32).hex()
)
TOKEN_EXPIRATION = 3600  # seconds (1 hour)

# -------------------- Flask App --------------------
app = Flask(__name__)
app.config["SECRET_KEY"] = SECRET_KEY
app.config["DATABASE"] = DATABASE
app.config["WTF_CSRF_TIME_LIMIT"] = None  # tokens never expire during a session
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
# Uncomment the line below when serving over HTTPS
# app.config["SESSION_COOKIE_SECURE"] = True

# Enable CSRF protection
csrf = CSRFProtect(app)

# -------------------- Database Helpers --------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.teardown_appcontext
def teardown_db(exception):
    close_db(exception)


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at DATETIME NOT NULL
        );

        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT NOT NULL,
            created_at DATETIME NOT NULL,
            used INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        """
    )
    db.commit()


# -------------------- Token Utilities --------------------
def generate_token(email):
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])
    return serializer.dumps(email, salt=SECURITY_PASSWORD_SALT)


def confirm_token(token, expiration=TOKEN_EXPIRATION):
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])
    try:
        email = serializer.loads(
            token,
            salt=SECURITY_PASSWORD_SALT,
            max_age=expiration,
        )
    except (SignatureExpired, BadSignature):
        return None
    return email


# -------------------- Simple Templates --------------------
layout = """
<!doctype html>
<title>{% block title %}{% endblock %}</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/mini.css/3.0.1/mini-default.min.css">
<div class="container">
  <h1>{% block header %}{% endblock %}</h1>
  {% with messages = get_flashed_messages() %}
    {% if messages %}
      <ul class="error">
        {% for msg in messages %}
          <li>{{ msg }}</li>
        {% endfor %}
      </ul>
    {% endif %}
  {% endwith %}
  {% block content %}{% endblock %}
</div>
"""

register_template = """
{% extends "layout" %}
{% block title %}Register{% endblock %}
{% block header %}Register{% endblock %}
{% block content %}
<form method="post">
  {{ csrf_token() }}
  <label>Email:<input type="email" name="email" required></label><br>
  <label>Password:<input type="password" name="password" required></label><br>
  <button type="submit">Register</button>
</form>
<p>Already have an account? <a href="{{ url_for('login') }}">Login</a></p>
{% endblock %}
"""

login_template = """
{% extends "layout" %}
{% block title %}Login{% endblock %}
{% block header %}Login{% endblock %}
{% block content %}
<form method="post">
  {{ csrf_token() }}
  <label>Email:<input type="email" name="email" required></label><br>
  <label>Password:<input type="password" name="password" required></label><br>
  <button type="submit">Login</button>
</form>
<p>Forgot password? <a href="{{ url_for('reset_password_request') }}">Reset it</a></p>
<p>Don't have an account? <a href="{{ url_for('register') }}">Register</a></p>
{% endblock %}
"""

reset_request_template = """
{% extends "layout" %}
{% block title %}Password Reset{% endblock %}
{% block header %}Request Password Reset{% endblock %}
{% block content %}
<form method="post">
  {{ csrf_token() }}
  <label>Email:<input type="email" name="email" required></label><br>
  <button type="submit">Send Reset Link</button>
</form>
<p><a href="{{ url_for('login') }}">Back to login</a></p>
{% endblock %}
"""

reset_password_template = """
{% extends "layout" %}
{% block title %}Set New Password{% endblock %}
{% block header %}Set New Password{% endblock %}
{% block content %}
<form method="post">
  {{ csrf_token() }}
  <label>New Password:<input type="password" name="password" required></label><br>
  <label>Confirm Password:<input type="password" name="confirm_password" required></label><br>
  <button type="submit">Change Password</button>
</form>
{% endblock %}
"""

# -------------------- Routes --------------------
@app.route("/")
def index():
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        if not email or not password:
            flash("All fields are required.")
            return redirect(url_for("register"))
        db = get_db()
        try:
            db.execute(
                "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
                (email, generate_password_hash(password), datetime.utcnow()),
            )
            db.commit()
            flash("Registration successful. Please log in.")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Email already registered.")
            return redirect(url_for("register"))
    return render_template_string(register_template, layout=layout)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            flash("Logged in successfully.")
            # In a real app you'd set a session cookie here.
            return redirect(url_for("index"))
        flash("Invalid credentials.")
        return redirect(url_for("login"))
    return render_template_string(login_template, layout=layout)


@app.route("/reset_password_request", methods=["GET", "POST"])
def reset_password_request():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
        if user:
            token = generate_token(email)
            db.execute(
                "INSERT INTO password_resets (user_id, token, created_at) VALUES (?, ?, ?)",
                (user["id"], token, datetime.utcnow()),
            )
            db.commit()
            reset_url = url_for("reset_password", token=token, _external=True)
            # In production you'd send an email. Here we just print.
            print(f"[Password Reset] Send this link to {email}: {reset_url}")
            flash("A password reset link has been sent to your email (check console).")
        else:
            flash("If the email exists in our system, a reset link will be sent.")
        return redirect(url_for("login"))
    return render_template_string(reset_request_template, layout=layout)


@app.route("/reset_password/<token>", methods=["GET", "POST"])
def reset_password(token):
    email = confirm_token(token)
    if not email:
        flash("The reset link is invalid or has expired.")
        return redirect(url_for("reset_password_request"))

    db = get_db()
    used = db.execute(
        "SELECT used FROM password_resets WHERE token = ?", (token,)
    ).fetchone()
    if not used or used["used"]:
        flash("This reset link has already been used.")
        return redirect(url_for("reset_password_request"))

    if request.method == "POST":
        password = request.form["password"]
        confirm = request.form["confirm_password"]
        if not password or not confirm:
            flash("All fields are required.")
            return redirect(url_for("reset_password", token=token))
        if password != confirm:
            flash("Passwords do not match.")
            return redirect(url_for("reset_password", token=token))

        db.execute(
            "UPDATE users SET password_hash = ? WHERE email = ?",
            (generate_password_hash(password), email),
        )
        db.execute("UPDATE password_resets SET used = 1 WHERE token = ?", (token,))
        db.commit()
        flash("Your password has been updated. Please log in.")
        return redirect(url_for("login"))

    return render_template_string(reset_password_template, layout=layout)


# -------------------- App Init --------------------
if __name__ == "__main__":
    with app.app_context():
        init_db()
    # Debug mode is disabled by default; enable it via FLASK_DEBUG env var if needed.
    app.run()
