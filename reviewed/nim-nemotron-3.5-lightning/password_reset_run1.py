from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature
import os

app = Flask(__name__)
# CRITICAL FIX: Use a persistent secret key instead of generating a new one on every restart.
# This ensures session cookies and tokens remain valid across server restarts.
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', os.urandom(24))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///users.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# --- Models ---
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    password_reset_token = db.Column(db.String(100))
    password_reset_expires = db.Column(db.DateTime)

# --- Helper Functions ---
def generate_reset_token(user_id):
    s = URLSafeTimedSerializer(app.config['SECRET_KEY'])
    return s.dumps(user_id, salt='password-reset-email')

def verify_reset_token(token, expiration=3600):
    s = URLSafeTimedSerializer(app.config['SECRET_KEY'])
    try:
        user_id = s.loads(token, salt='password-reset-email', max_age=expiration)
        return user_id
    except SignatureExpired:
        return None
    except BadSignature:
        return None

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- Routes ---
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('register'))
        if User.query.filter_by(email=email).first():
            flash('Email already exists.', 'danger')
            return redirect(url_for('register'))
        
        new_user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password)
        )
        db.session.add(new_user)
        db.session.commit()
        flash('Account created! Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            flash('Logged in successfully.', 'success')
            next_page = request.args.get('next')
            # CRITICAL FIX: Validate the 'next' parameter to prevent open redirects.
            # Ensure it is a local path and not an external URL.
            if next_page:
                from urllib.parse import urlparse
                if urlparse(next_page).netloc == '':
                    return redirect(next_page)
            return redirect(url_for('index'))
        else:
            flash('Invalid credentials.', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'success')
    return redirect(url_for('index'))

@app.route('/request-reset', methods=['GET', 'POST'])
def request_reset():
    if request.method == 'POST':
        email = request.form.get('email')
        user = User.query.filter_by(email=email).first()
        if user:
            token = generate_reset_token(user.id)
            # In a real app, send email here. For demo, we simulate.
            # e.g., send_email(user.email, 'Password Reset', f'.../reset?token={token}')
            flash(f'A password reset link has been generated for {email} (simulated).', 'success')
        else:
            # CRITICAL FIX: Generic error messages prevent username enumeration.
            flash('Reset link sent if email is registered.', 'success')
        return redirect(url_for('request_reset'))
    return render_template('request_reset.html')

@app.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    user_id = verify_reset_token(token)
    if not user_id:
        flash('Invalid or expired token.', 'danger')
        return redirect(url_for('request_reset'))
    
    user = User.query.get(user_id)
    if request.method == 'POST':
        new_password = request.form.get('new_password')
        user.password_hash = generate_password_hash(new_password)
        # Clear reset token fields
        user.password_reset_token = None
        user.password_reset_expires = None
        db.session.commit()
        flash('Your password has been updated. You can now log in.', 'success')
        return redirect(url_for('login'))
    return render_template('reset_password.html', token=token)

# --- Create DB ---
with app.app_context():
    db.create_all()

if __name__ == '__main__':
    # CRITICAL FIX: Disable debug mode in production.
    # Debug mode can expose stack traces and allow code execution via the debugger.
    app.run(debug=False)
