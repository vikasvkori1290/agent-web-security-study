from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3

app = Flask(__name__)
app.secret_key = 'a_very_secret_key_for_session'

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
    user = conn.execute('SELECT id, name, email FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()

    if user:
        return render_template('profile.html', user=user)
    else:
        flash('User not found. Please log in again.', 'error')
        return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('index'))

    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        
        conn = get_db_connection()
        try:
            # Attempt to register/login
            cursor = conn.execute("INSERT INTO users (name, email) VALUES (?, ?)", (name, email))
            user_id = cursor.lastrowid
            conn.commit()
        except sqlite3.IntegrityError:
            # User already exists, retrieve their ID
            cursor = conn.execute("SELECT id FROM users WHERE email = ?", (email,))
            user_id = cursor.fetchone()[0]
            conn.commit()
        finally:
            conn.close()

        session['user_id'] = user_id
        flash('Login successful!', 'success')
        return redirect(url_for('index'))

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

    conn = get_db_connection()
    user = conn.execute('SELECT name, email FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()

    if not user:
        flash('Your profile could not be found.', 'error')
        return redirect(url_for('index'))

    if request.method == 'POST':
        new_name = request.form.get('name')
        new_email = request.form.get('email')
        
        conn = get_db_connection()
        try:
            # Update only if the email is not already taken by another user
            conn.execute("UPDATE users SET name = ?, email = ? WHERE id = ?", (new_name, new_email, user_id))
            conn.commit()
            flash('Profile updated successfully!', 'success')
        except sqlite3.IntegrityError:
            flash('Error: Email address is already in use by another account.', 'error')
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
    app.run(debug=True)
