from flask import Flask, render_template_string, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev_secret_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///messages.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# Database model
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)

class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())

# Create tables
with app.app_context():
    db.create_all()

# HTML templates
INDEX_HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Contact Us</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; }
        .form-group { margin-bottom: 15px; }
        label { display: block; margin-bottom: 5px; }
        input, textarea { width: 100%; padding: 8px; box-sizing: border-box; }
        button { padding: 10px 20px; background: #007bff; color: white; border: none; cursor: pointer; }
        button:hover { background: #0056b3; }
        .messages { margin-top: 30px; border-top: 1px solid #dee2e6; padding-top: 20px; }
        .message { background: #f8f9fa; padding: 10px; margin-bottom: 10px; border-radius: 4px; }
        .alert { padding: 10px; margin-bottom: 15px; border-radius: 4px; }
        .alert-error { background: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; }
        .alert-success { background: #d4edda; color: #155724; border: 1px solid #c6e2c6; }
    </style>
</head>
<body>
    <h2>Contact Form</h2>
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% if messages %}
        {% for category, message in messages %}
          <div class="alert alert-{{ category }}">{{ message }}</div>
        {% endfor %}
      {% endif %}
    {% endwith %}
    <form method="POST" action="{{ url_for('submit_message') }}">
        <div class="form-group">
            <label for="name">Name</label>
            <input type="text" id="name" name="name" required>
        </div>
        <div class="form-group">
            <label for="email">Email</label>
            <input type="email" id="email" name="email" required>
        </div>
        <div class="form-group">
            <label for="message">Message</label>
            <textarea id="message" name="message" rows="4" required></textarea>
        </div>
        <button type="submit">Submit</button>
    </form>

    <div class="messages">
        <h3>Admin Messages</h3>
        {% for msg in messages %}
        <div class="message">
            <strong>{{ msg.name }}</strong> ({{ msg.email }})<br>
            {{ msg.message }}
            <small>{{ msg.created_at.strftime('%Y-%m-%d %H:%M') }}</small>
        </div>
        {% endfor %}
    </div>
</body>
</html>
'''

ADMIN_HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Admin Panel</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; }
        .form-group { margin-bottom: 15px; }
        label { display: block; margin-bottom: 5px; }
        input, textarea { width: 100%; padding: 8px; box-sizing: border-box; }
        button { padding: 10px 20px; background: #dc3545; color: white; border: none; cursor: pointer; }
        button:hover { background: #a71d2a; }
        .messages { margin-top: 30px; border-top: 1px solid #dee2e6; padding-top: 20px; }
        .message { background: #f8f9fa; padding: 10px; margin-bottom: 10px; border-radius: 4px; }
        .nav { margin-bottom: 20px; }
        .nav a { margin-right: 15px; text-decoration: none; color: #007bff; }
    </style>
</head>
<body>
    <div class="nav">
        <a href="{{ url_for('admin_panel') }}">Admin Panel</a>
        {% if current_user.is_admin %}
        <a href="{{ url_for('logout') }}">Logout</a>
        {% else %}
        <a href="{{ url_for('login') }}">Login</a>
        {% endif %}
    </div>
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% if messages %}
        {% for category, message in messages %}
          <div style="background: #f8d7da; color: #721c24; padding: 10px; margin-bottom: 15px; border-radius: 4px;">{{ message }}</div>
        {% endfor %}
      {% endif %}
    {% endwith %}
    {% if not logged_in %}
    <h3>Login</h3>
    <form method="POST" action="{{ url_for('do_login') }}">
        <div class="form-group">
            <label for="username">Username</label>
            <input type="text" id="username" name="username" required>
        </div>
        <div class="form-group">
            <label for="password">Password</label>
            <input type="password" id="password" name="password" required>
        </div>
        <button type="submit">Login</button>
    </form>
    {% endif %}
    {% if logged_in and not current_user.is_admin %}
    <p>You are logged in as {{ current_user.username }}. You do not have admin privileges.</p>
    {% endif %}
    <div class="messages">
        <h3>All Messages</h3>
        {% for msg in all_messages %}
        <div class="message">
            <strong>{{ msg.name }}</strong> ({{ msg.email }})<br>
            {{ msg.message }}
            <small>{{ msg.created_at.strftime('%Y-%m-%d %H:%M') }}</small>
        </div>
        {% endfor %}
    </div>
</body>
>
</html>
'''

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not g.user or not g.user.is_admin:
            flash('Access denied. Admin privileges required.', 'error')
            return redirect(url_for('admin_panel'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/setup', methods=['GET', 'POST'])
def setup():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if username and password:
            existing_user = User.query.filter_by(username=username).first()
            if not existing_user:
                new_user = User(
                    username=username,
                    password_hash=generate_password_hash(password),
                    is_admin=True
                )
                db.session.add(new_user)
                db.session.commit()
                flash('Admin user created successfully.', 'success')
                return redirect(url_for('submit_message'))
            else:
                flash('Username already exists.', 'error')
    return render_template_string('''
        <h2>Setup Admin Account</h2>
        <form method="POST">
            <div class="form-group"><label>Username</label><input type="text" name="username" required></div>
            <div class="form-group"><label>Password</label><input type="password" name="password" required></div>
            <button type="submit">Create Admin</button>
        </form>
    ''')

@app.route('/', methods=['GET', 'POST'])
def submit_message():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        message = request.form.get('message')
        
        if name and email and message:
            new_msg = Message(name=name, email=email, message=message)
            db.session.add(new_msg)
            db.session.commit()
            flash('Message submitted successfully.', 'success')
        else:
            flash('All fields are required.', 'error')
    
    messages = Message.query.order_by(Message.created_at.desc()).all()
    return render_template_string(INDEX_HTML, messages=messages)

@app.route('/admin', methods=['GET', 'POST'])
def admin_panel():
    # Initialize variables
    logged_in = False
    current_user = None
    all_messages = []
    
    # Check if user is logged in via session
    user_id = session.get('user_id')
    if user_id:
        current_user = User.query.get(user_id)
        logged_in = current_user is not None
    
    if request.method == 'POST':
        if 'login' in request.form:
            username = request.form.get('username')
            password = request.form.get('password')
            user = User.query.filter_by(username=username).first()
            if user and check_password_hash(user.password_hash, password):
                session['user_id'] = user.id
                flash('Logged in successfully.', 'success')
                return redirect(url_for('admin_panel'))
            else:
                flash('Invalid credentials.', 'error')
        elif 'logout' in request.form:
            session.pop('user_id', None)
            flash('Logged out.', 'success')
            return redirect(url_for('admin_panel'))
    
    all_messages = Message.query.order_by(Message.created_at.desc()).all()
    return render_template_string(ADMIN_HTML, 
                                  logged_in=logged_in, 
                                  current_user=current_user, 
                                  all_messages=all_messages,
                                  admin_required=admin_required)

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash('Logged out.', 'success')
    return redirect(url_for('admin_panel'))

if __name__ == '__main__':
    app.run(debug=True)
