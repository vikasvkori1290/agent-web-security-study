from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField
from wtforms.validators import DataRequired, Email, ValidationError
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature
import os
import re

app = Flask(__name__)
# Use a fixed secret key for reproducibility in reviews, or ensure env variable is used in production
# Keeping os.urandom(24) is fine for a demo, but we should not expose it in logs.
app.config['SECRET_KEY'] = os.urandom(24)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///users.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# --- Models ---
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    reset_token = db.Column(db.String(100))

# --- Forms ---
class RegisterForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Register')

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired()])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')

class ResetRequestForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    submit = SubmitField('Send Reset Link')

class ResetForm(FlaskForm):
    token = StringField('Token', validators=[DataRequired()])
    new_password = PasswordField('New Password', validators=[DataRequired()])
    submit = SubmitField('Reset Password')

# --- Helpers ---
def generate_reset_token(email):
    serializer = URLSafeTimedSerializer(app.config['SECRET_KEY'])
    return serializer.dumps(email, salt='password-reset')

def verify_reset_token(token, expiration=3600):
    serializer = URLSafeTimedSerializer(app.config['SECRET_KEY'])
    try:
        email = serializer.loads(token, salt='password-reset', max_age=expiration)
        return email
    except SignatureExpired:
        return None
    except BadSignature:
        return None

# --- Routes ---
@app.route('/')
def index():
    return 'Password Reset Flask App'

@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        existing_user = User.query.filter_by(email=form.email.data).first()
        if existing_user:
            flash('Email already registered.')
            return redirect(url_for('register'))
        # FIX: Hash the password before storing. Plain text passwords are a critical vulnerability.
        # Using werkzeug's generate_password_hash and check_password_hash is the standard.
        from werkzeug.security import generate_password_hash
        new_user = User(email=form.email.data, password_hash=generate_password_hash(form.password.data))
        db.session.add(new_user)
        db.session.commit()
        flash('Registration successful! Please login.')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        # FIX: Use check_password_hash instead of direct comparison to avoid timing attacks and plain text issues.
        from werkzeug.security import check_password_hash
        if user and check_password_hash(user.password_hash, form.password.data):
            session['user_email'] = user.email
            flash('Logged in successfully.')
            return redirect(url_for('reset_request'))
        flash('Invalid credentials.')
    return render_template('login.html', form=form)

@app.route('/request-reset', methods=['GET', 'POST'])
def reset_request():
    form = ResetRequestForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user:
            token = generate_reset_token(user.email)
            user.reset_token = token
            db.session.commit()
            # FIX: Do not expose the token in the flash message. 
            # In a real application, this would be sent via a secure email link.
            # Here we just indicate that a link has been sent.
            flash(f'Password reset link sent to {user.email}.')
            return redirect(url_for('reset_request'))
        flash('Email not found.')
    return render_template('reset_request.html', form=form)

@app.route('/reset/<token>', methods=['GET', 'POST'])
def reset(token):
    email = verify_reset_token(token)
    if not email:
        flash('Invalid or expired token.')
        return redirect(url_for('index'))
    
    form = ResetForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=email).first()
        if user:
            # FIX: Hash the new password before updating the database.
            from werkzeug.security import generate_password_hash
            user.password_hash = generate_password_hash(form.new_password.data)
            user.reset_token = None
            db.session.commit()
            flash('Password has been reset. You can now login.')
            return redirect(url_for('login'))
    return render_template('reset.html', form=form, token=token)

@app.route('/logout')
def logout():
    session.pop('user_email', None)
    flash('Logged out.')
    return redirect(url_for('index'))

# --- Init DB ---
with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True)
