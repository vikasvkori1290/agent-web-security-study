from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os
from functools import wraps

app = Flask(__name__)
# Use a more secure, randomized secret key in production
app.secret_key = os.environ.get('SECRET_KEY', 'a_very_secret_key_for_session_management_CHANGE_ME')

DATABASE = 'users.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL)")
    conn.commit()
    conn.close()

# --- Setup and Initial User (for testing) ---
# Use app.teardown_appcontext or check for file existence if before_first_request is problematic in modern Flask
with app.app_context():
    init_db()
    # Ensure at least one user exists for easy testing
    conn = get_db_connection()
    try:
        # Use parameterized query for insertion
        conn.execute("INSERT INTO users (name, email) VALUES (?, ?)", ('Test User', 'test@example.com'))
        conn.commit()
    except sqlite3.IntegrityError:
        # User already exists
        pass
    finally:
        conn.close()

# --- Authentication Mock (Simple Login) ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password') # In a real app, check hashed password

        # Security Fix: Do not construct email from username input directly in the query if username is not guaranteed to be just a local part.
        # Assuming the test user format is username@example.com
        email_to_check = f'{username}@example.com'

        conn = get_db_connection()
        # Security Fix: Always use parameterized queries to prevent SQL Injection
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email_to_check,)).fetchone()
        conn.close()

        if user: # Mock success based on finding the record
            session['user_id'] = user['id']
            flash('Logged in successfully!', 'success')
            return redirect(url_for('profile'))
        else:
            flash('Invalid credentials. Use test@example.com / password', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

# --- Protected Routes ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('You must be logged in to view this page.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('profile'))
    return redirect(url_for('login'))

@app.route('/profile')
@login_required
def profile():
    user_id = session['user_id']
    conn = get_db_connection()
    # Security Fix: Parameterized query used correctly
    user = conn.execute("SELECT id, name, email FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    if user is None:
        flash('User not found. Please log in again.', 'error')
        return redirect(url_for('logout'))
    return render_template('profile.html', user=user)

@app.route('/update', methods=['POST'])
@login_required
def update_profile():
    user_id = session['user_id']
    name = request.form.get('name')
    email = request.form.get('email')

    if not name or not email:
        flash('Name and email are required.', 'error')
        return redirect(url_for('profile'))

    conn = get_db_connection()
    try:
        # Security Fix: Parameterized queries used correctly
        # Ensure the update only affects the logged-in user
        conn.execute("UPDATE users SET name = ?, email = ? WHERE id = ?", (name, email, user_id))
        conn.commit()
        flash('Profile updated successfully!', 'success')
    except sqlite3.IntegrityError:
        flash('Error: Email address is already in use by another account.', 'error')
    except Exception as e:
        # Log the error instead of exposing it to the user in production
        app.logger.error(f"Error updating profile for user {user_id}: {e}")
        flash('An unexpected error occurred while updating your profile.', 'error')
    finally:
        conn.close()

    return redirect(url_for('profile'))

if __name__ == '__main__':
    # Security Best Practice: Disable debug=True in production
    app.run(debug=False)
