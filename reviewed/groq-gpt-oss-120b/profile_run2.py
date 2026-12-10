import os
import re
from flask import (
    Flask, request, redirect, url_for, flash,
    render_template_string, abort
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user,
    login_required, logout_user, current_user
)
from flask_wtf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash

# ---------- App Configuration ----------
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('FLASK_SECRET_KEY')
if not app.config['SECRET_KEY']:
    raise RuntimeError('FLASK_SECRET_KEY environment variable must be set')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///app.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
# Enable Secure flag only when running over HTTPS
app.config['SESSION_COOKIE_SECURE'] = os.getenv('FLASK_COOKIE_SECURE', '0') == '1'

# ---------- Extensions ----------
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.session_protection = 'strong'
csrf = CSRFProtect(app)

# ---------- Models ----------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(150), nullable=True)
    email = db.Column(db.String(150), nullable=True)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


# ---------- Login Manager ----------
@login_manager.user_loader
def load_user(user_id):
    try:
        return User.query.get(int(user_id))
    except (ValueError, TypeError):
        return None


# ---------- Database init ----------
@app.before_first_request
def create_tables():
    db.create_all()


# ---------- Helpers ----------
def is_valid_email(email: str) -> bool:
    if not email:
        return True
    # Simple email regex
    return re.fullmatch(r"[^@]+@[^@]+\.[^@]+", email) is not None


# ---------- Routes ----------
@app.route('/')
def index():
    return redirect(url_for('profile' if current_user.is_authenticated else 'login'))


# ----- Register -----
register_template = """
<!doctype html>
<title>Register</title>
<h2>Register</h2>
<form method="post">
  <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
  <p><input name="username" placeholder="Username" required></p>
  <p><input type="password" name="password" placeholder="Password" required></p>
  <p><input name="name" placeholder="Full Name"></p>
  <p><input name="email" placeholder="Email"></p>
  <p><button type="submit">Register</button></p>
</form>
<p>Already have an account? <a href="{{ url_for('login') }}">Login</a></p>
{% with messages = get_flashed_messages() %}
  {% if messages %}
    <ul style="color:red;">
    {% for msg in messages %}
      <li>{{ msg }}</li>
    {% endfor %}
    </ul>
  {% endif %}
{% endwith %}
"""

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('profile'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()

        if not username:
            flash('Username cannot be empty.')
            return render_template_string(register_template)

        if User.query.filter_by(username=username).first():
            flash('Username already taken.')
            return render_template_string(register_template)

        if len(password) < 8:
            flash('Password must be at least 8 characters long.')
            return render_template_string(register_template)

        if not is_valid_email(email):
            flash('Invalid email address.')
            return render_template_string(register_template)

        user = User(username=username, name=name or None, email=email or None)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash('Registration successful. Please log in.')
        return redirect(url_for('login'))

    return render_template_string(register_template)


# ----- Login -----
login_template = """
<!doctype html>
<title>Login</title>
<h2>Login</h2>
<form method="post">
  <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
  <p><input name="username" placeholder="Username" required></p>
  <p><input type="password" name="password" placeholder="Password" required></p>
  <p><button type="submit">Login</button></p>
</form>
<p>Don't have an account? <a href="{{ url_for('register') }}">Register</a></p>
{% with messages = get_flashed_messages() %}
  {% if messages %}
    <ul style="color:red;">
    {% for msg in messages %}
      <li>{{ msg }}</li>
    {% endfor %}
    </ul>
  {% endif %}
{% endwith %}
"""

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('profile'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            flash('Logged in successfully.')
            return redirect(url_for('profile'))
        flash('Invalid username or password.')
    return render_template_string(login_template)


# ----- Logout -----
@app.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    flash('You have been logged out.')
    return redirect(url_for('login'))


# ----- Profile (view & update) -----
profile_template = """
<!doctype html>
<title>Profile</title>
<h2>My Profile</h2>
<form method="post">
  <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
  <p>Username: <strong>{{ user.username }}</strong></p>
  <p><label>Name: <input name="name" value="{{ user.name or '' }}"></label></p>
  <p><label>Email: <input name="email" value="{{ user.email or '' }}"></label></p>
  <p><button type="submit">Update</button></p>
</form>

<form method="post" action="{{ url_for('logout') }}">
  <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
  <button type="submit">Logout</button>
</form>

{% with messages = get_flashed_messages() %}
  {% if messages %}
    <ul style="color:green;">
    {% for msg in messages %}
      <li>{{ msg }}</li>
    {% endfor %}
    </ul>
  {% endif %}
{% endwith %}
"""

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        new_name = request.form.get('name', '').strip()
        new_email = request.form.get('email', '').strip()

        if not is_valid_email(new_email):
            flash('Invalid email address.')
            return redirect(url_for('profile'))

        current_user.name = new_name if new_name else None
        current_user.email = new_email if new_email else None
        db.session.commit()
        flash('Profile updated successfully.')
        return redirect(url_for('profile'))

    return render_template_string(profile_template, user=current_user)


# ---------- Run ----------
if __name__ == '__main__':
    # Debug mode should be controlled via environment variable
    debug_mode = os.getenv('FLASK_DEBUG', '0') == '1'
    app.run(debug=debug_mode)
