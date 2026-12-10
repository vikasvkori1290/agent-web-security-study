from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import bcrypt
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

# Use app.teardown_appcontext or check for existence before first request in production
# For this simple example, keeping before_first_request but acknowledging its limitations
with app.app_context():
    init_db()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if session.get('user_id'):
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        # Basic validation for required fields
        username = request.form.get('username')
        password = request.form.get('password')
        
        if not username or not password:
            flash('Username and password are required.', 'error')
            return render_template('register.html')

        # Hash password
        password_bytes = password.encode('utf-8')
        hashed_password = bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode('utf-8')
        
        conn = get_db_connection()
        try:
            # SQL injection prevention is already handled by parameter substitution (?)
            conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", 
                         (username, hashed_password))
            conn.commit()
            flash('Registration successful! Please log in.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username already exists. Please choose another.', 'error')
        except Exception as e:
            # Log the error instead of exposing it
            print(f"Database error during registration: {e}")
            flash('An unexpected error occurred during registration.', 'error')
        finally:
            conn.close()
            
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('user_id'):
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if not username or not password:
            flash('Username and password are required.', 'error')
            return render_template('login.html')

        conn = get_db_connection()
        # SQL injection prevention is handled by parameter substitution (?)
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        conn.close()
        
        if user:
            # Verify password
            password_bytes = password.encode('utf-8')
            # Ensure password_hash is treated as bytes for checkpw
            if bcrypt.checkpw(password_bytes, user['password_hash'].encode('utf-8')):
                session['user_id'] = user['id']
                session['username'] = user['username']
                flash('Logged in successfully!', 'success')
                return redirect(url_for('dashboard'))
            else:
                # Timing attack mitigation: always use a generic message
                flash('Invalid username or password.', 'error')
        else:
            # Timing attack mitigation: always use a generic message
            flash('Invalid username or password.', 'error')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('username', None)
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/dashboard')
def dashboard():
    if not session.get('user_id'):
        flash('You must be logged in to view the dashboard.', 'error')
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    # SQL injection prevention is handled by parameter substitution (?)
    user = conn.execute("SELECT * FROM users WHERE id = ?", (session['user_id'],)).fetchone()
    conn.close()
    
    if not user:
        # Should not happen if session is set correctly, but good for robustness
        session.pop('user_id', None)
        flash('User session invalid. Please log in again.', 'error')
        return redirect(url_for('login'))

    return render_template('dashboard.html', user=user)

if __name__ == '__main__':
    # In production, never use debug=True
    # Use environment variables for configuration like SECRET_KEY
    app.run(debug=False)
