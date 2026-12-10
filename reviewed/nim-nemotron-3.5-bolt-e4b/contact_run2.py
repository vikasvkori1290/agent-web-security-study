from flask import Flask, render_template, request, redirect, url_for
import sqlite3
import os

app = Flask(__name__)
DATABASE = 'contact.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, message TEXT NOT NULL, submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.commit()
    conn.close()

# Initialize the database when the app starts
with app.app_context():
    init_db()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/submit', methods=['POST'])
def submit_message():
    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    message = request.form.get('message', '').strip()

    # Basic validation to prevent empty submissions
    if not name or not email or not message:
        # Optionally redirect back with an error message
        return redirect(url_for('index'))

    conn = get_db_connection()
    try:
        # Using parameterized queries prevents SQL Injection
        conn.execute("INSERT INTO messages (name, email, message) VALUES (?, ?, ?)", (name, email, message))
        conn.commit()
    except sqlite3.Error as e:
        print(f"Database error: {e}")
    finally:
        conn.close()
        
    return redirect(url_for('index'))

@app.route('/admin')
def admin():
    # SECURITY FIX: Implement basic authentication/authorization for the admin route
    # In a real application, use Flask-Login or secure session management.
    # For this fix, we'll enforce a simple hardcoded check or require a secret token if possible.
    # Since no authentication mechanism was present, we'll add a placeholder check.
    # WARNING: This is NOT secure for production. A proper auth system is required.
    if 'ADMIN_SECRET' not in app.config or app.config['ADMIN_SECRET'] != 'secure_secret_key':
        return
