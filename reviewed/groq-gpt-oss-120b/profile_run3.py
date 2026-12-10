import os
from flask import (
    Flask,
    request,
    redirect,
    url_for,
    render_template_string,
    flash,
    g,
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager,
    UserMixin,
    login_user,
    logout_user,
    login_required,
    current_user,
)
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf import CSRFProtect

app = Flask(__name__)

# ---- Configuration ----
app.config["SECRET_KEY"] = os.getenv(
    "FLASK_SECRET_KEY", "change_this_to_a_random_secret"
)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///app.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
# Only set SECURE flag when running over HTTPS
app.config["SESSION_COOKIE_SECURE"] = os.getenv("FLASK_COOKIE_SECURE", "0") == "1"

# ---- Extensions ----
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
csrf = CSRFProtect(app)


# ---------- Models ----------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    name = db.Column(db.String(120), nullable=True)
    email = db.Column(db.String(120), nullable=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


# ---------- Login manager ----------
@login_manager.user_loader
def load_user(user_id):
    try:
        return User.query.get(int(user_id))
    except (ValueError, TypeError):
        return None


# ---------- Routes ----------
@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("profile"))
    return redirect(url_for("login"))


# Registration
@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("profile"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()

        if not username or not password:
            flash("Username and password are required.", "danger")
        elif User.query.filter_by(username=username).first():
            flash("Username already taken.", "danger")
        else:
            user = User(username=username, name=name or None, email=email or None)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash("Registration successful. Please log in.", "success")
            return redirect(url_for("login"))

    return render_template_string(
        """
    <!doctype html>
    <title>Register</title>
    <h2>Register</h2>
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% for category, message in messages %}
        <p style="color: {% if category == 'danger' %}red{% else %}green{% endif %};">{{ message }}</p>
      {% endfor %}
    {% endwith %}
    <form method="post">
        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
        <label>Username: <input name="username" required></label><br>
        <label>Password: <input type="password" name="password" required></label><br>
        <label>Name: <input name="name"></label><br>
        <label>Email: <input name="email"></label><br>
        <button type="submit">Register</button>
    </form>
    <p>Already have an account? <a href="{{ url_for('login') }}">Log in</a></p>
    """
    )



# Login
@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("profile"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            flash("Logged in successfully.", "success")
            return redirect(url_for("profile"))
        else:
            flash("Invalid username or password.", "danger")

    return render_template_string(
        """
    <!doctype html>
    <title>Login</title>
    <h2>Login</h2>
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% for category, message in messages %}
        <p style="color: {% if category == 'danger' %}red{% else %}green{% endif %};">{{ message }}</p>
      {% endfor %}
    {% endwith %}
    <form method="post">
        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
        <label>Username: <input name="username" required></label><br>
        <label>Password: <input type="password" name="password" required></label><br>
        <button type="submit">Log In</button>
    </form>
    <p>Don’t have an account? <a href="{{ url_for('register') }}">Register</a></p>
    """
    )


# Logout
@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# Profile – view & update own name & email
@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        new_name = request.form.get("name", "").strip()
        new_email = request.form.get("email", "").strip()

        current_user.name = new_name or None
        current_user.email = new_email or None
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("profile"))

    return render_template_string(
        """
    <!doctype html>
    <title>Profile</title>
    <h2>Your Profile</h2>
    <p><strong>Username:</strong> {{ current_user.username }}</p>
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% for category, message in messages %}
        <p style="color: {% if category == 'danger' %}red{% else %}green{% endif %};">{{ message }}</p>
      {% endfor %}
    {% endwith %}
    <form method="post">
        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
        <label>Name: <input name="name" value="{{ current_user.name or '' }}"></label><br>
        <label>Email: <input name="email" value="{{ current_user.email or '' }}"></label><br>
        <button type="submit">Update</button>
    </form>
    <p><a href="{{ url_for('logout') }}">Log out</a></p>
    """
    )


# ---------- CLI command to initialise DB ----------
@app.cli.command("init-db")
def init_db():
    """Create the database tables."""
    db.create_all()
    print("Database tables created.")


# ---------- Ensure DB exists before first request ----------
@app.before_first_request
def create_tables():
    if not os.path.exists("app.db"):
        db.create_all()


if __name__ == "__main__":
    # Use environment variable to control debug mode; default to False
    debug_mode = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(debug=debug_mode)
