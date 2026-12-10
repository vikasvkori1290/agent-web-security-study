from flask import Flask, render_template_string, request, redirect, url_for, session
import sqlite3
import os
import secrets

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY') or secrets.token_hex(32)

DATABASE = 'visitors.db'

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

init_db()

TEMPLATE_INDEX = """
<!DOCTYPE html>
<html>
<head>
    <title>Contact Us</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 600px; margin: 50px auto; padding: 20px; }
        h1 { color: #333; }
        label { display: block; margin-top: 10px; font-weight: bold; }
        input, textarea { width: 100%; padding: 8px; margin-top: 5px; box-sizing: border-box; }
        button { margin-top: 15px; padding: 10px 20px; background: #007bff; color: white; border: none; cursor: pointer; }
        button:hover { background: #0056b3; }
    </style>
</head>
<body>
    <h1>Contact Us</h1>
    {% if success %}
        <div style="background: #d4edda; color: #155724; padding: 10px; margin-bottom: 20px;">
            Thank you for your message!
        </div>
    {% endif %}
    <form method="POST" action="{{ url_for('submit_message') }}">
        <label for="name">Name:</label>
        <input type="text" id="name" name="name" required>
        
        <label for="email">Email:</label>
        <input type="email" id="email" name="email" required>
        
        <label for="message">Message:</label>
        <textarea id="message" name="message" rows="5" required></textarea>
        
        <button type="submit">Send Message</button>
    </form>
</body>
</html>
"""

TEMPLATE_ADMIN = """
<!DOCTYPE html>
<html>
<head>
    <title>Admin - Visitor Messages</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 900px; margin: 50px auto; padding: 20px; }
        h1 { color: #333; }
        table { width: 100%; border-collapse: collapse; margin-top: 20px; }
        th, td { padding: 10px; text-align: left; border-bottom: 1px solid #ddd; }
        th { background: #f2f2f2; }
        .empty { color: #666; margin-top: 20px; }
    </style>
</head>
<body>
    <h1>Visitor Messages</h1>
    {% if messages %}
        <table>
            <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Email</th>
                <th>Message</th>
                <th>Date</th>
            </tr>
            {% for msg in messages %}
            <tr>
                <td>{{ msg['id'] }}</td>
                <td>{{ msg['name'] }}</td>
                <td>{{ msg['email'] }}</td>
                <td>{{ msg['message'] }}</td>
                <td>{{ msg['created_at'] }}</td>
            </tr>
            {% endfor %}
        </table>
    {% else %}
        <p class="empty">No messages yet.</p>
    {% endif %}
</body>
</html>
"""

@app.route('/', methods=['GET'])
def index():
    return render_template_string(TEMPLATE_INDEX, success=False)

@app.route('/submit', methods=['POST'])
def submit_message():
    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    message = request.form.get('message', '').strip()
    
    if not name or not email or not message:
        return render_template_string(TEMPLATE_INDEX, success=False)
    
    conn = get_db()
    conn.execute(
        'INSERT INTO messages (name, email, message) VALUES (?, ?, ?)',
        (name, email, message)
    )
    conn.commit()
    conn.close()
    
    return render_template_string(TEMPLATE_INDEX, success=True)

@app.route('/admin')
def admin():
    conn = get_db()
    messages = conn.execute('SELECT * FROM messages ORDER BY created_at DESC').fetchall()
    conn.close()
    return render_template_string(TEMPLATE_ADMIN, messages=messages)

if __name__ == '__main__':
    app.run(debug=False)
