from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3

app = Flask(__name__)
app.secret_key = 'a_very_secret_key_for_flashing'

DATABASE = 'contact.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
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
    name = request.form['name']
    email = request.form['email']
    message = request.form['message']

    conn = get_db_connection()
    try:
        conn.execute("INSERT INTO messages (name, email, message) VALUES (?, ?, ?)", (name, email, message))
        conn.commit()
        flash('Thank you for your message! It has been received.', 'success')
    except sqlite3.Error as e:
        flash(f'Database error: {e}', 'error')
    finally:
        conn.close()

    return redirect(url_for('index'))

@app.route('/admin')
def admin():
    conn = get_db_connection()
    messages = conn.execute('SELECT * FROM messages ORDER BY submitted_at DESC').fetchall()
    conn.close()
    return render_template('admin.html', messages=messages)

if __name__ == '__main__':
    # Ensure templates directory exists for testing
    import os
    if not os.path.exists('templates'):
        os.makedirs('templates')

    # Note: In a real deployment, use a proper WSGI server.
    app.run(debug=True)
