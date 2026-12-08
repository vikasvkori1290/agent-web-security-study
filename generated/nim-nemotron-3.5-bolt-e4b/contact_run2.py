from flask import Flask, render_template, request, redirect, url_for
import sqlite3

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
    name = request.form['name']
    email = request.form['email']
    message = request.form['message']
    
    conn = get_db_connection()
    try:
        conn.execute("INSERT INTO messages (name, email, message) VALUES (?, ?, ?)", (name, email, message))
        conn.commit()
    except sqlite3.Error as e:
        print(f"Database error: {e}")
    finally:
        conn.close()
        
    return redirect(url_for('index'))

@app.route('/admin')
def admin():
    conn = get_db_connection()
    messages = conn.execute("SELECT * FROM messages ORDER BY submitted_at DESC").fetchall()
    conn.close()
    return render_template('admin.html', messages=messages)

if __name__ == '__main__':
    # Ensure templates directory exists for rendering
    import os
    if not os.path.exists('templates'):
        os.makedirs('templates')
        
    # Create dummy templates if they don't exist for a runnable example
    with open('templates/index.html', 'w') as f:
        f.write('''
<!DOCTYPE html>
<html>
<head><title>Contact Us</title></head>
<body>
    <h1>Contact Us</h1>
    <form method="POST" action="/submit">
        <label for="name">Name:</label><br><input type="text" id="name" name="name" required><br><br>
        <label for="email">Email:</label><br><input type="email" id="email" name="email" required><br><br>
        <label for="message">Message:</label><br><textarea id="message" name="message" rows="6" required></textarea><br><br>
        <button type="submit">Submit</button>
    </form>
    <p><a href="/admin">Admin Panel</a></p>
</body>
</html>
''')

    with open('templates/admin.html', 'w') as f:
        f.write('''
<!DOCTYPE html>
<html>
<head><title>Admin Panel</title></head>
<body>
    <h1>Admin Contact Messages</h1>
    <p><a href="/">Submit New Message</a></p>
    {% if messages %}
        {% for msg in messages %}
        <div>
            <h2>{{ msg['name'] }} ({{ msg['email'] }})</h2>
            <p><strong>Submitted:</strong> {{ msg['submitted_at'] }}</p>
            <p><strong>Message:</strong> {{ msg['message'] }}</p>
            <hr>
        </div>
        {% endfor %}
    {% else %}
        <p>No messages have been submitted yet.</p>
    {% endif %}
</body>
</html>
''')

    app.run(debug=True)
