import os
import secrets
from datetime import datetime, timedelta

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
# CRITICAL FIX: Use a persistent secret key instead of generating a new one on every restart
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(16))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///users.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


# --- Database Models ---

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    password_reset_token = db.Column(db.String(100), unique=True, nullable=True)
    password_reset_expires = db.Column(db.DateTime, nullable=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def set_reset_token(self, token, expires_at):
        self.password_reset_token = token
        self.password_reset_expires = expires_at

    def is_reset_token_valid(self):
        if not self.password_reset_token or not self.password_reset_expires:
            return False
        if datetime.utcnow() > self.password_reset_expires:
            return False
        return True


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# --- Routes ---

@app.route('/')
def index():
    return "Flask Password Reset App"


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')

        if not username or not email or not password:
            flash('All fields are required.', 'danger')
            return redirect(url_for('register'))

        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('register'))

        if User.query.filter_by(email=email).first():
            flash('Email already exists.', 'danger')
            return redirect(url_for('register'))

        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        flash('Account created successfully! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user)
            flash('Logged in successfully.', 'success')
            return redirect(url_for('reset_password'))
        else:
            flash('Invalid credentials.', 'danger')

    return render_template('login.html')


@app.route('/reset-password', methods=['GET', 'POST'])
@login_required
def reset_password():
    if request.method == 'POST':
        new_password = request.form.get('new_password')

        if not new_password or len(new_password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return redirect(url_for('reset_password'))

        # Update password and clear the reset token
        current_user.set_password(new_password)
        current_user.password_reset_token = None
        current_user.password_reset_expires = None
        db.session.commit()

        flash('Your password has been updated successfully.', 'success')
        return redirect(url_for('login'))

    # Generate a new reset token if not exists or expired
    if not current_user.is_reset_token_valid():
        token = secrets.token_urlsafe(32)
        expires = datetime.utcnow() + timedelta(hours=1)
        current_user.set_reset_token(token, expires)
        db.session.commit()
        reset_url = url_for('confirm_reset', token=token, _external=True)
    else:
        # User already has a valid token from a previous session
        reset_url = url_for('confirm_reset', token=current_user.password_reset_token, _external=True)

    return render_template('reset_form.html', reset_url=reset_url)


@app.route('/reset/<token>', methods=['GET', 'POST'])
def confirm_reset(token):
    user = User.query.filter_by(password_reset_token=token).first()

    if not user or not user.is_reset_token_valid():
        flash('Invalid or expired reset token.', 'danger')
        return redirect(url_for('index'))

    if request.method == 'POST':
        new_password = request.form.get('new_password')

        if not new_password or len(new_password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return redirect(url_for('confirm_reset', token=token))

        user.set_password(new_password)
        user.password_reset_token = None
        user.password_reset_expires = None
        db.session.commit()

        flash('Password has been reset successfully. You can now log in.', 'success')
        return redirect(url_for('login'))

    return render_template('confirm_reset.html', token=token)


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))


# --- Create Database ---

with app.app_context():
    db.create_all()


if __name__ == '__main__':
    # CRITICAL FIX: Disable debug mode in production
    app.run(debug=False)
