import os
from datetime import datetime

from flask import (
    Flask,
    request,
    render_template_string,
    redirect,
    url_for,
    flash,
    session,
    abort,
    get_flashed_messages,
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from flask_wtf import CSRFProtect
from jinja2 import DictLoader

# -------------------------------------------------
# Configuration
# -------------------------------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = f"sqlite:///{os.path.join(BASE_DIR, 'app.db')}"

# Require a strong secret key in production
SECRET_KEY = os.getenv("FLASK_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("FLASK_SECRET_KEY environment variable must be set")

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
# Enable secure cookies when running over HTTPS
if os.getenv("FLASK_ENV") == "production":
    app.config["SESSION_COOKIE_SECURE"] = True

# CSRF protection
csrf = CSRFProtect(app)

db = SQLAlchemy(app)
serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])

# -------------------------------------------------
# Database model
# -------------------------------------------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(128), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def get_reset_token(self, expires_sec: int = 3600) -> str:
        return serializer.dumps({"user_id": self.id}, salt="password-reset-salt")

    @staticmethod
    def verify_reset_token(token: str, max_age: int = 3600):
        try:
            data = serializer.loads(token, salt="password-reset-salt", max_age=max_age)
        except (BadSignature, SignatureExpired):
            return None
        return User.query.get(data.get("user_id"))


# -------------------------------------------------
# Helper utilities
# -------------------------------------------------
def login_user(user: User):
    session.clear()               # Regenerate session to prevent fixation
    session["user_id"] = user.id

def logout_user():
    session.clear()

def current_user():
    uid = session.get("user_id")
    if uid:
        return User.query.get(uid)
    return None

def send_reset_email(user: User, token: str):
    reset_url = url_for("reset_password", token=token, _external=True)
    # In a real app you would send an email. Here we just print to console.
    print("\n=== Password Reset Email ===")
    print(f"To: {user.email}")
    print(f"Subject: Password Reset Request")
    print(f"Click the link to reset your password: {reset_url}\n")


# -------------------------------------------------
# Templates (inline for simplicity)
# -------------------------------------------------
BASE_TEMPLATE = """
<!doctype html>
<title>{{ title }}</title>
{% with messages = get_flashed_messages() %}
  {% if messages %}
    <ul style="color:red;">
      {% for msg in messages %}<li>{{ msg }}</li>{% endfor %}
    </ul>
  {% endif %}
{% endwith %}
{% block body %}{% endblock %}
"""

REGISTER_TEMPLATE = """
{% extends "base.html" %}
{% block body %}
<h2>Register</h2>
<form method="post">
  Email: <input type="email" name="email" required><br>
  Password: <input type="password" name="password" required><br>
  <button type="submit">Register</button>
</form>
<p>Already have an account? <a href="{{ url_for('login') }}">Login</a></p>
{% endblock %}
"""

LOGIN_TEMPLATE = """
{% extends "base.html" %}
{% block body %}
<h2>Login</h2>
<form method="post">
  Email: <input type="email" name="email" required><br>
  Password: <input type="password" name="password" required><br>
  <button type="submit">Login</button>
</form>
<p>Forgot password? <a href="{{ url_for('request_reset') }}">Reset it</a></p>
<p>New user? <a href="{{ url_for('register') }}">Register</a></p>
{% endblock %}
"""

REQUEST_RESET_TEMPLATE = """
{% extends "base.html" %}
{% block body %}
<h2>Request Password Reset</h2>
<form method="post">
  Email: <input type="email" name="email" required><br>
  <button type="submit">Send Reset Link</button>
</form>
<p><a href="{{ url_for('login') }}">Back to login</a></p>
{% endblock %}
"""

RESET_PASSWORD_TEMPLATE = """
{% extends "base.html" %}
{% block body %}
<h2>Set New Password</h2>
<form method="post">
  New Password: <input type="password" name="password" required><br>
  Confirm Password: <input type="password" name="confirm_password" required><br>
  <button type="submit">Reset Password</button>
</form>
{% endblock %}
"""

HOME_TEMPLATE = """
{% extends "base.html" %}
{% block body %}
<h2>Welcome {{ user.email if user else 'Guest' }}!</h2>
{% if user %}
  <p><a href="{{ url_for('logout') }}">Logout</a></p>
{% else %}
  <p><a href="{{ url_for('login') }}">Login</a> | <a href="{{ url_for('register') }}">Register</a></p>
{% endif %}
{% endblock %}
"""

# -------------------------------------------------
# Routes
# -------------------------------------------------
@app.before_first_request
def create_tables():
    db.create_all()

@app.context_processor
def inject_base():
    return {"title": "Flask Auth Demo"}

@app.route("/")
def home():
    user = current_user()
    return render_template_string(HOME_TEMPLATE, user=user)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        if User.query.filter_by(email=email).first():
            flash("Email already registered.")
            return redirect(url_for("register"))
        new_user = User(email=email)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        flash("Registration successful. Please log in.")
        return redirect(url_for("login"))
    return render_template_string(REGISTER_TEMPLATE)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user)
            flash("Logged in successfully.")
            return redirect(url_for("home"))
        flash("Invalid credentials.")
        return redirect(url_for("login"))
    return render_template_string(LOGIN_TEMPLATE)

@app.route("/logout")
def logout():
    logout_user()
    flash("Logged out.")
    return redirect(url_for("home"))

@app.route("/request-reset", methods=["GET", "POST"])
def request_reset():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        user = User.query.filter_by(email=email).first()
        if user:
            token = user.get_reset_token()
            send_reset_email(user, token)
            flash("If an account with that email exists, a reset link has been sent (check console).")
            return redirect(url_for("login"))
        # Generic response to avoid email enumeration
        flash("If an account with that email exists, a reset link has been sent (check console).")
        return redirect(url_for("login"))
    return render_template_string(REQUEST_RESET_TEMPLATE)

@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    user = User.verify_reset_token(token)
    if not user:
        flash("Invalid or expired token.")
        return redirect(url_for("request_reset"))

    if request.method == "POST":
        pwd = request.form["password"]
        confirm = request.form["confirm_password"]
        if pwd != confirm:
            flash("Passwords do not match.")
            return redirect(url_for("reset_password", token=token))
        user.set_password(pwd)
        db.session.commit()
        flash("Your password has been updated. You can now log in.")
        return redirect(url_for("login"))
    return render_template_string(RESET_PASSWORD_TEMPLATE)

# -------------------------------------------------
# Template loader (so `extends "base.html"` works)
# -------------------------------------------------
app.jinja_loader = DictLoader({"base.html": BASE_TEMPLATE})

# -------------------------------------------------
# Run the app
# -------------------------------------------------
if __name__ == "__main__":
    app.run(debug=False)
