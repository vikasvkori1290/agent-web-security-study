from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField
from wtforms.validators import DataRequired, Email

app = Flask(__name__)
# Use a strong, random secret key in production; this placeholder is acceptable for demonstration but must be changed.
app.config['SECRET_KEY'] = 'dev-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///users.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# Database model
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)

# Form definition
class ProfileForm(FlaskForm):
    name = StringField('Name', validators=[DataRequired()])
    email = StringField('Email', validators=[DataRequired(), Email()])
    submit = SubmitField('Update')

# Create database tables
with app.app_context():
    db.create_all()

# Routes
@app.route('/')
def index():
    # Check if user is logged in; if not, redirect to login.
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if user is None:
        # User session refers to a non-existent user; clear session and login.
        session.pop('user_id', None)
        flash('User not found. Please log in again.')
        return redirect(url_for('login'))
    form = ProfileForm(obj=user)
    return render_template('profile.html', user=user, form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        # Validate that both fields are provided before querying.
        if not username or not email:
            flash('Username and email are required.')
            return render_template('login.html')
        user = User.query.filter_by(username=username, email=email).first()
        if user:
            session['user_id'] = user.id
            flash('Logged in successfully.')
            return redirect(url_for('index'))
        flash('Invalid credentials.')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash('Logged out.')
    return redirect(url_for('login'))

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if user is None:
        session.pop('user_id', None)
        flash('User not found. Please log in again.')
        return redirect(url_for('login'))
    form = ProfileForm(obj=user)
    if form.validate_on_submit():
        user.username = form.name.data
        user.email = form.email.data
        db.session.commit()
        flash('Profile updated.')
        return redirect(url_for('index'))
    return render_template('profile.html', user=user, form=form)

if __name__ == '__main__':
    # Debug mode should be disabled in production.
    app.run(debug=True)
