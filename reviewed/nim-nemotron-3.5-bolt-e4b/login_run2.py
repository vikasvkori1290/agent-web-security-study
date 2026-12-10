import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import os

app = Flask(__name__)
# Use a strong, randomly generated secret key, preferably from environment variables
app.secret_key = os.environ.get('SECRET_KEY', 'a_much_stronger_default_key_for_testing')

DATABASE = 'users.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        );
    ''')
    conn.commit()
    conn.close()

# Use app.teardown_appcontext or application context setup for initialization if possible, 
# but keeping before_first_request for minimal change, noting its limitations.
with app.app_context():
    init_db()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if session.get('user_id'):
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        # Basic validation for required fields
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        
        if not username or not password: 
            flash('Username and password are required.', 'error')
            return render_template('register.html')

        hashed_password = generate_password_hash(password)
        
        try:
            conn = get_db_connection()
            # Parameterized query prevents SQL Injection
            conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", 
                         (username, hashed_password))
            conn.commit()
            conn.close()
            flash('Registration successful! Please log in.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username already exists. Please choose another.', 'error')
        except Exception as e:
            # Log the error instead of exposing it to the user in production
            print(f"Registration error: {e}")
            flash('An unexpected error occurred during registration.', 'error')
            
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('user_id'):
        return redirect(url_for('index'))
        
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        
        if not username or not password:
            flash('Username and password are required.', 'error')
            return render_template('login.html')

        conn = get_db_connection()
        # Parameterized query prevents SQL Injection
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            flash(f'Welcome back, {username}!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password.', 'error')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('username', None)
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/profile')
def profile():
    if not session.get('user_id'):
        flash('You must be logged in to view your profile.', 'error')
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    # Parameterized query prevents SQL Injection
    user = conn.execute("SELECT * FROM users WHERE id = ?", (session['user_id'],)).fetchone()
    conn.close()
    
    if not user: # Should not happen if session is set correctly
        flash('User not found.', 'error')
        return redirect(url_for('index'))
        
    return render_template('profile.html', user=user)

if __name__ == '__main__':
    # IMPORTANT: Disable debug=True in production
    app.run(debug=False)
