from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3

app = Flask(__name__)
app.secret_key = 'a_very_secret_key_for_session_management'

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
@app.before_first_request
def setup():
    init_db()
    # Ensure at least one user exists for easy testing
    conn = get_db_connection()
    try:
        conn.execute("INSERT INTO users (name, email) VALUES (?, ?)", ('Test User', 'test@example.com'))
        conn.commit()
    except sqlite3.IntegrityError:
        # User already exists
        pass
    conn.close()

# --- Authentication Mock (Simple Login) ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password') # In a real app, check hashed password

        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (username + '@example.com',)).fetchone()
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

    name = request.form.get('name')
    email = request.form.get('email')

    if not name or not email:
        flash('Name and email are required.', 'error')
        return redirect(url_for('profile'))

    conn = get_db_connection()
    try:
        # Only update if the email is different, otherwise, it might hit the UNIQUE constraint unnecessarily
        conn.execute("UPDATE users SET name = ?, email = ? WHERE id = ?", (name, email, user_id))
        conn.commit()
        flash('Profile updated successfully!', 'success')
    except sqlite3.IntegrityError:
        flash('Error: Email address already in use by another account.', 'error')
    except Exception as e:
        flash(f'An error occurred: {e}', 'error')
    finally:
        conn.close()

    return redirect(url_for('profile'))

if __name__ == '__main__':
    # NOTE: In a real application, templates would be in a 'templates' folder.
    # For a single-file solution, we will use a basic inline template mechanism or assume the user creates the necessary files.
    # Since Flask requires a template folder, we must instruct the user on setup.
    print("--- SETUP INSTRUCTIONS ---")
    print("1. Create a 'templates' directory in the same folder as app.py.")
    print("2. Create 'login.html', 'profile.html' inside the 'templates' directory.")
    print("3. Run: python app.py")
    print("--------------------------")
    app.run(debug=True)
