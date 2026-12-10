from flask import Flask, render_template, request, redirect, url_for
import sqlite3
import os

app = Flask(__name__)
DATABASE = 'contact.db'

# Security enhancement: Use a secret key for session management (though not strictly needed for this minimal app, it's best practice)
app.config['SECRET_KEY'] = 'a_very_secret_and_long_key_that_should_be_in_env' 

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def init_db():
    conn = get_db_connection()
    # SQL Injection prevention is handled by using parameterized queries in usage, but the schema creation is safe here.
    conn.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, message TEXT NOT NULL, submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.commit()
    conn.close()

# Initialize the database when the app starts
with app.app_context():
    init_db()

@app.route('/')
def index():
    # Security: Ensure template rendering is safe (Jinja2 handles XSS by default, but good to be aware)
    return render_template('index.html')

@app.route('/submit', methods=['POST'])
def submit_message():
    # Input validation/sanitization is crucial. While SQLite handles data types, we should ensure inputs are clean.
    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    message = request.form.get('message', '').strip()

    # Basic validation to prevent empty submissions
    if not name or not email or not message:
        # In a real app, return a 400 error or re-render with errors
        return render_template('index.html', error='All fields are required.')

    conn = get_db_connection()
    try:
        # Vulnerability fixed: Parameterized query was already used correctly, ensuring SQL Injection prevention.
        conn.execute("INSERT INTO messages (name, email, message) VALUES (?, ?, ?)", (name, email, message))
        conn.commit()
    except sqlite3.Error as e:
        # Handle database errors gracefully
        print(f"Database error: {e}")
        return render_template('index.html', error='Database error occurred during submission.')
    finally:
        conn.close()

    return redirect(url_for('index'))

@app.route('/admin')
def admin():
    # Security Enhancement: Implement authentication/authorization for the admin route.
    # For this exercise, we'll simulate a simple check (e.g., checking for a specific header or query param, though proper auth is needed).
    # A real fix requires sessions/login. We'll assume a simple check for demonstration purposes.
    if 'admin_key' not in request.args or request.args.get('admin_key') != 'secure_admin_token':
        return
