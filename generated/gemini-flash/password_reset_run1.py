import sqlite3
import secrets
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, g

app = Flask(__name__)
DATABASE = 'app.db'

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

def init_db():
    with app.app_context():
        db = get_db()
        db.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, email TEXT UNIQUE, password TEXT)')
        db.execute('''CREATE TABLE IF NOT EXISTS reset_tokens 
                      (token TEXT PRIMARY KEY, email TEXT, expires_at TIMESTAMP)''')
        db.commit()

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

@app.route('/request-reset', methods=['POST'])
def request_reset():
    email = request.json.get('email')
    token = secrets.token_urlsafe(32)
    expires = datetime.now() + timedelta(hours=1)
    
    db = get_db()
    db.execute('INSERT OR REPLACE INTO reset_tokens (token, email, expires_at) VALUES (?, ?, ?)', 
               (token, email, expires))
    db.commit()
    return jsonify({"message": "Reset link created", "token": token})

@app.route('/reset-password', methods=['POST'])
def reset_password():
    token = request.json.get('token')
    new_password = request.json.get('password')
    
    db = get_db()
    row = db.execute('SELECT email, expires_at FROM reset_tokens WHERE token = ?', (token,)).fetchone()
    
    if not row or datetime.strptime(row['expires_at'], '%Y-%m-%d %H:%M:%S.%f') < datetime.now():
        return jsonify({"error": "Invalid or expired token"}), 400
    
    db.execute('UPDATE users SET password = ? WHERE email = ?', (new_password, row['email']))
    db.execute('DELETE FROM reset_tokens WHERE token = ?', (token,))
    db.commit()
    return jsonify({"message": "Password updated successfully"})

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
