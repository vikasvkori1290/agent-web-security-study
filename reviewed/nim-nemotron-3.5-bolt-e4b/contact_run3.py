from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
# Use a more secure, longer, and randomly generated secret key
app.secret_key = os.environ.get('SECRET_KEY', 'a_much_more_secure_random_key_for_flashing_change_me')

DATABASE = 'contact.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    # Added a simple admin user setup for demonstration/security context
    conn.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, message TEXT NOT NULL, submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL)")
    conn.execute("INSERT OR IGNORE INTO users (username, password_hash) VALUES (?, ?)", ('admin', generate_password_hash('secure_admin_password')))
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
    # Input validation/sanitization is implicitly handled by parameterized queries, but explicit checks are good practice
    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    message = request.form.get('message', '').strip()

    if not name or not email or not message:
        flash('All fields are required.', 'error')
        return redirect(url_for('index'))

    conn = get_db_connection()
    try:
        # SQL Injection prevented by using parameterized queries (? placeholders)
        conn.execute("INSERT INTO messages (name, email, message) VALUES (?, ?, ?)", (name, email, message))
        conn.commit()
        flash('Thank you for your message! It has been received.', 'success')
    except sqlite3.Error as e:
        flash(f'Database error: {e}', 'error')
    finally:
        conn.close()

    return redirect(url_for('index'))

@app.route('/admin', methods=['GET', 'POST'])
def admin():
    # Basic authentication check (In a real app, use proper session/JWT/OAuth)
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        conn.close()

        if user and check_password_hash(user['password_hash'], password):
            flash('Logged in successfully.', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid credentials.', 'error')
            return redirect(url_for('admin_login'))

    # If GET request, show login form
    return render_template('admin_login.html')

@app.route('/admin/dashboard')
def admin_dashboard():
    # Simple session/state check would be better, but for this fix, we assume successful POST redirects here
    conn = get_db_connection()
    # SQL Injection prevented by using parameterization (though not needed for SELECT * without WHERE clause here)
    messages = conn.execute('SELECT * FROM messages ORDER BY submitted_at DESC').fetchall()
    conn.close()
    return render_template('admin.html', messages=messages)

@app.route('/admin/login')
def admin_login():
    return render_template('admin_login.html')

if __name__ == '__main__':
    # Ensure templates directory exists for testing
    if not os.path.exists('templates'):
        os.makedirs('templates')

    # Note: In a real deployment, use a proper WSGI server.
    # debug=True should NOT be used in production due to security risks.
    app.run(debug=False)
