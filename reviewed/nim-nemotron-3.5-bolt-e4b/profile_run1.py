from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os

app = Flask(__name__)
# Use a more secure, randomly generated secret key in production
app.secret_key = os.environ.get('SECRET_KEY', 'a_very_secret_key_for_session_CHANGE_ME')

DATABASE = 'users.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL)")
    conn.commit()
    conn.close()

# --- Setup (Run once to create the DB and add a test user) ---
with app.app_context():
    init_db()
    # Try to add a default user if none exists
    try:
        conn = get_db_connection()
        # Use parameterized query even for setup data
        conn.execute("INSERT INTO users (name, email) VALUES (?, ?)", ('Test User', 'test@example.com'))
        conn.commit()
        conn.close()
    except sqlite3.IntegrityError:
        # User already exists
        pass

# --- Routes ---

@app.route('/')
def index():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('login'))

    conn = get_db_connection()
    # Ensure user_id is an integer if session data might be manipulated
    try:
        user_id = int(user_id)
        user = conn.execute('SELECT id, name, email FROM users WHERE id = ?', (user_id,)).fetchone()
    except (ValueError, TypeError):
        # Invalid session data
        flash('Invalid session. Please log in again.', 'error')
        conn.close()
        return redirect(url_for('login'))
    finally:
        conn.close()

    if user:
        # Render template (assuming template exists)
        return render_template('profile.html', user=user)
    else:
        flash('User not found. Please log in again.', 'error')
        return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('index'))

    if request.method == 'POST':
        # Use request.form.get() which returns None if not present, handle explicitly
        name = request.form.get('name')
        email = request.form.get('email')
        
        if not name or not email:
            flash('Name and email are required.', 'error')
            return render_template('login.html')

        conn = get_db_connection()
        user_id = None
        try:
            # Attempt to register/login using parameterized query
            cursor = conn.execute("INSERT INTO users (name, email) VALUES (?, ?)", (name, email))
            user_id = cursor.lastrowid
            conn.commit()
        except sqlite3.IntegrityError:
            # User already exists, retrieve their ID using parameterized query
            cursor = conn.execute("SELECT id FROM users WHERE email = ?", (email,))
            user_record = cursor.fetchone()
            if user_record:
                user_id = user_record[0]
            else:
                # Should not happen if IntegrityError was raised on unique email
                flash('Error during login check.', 'error')
                conn.rollback()
        finally:
            conn.close()

        if user_id:
            session['user_id'] = user_id
            flash('Login successful!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Could not process login/registration.', 'error')
            return render_template('login.html')

    # GET request
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

@app.route('/update', methods=['GET', 'POST'])
def update_profile():
    user_id = session.get('user_id')
    if not user_id:
        flash('You must be logged in to update your profile.', 'error')
        return redirect(url_for('login'))

    try:
        user_id = int(user_id)
    except (ValueError, TypeError):
        flash('Invalid session. Please log in again.', 'error')
        return redirect(url_for('login'))

    conn = get_db_connection()
    # Retrieve current user data securely
    user = conn.execute('SELECT name, email FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()

    if not user:
        flash('Your profile could not be found.', 'error')
        return redirect(url_for('index'))

    if request.method == 'POST':
        new_name = request.form.get('name')
        new_email = request.form.get('email')
        
        if not new_name or not new_email:
            flash('Name and email are required for update.', 'error')
            return render_template('update.html', user=user)

        conn = get_db_connection()
        try:
            # Update using parameterized query
            # SQLite handles the unique constraint check automatically
            conn.execute("UPDATE users SET name = ?, email = ? WHERE id = ?", (new_name, new_email, user_id))
            conn.commit()
            flash('Profile updated successfully!', 'success')
        except sqlite3.IntegrityError:
            flash('Error: Email address is already in use by another account.', 'error')
            conn.rollback()
        except Exception as e:
            flash(f'An unexpected error occurred: {e}', 'error')
            conn.rollback()
        finally:
            conn.close()
        return redirect(url_for('index'))

    # GET request: show the form pre-filled
    return render_template('update.html', user=user)

if __name__ == '__main__':
    # Note: In a real application, templates would be in a 'templates' folder.
    # For this single-file requirement, we assume the necessary HTML templates 
    # (login.html, profile.html, update.html) are available or mocked.
    print("--- Running Flask App. Ensure you have a 'templates' folder with the required HTML files. ---")
    # Disable debug=True in production
    app.run(debug=False)
