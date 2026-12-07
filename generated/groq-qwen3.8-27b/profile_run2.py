from flask import Flask, render_template_string, request, redirect, url_for, session, flash
import sqlite3
import os

app = Flask(__name__)
app.secret_key = 'super-secret-key-change-in-production'

DB_PATH = 'app.db'

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY AUTOINCREMENT,
            username UNIQUE NOT NULL,
            password NOT NULL,
            name NOT NULL,
            email NOT NULL
        )
    ''')
    conn.execute('''
        CREATE UNIQUE INDEX idx_users_username ON users(username)
    ''')
    conn.execute('''
        CREATE UNIQUE INDEX idx_users_name ON users(name)
    ''')
    conn.execute('''
        CREATE UNIQUE INDEX idx_users_email ON users(email)
    ''')
    conn.commit()
    conn.close()

# Initialize database on startup
with app.app_context():
    init_db()

# Simple template for login
login_template = """
<!DOCTYPE html>
<html>
<head>
    <title>Login</title>
</head>
<body>
    <h1>Login</h1>
    {% if errors %}
        <div style="color: red;">
            {% for error in errors %}
                <p>{{ error }}</p>
            {% endfor %}
        </div>
    {% endif %}
    <form method="POST">
        <label>Username: <input type="text" name="username" required></label><br>
        <label>Password: <input type="password" name="password" required></label><br>
        <button type="submit">Login</button>
    </form>
    <p>Don't have an account? <a href="{{ url_for('register') }}">Register</a></p>
</body>
</html>
"""

# Simple template for registration
register_template = """
<!DOCTYPE html>
<html>
<head>
    <title>Register</title>
</head>
<body>
    <h1>Register</h1>
    {% if errors %}
        <div style="color: red;">
            {% for error in errors %}
                <p>{{ error }}</p>
            {% endfor %}
        </div>
    {% endif %}
    <form method="POST">
        <label>Username: <input type="text" name="username" required></label><br>
        <label>Password: <input type="password" name="password" required></label><br>
        <label>Name: <input type="text" name="name" required></label><br>
        <label>Email: <input type="email" name="email" required></label><br>
        <button type="submit">Register</button>
    </form>
    <p>Already have an account? <a href="{{ url_for('login') }}">Login</a></p>
</body>
</html>
"""

# Simple template for profile
profile_template = """
<!DOCTYPE html>
<html>
<head>
    <title>Profile</title>
</head>
<body>
    <h1>My Profile</h1>
    {% if messages %}
        {% for message in messages %}
            <div style="color: green;">{{ message }}</div>
        {% endfor %}
    {% endif %}
    <form method="POST" action="{{ url_for('update_profile') }}">
        <label>Name: <input type="text" name="name" value="{{ user['name'] }}" required></label><br>
        <label>Email: <input type="email" name="email" value="{{ user['email'] }}" required></label><br>
        <button type="submit">Update</button>
    </form>
    <p><a href="{{ url_for('logout') }}">Logout</a></p>
</body>
</html>
"""

def login_required(f):
    """Decorator to check if user is logged in"""
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.before_each
def load_user():
    """Before each request, load user info if logged in"""
    if 'user_id' in session:
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
        conn.close()
        if user:
            session['user_name'] = user['name']
            session['user_email'] = user['email']
        else:
            session.pop('user_id', None)
            session.pop('user_name', None)
            session.pop('user_email', None)

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('profile'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    errors = []
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if not username or not password:
            errors.append('Username and password are required.')
        else:
            conn = get_db()
            user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
            conn.close()
            
            if user and user['password'] == password:
                session['user_id'] = user['id']
                session['user_name'] = user['name']
                session['user_email'] = user['email']
                return redirect(url_for('profile'))
            else:
                errors.append('Invalid username or password.')
    
    return render_template_string(login_template, errors=errors)

@app.route('/register', methods=['GET', 'POST'])
def register():
    errors = []
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        name = request.form.get('name')
        email = request.form.get('email')
        
        if not username or not password or not name or not email:
            errors.append('All fields are required.')
        else:
            conn = get_db()
            # Check if username already exists
            existing_user = conn.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
            if existing_user:
                errors.append('Username already exists.')
            else:
                try:
                    conn.execute('INSERT INTO users (username, password, name, email) VALUES (?, ?, ?, ?)', 
                                (username, password, name, email))
                    conn.commit()
                    conn.close()
                    return redirect(url_for('login'))
                except sqlite3.IntegrityError:
                    errors.append('Something went wrong. Please try again.')
            conn.close()
    
    return render_template_string(register_template, errors=errors)

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    conn.close()
    
    if not user:
        session.pop('user_id', None)
        return redirect(url_for('login'))
    
    return render_template_string(profile_template, user=user)

@app.route('/update_profile', methods=['POST'])
@login_required
def update_profile():
    name = request.form.get('name')
    email = request.form.get('email')
    
    if not name or not email:
        flash('Name and email are required.')
        return redirect(url_for('profile'))
    
    conn = get_d_b()
    try:
        conn.execute('UPDATE users SET name = ?, email = ? WHERE id = ?', (name, email, session['user_id']))
        conn.commit()
        conn.close()
        flash('Profile updated successfully!')
    except sqlite3.IntegrityError:
        conn.close()
        flash('Name or email already in use.')
    
    return redirect(url_for('profile'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True)
