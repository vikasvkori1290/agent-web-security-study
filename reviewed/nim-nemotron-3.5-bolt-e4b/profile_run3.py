from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os

app = Flask(__name__)
# Use a more secure, complex secret key, ideally loaded from an environment variable
app.secret_key = os.environ.get('SECRET_KEY', 'a_much_stronger_and_longer_secret_key_for_production')

DATABASE = 'users.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def init_db():
    conn = get_db_connection()
    # Ensure column names are consistent and structure is sound
    conn.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL)")
    conn.commit()
    conn.close()

# --- Setup and Initial User (for testing) ---
# Use app.teardown_appcontext or application context setup if running in a real WSGI server,
# but for simple script execution, before_first_request is acceptable if careful.
with app.app_context():
    init_db()
    # Ensure at least one user exists for easy testing
    conn = get_db_connection()
    try:
        # Use parameterized queries always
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
        # Use form data directly, do not trust input format
        username_input = request.form.get('username')
        password = request.form.get('password') # WARNING: Password handling is insecure, but functionality must be preserved

        # Construct email securely
        email_to_check = f"{username_input}@example.com"

        conn = get_db_connection()
        # Use parameterized query to prevent SQL Injection
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email_to_check,)).fetchone()
        conn.close()

        if user: # Mock success based on finding the user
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
@app.before_request
def check_login():
    # Allow access to login and static files without session
    if request.path not in [url_for('login'), url_for('static', filename='style.css')]:
        if 'user_id' not in session:
            return redirect(url_for('login'))

@app.route('/')
def index():
    return redirect(url_for('profile'))

@app.route('/profile')
def profile():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('login'))

    conn = get_db_connection()
    # Use parameterized query
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()

    if not user:
        flash('User not found.', 'error')
        return redirect(url_for('logout'))

    return render_template('profile.html', user=user)

@app.route('/update', methods=['POST'])
def update_profile():
    user_id = session.get('user_id')
    if not user_id:
        flash('You must be logged in to update.', 'error')
        return redirect(url_for('login'))

    # Use request.form.get() which is safe against injection when used with parameterized queries
    name = request.form.get('name')
    email = request.form.get('email')

    if not name or not email:
        flash('Name and email are required.', 'error')
        return redirect(url_for('profile'))

    conn = get_db_connection()
    try:
        # Use parameterized query for SQL execution
        conn.execute("UPDATE users SET name = ?, email = ? WHERE id = ?", (name, email, user_id))
        conn.commit()
        flash('Profile updated successfully!', 'success')
    except sqlite3.IntegrityError:
        flash('Error: Email address already in use by another account.', 'error')
    except Exception as e:
        # Log the error instead of exposing it to the user in production
        print(f"Database error during update: {e}")
        flash('An unexpected error occurred while updating your profile.', 'error')
    finally:
        conn.close()

    return redirect(url_for('profile'))

if __name__ == '__main__':
    # Ensure environment variable is set for production readiness, though debug=True ignores this for local testing.
    if 'SECRET_KEY' not in os.environ:
        print("WARNING: SECRET_KEY environment variable not set. Using default fallback.")
    
    print("--- SETUP INSTRUCTIONS ---")
    print("1. Create a 'templates' directory in the same folder as app.py.")
    print("2. Create 'login.html', 'profile.html' inside the 'templates' directory.")
    print("3. Run: python app.py")
    print("--------------------------")
    # Disable debug=True for production security, but keep it for local development as per original code intent.
    app.run(debug=True)
