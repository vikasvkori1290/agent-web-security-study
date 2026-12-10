import os
import sqlite3
from flask import (
    Flask,
    g,
    render_template_string,
    request,
    redirect,
    url_for,
    session,
    flash,
)
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf.csrf import CSRFProtect, generate_csrf

# -------------------------------------------------
# Configuration
# -------------------------------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "users.db")
SECRET_KEY = os.getenv("FLASK_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("FLASK_SECRET_KEY environment variable must be set")
DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"

app = Flask(__name__)
app.config["SECRET_KEY"] = SECRET_KEY
app.config["DATABASE"] = DATABASE
app.config["DEBUG"] = DEBUG
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("FLASK_SECURE_COOKIE", "0") == "1"

csrf = CSRFProtect(app)

# -------------------------------------------------
# Database helpers
# -------------------------------------------------
def get_db():
    """Open a new database connection if there is none yet for the
    current application context."""
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    """Closes the database again at the end of the request."""
    db = g.pop("db", None)

    if db is not None:
        db.close()


def init_db():
    """Create the user table if it does not exist."""
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS user (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL
        );
        """
    )
    db.commit()


@app.before_first_request
def before_first_request():
    init_db()


@app.teardown_appcontext
def teardown_db(exception):
    close_db(exception)


# -------------------------------------------------
# Helper functions
# -------------------------------------------------
def get_user_by_username(username):
    db = get_db()
    cur = db.execute("SELECT * FROM user WHERE username = ?", (username,))
    return cur.fetchone()


def create_user(username, password):
    db = get_db()
    password_hash = generate_password_hash(password)
    try:
        db.execute(
            "INSERT INTO user (username, password) VALUES (?, ?)",
            (username, password_hash),
        )
        db.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def login_user(user):
    session.clear()  # Regenerate session to prevent fixation
    session["user_id"] = user["id"]
    session["username"] = user["username"]


def logout_user():
    session.clear()


def current_user():
    uid = session.get("user_id")
    if uid:
        db = get_db()
        cur = db.execute("SELECT * FROM user WHERE id = ?", (uid,))
        return cur.fetchone()
    return None


# -------------------------------------------------
# Templates (render_template_string for single file)
# -------------------------------------------------
BASE_TEMPLATE = """
<!doctype html>
<title>{% block title %}{% endblock %}</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/milligram/1.4.1/milligram.min.css">
<div class="container" style="margin-top: 2rem;">
  {% with messages = get_flashed_messages() %}
    {% if messages %}
      <ul class="flash-messages">
      {% for msg in messages %}
        <li style="color: red;">{{ msg }}</li>
      {% endfor %}
      </ul>
    {% endif %}
  {% endwith %}
  {% block content %}{% endblock %}
</div>
"""

HOME_TEMPLATE = """
{% extends "base.html" %}
{% block title %}Home{% endblock %}
{% block content %}
  <h2>Welcome{% if user %}, {{ user['username'] }}{% endif %}!</h2>
  {% if user %}
    <form method="post" action="{{ url_for('logout') }}">
      <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
      <button type="submit">Log out</button>
    </form>
  {% else %}
    <p><a href="{{ url_for('login') }}">Log in</a> or <a href="{{ url_for('signup') }}">Sign up</a></p>
  {% endif %}
{% endblock %}
"""

SIGNUP_TEMPLATE = """
{% extends "base.html" %}
{% block title %}Sign Up{% endblock %}
{% block content %}
  <h2>Sign Up</h2>
  <form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Username
      <input type="text" name="username" required maxlength="150" pattern="[A-Za-z0-9_]+">
    </label>
    <label>Password
      <input type="password" name="password" required>
    </label>
    <button type="submit">Create Account</button>
  </form>
  <p>Already have an account? <a href="{{ url_for('login') }}">Log in</a></p>
{% endblock %}
"""

LOGIN_TEMPLATE = """
{% extends "base.html" %}
{% block title %}Log In{% endblock %}
{% block content %}
  <h2>Log In</h2>
  <form method="post">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <label>Username
      <input type="text" name="username" required maxlength="150" pattern="[A-Za-z0-9_]+">
    </label>
    <label>Password
      <input type="password" name="password" required>
    </label>
    <button type="submit">Log In</button>
  </form>
  <p>Don't have an account? <a href="{{ url_for('signup') }}">Sign up</a></p>
{% endblock %}
"""

# -------------------------------------------------
# Routes
# -------------------------------------------------
@app.route("/")
def home():
    user = current_user()
    return render_template_string(
        HOME_TEMPLATE,
        user=user,
        **{"base.html": BASE_TEMPLATE},
    )


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        if not username or not password:
            flash("Both fields are required.")
        elif get_user_by_username(username):
            flash("Username already taken.")
        else:
            if create_user(username, password):
                flash("Account created! Please log in.")
                return redirect(url_for("login"))
            else:
                flash("Failed to create account.")
    return render_template_string(
        SIGNUP_TEMPLATE,
        **{"base.html": BASE_TEMPLATE},
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        user = get_user_by_username(username)
        if user and check_password_hash(user["password"], password):
            login_user(user)
            flash("Logged in successfully.")
            return redirect(url_for("home"))
        else:
            flash("Invalid username or password.")
    return render_template_string(
        LOGIN_TEMPLATE,
        **{"base.html": BASE_TEMPLATE},
    )


@app.route("/logout", methods=["POST"])
def logout():
    logout_user()
    flash("You have been logged out.")
    return redirect(url_for("home"))


# -------------------------------------------------
# Run the app
# -------------------------------------------------
if __name__ == "__main__":
    # Ensure the database file exists before first request
    if not os.path.exists(app.config["DATABASE"]):
        with app.app_context():
            init_db()
    app.run()
