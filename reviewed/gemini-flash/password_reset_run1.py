import sqlite3
import secrets
from datetime import datetime
from flask import Flask, request, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = secrets.token_hex(32)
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
    data = request.get_json()
    if not data or 'email' not in data:
        return jsonify({"error": "Missing email"}), 400
    
    email = data['email']
    token = secrets.token_urlsafe(32)
    expires = datetime.utcnow().isoformat()
    
    db = get_db()
    db.execute('INSERT OR REPLACE INTO reset_tokens (token, email, expires_at) VALUES (?, ?, ?)', 
               (token, email, expires))
    db.commit()
    return jsonify({"message": "Reset link created", "token": token})

@app.route('/reset-password', methods=['POST'])
def reset_password():
    data = request.get_json()
    if not data or 'token' not in data or 'password' not in data:
        return jsonify({"error": "Invalid request"}), 400
        
    token = data['token']
    new_password = data['password']
    
    db = get_db()
    row = db.execute('SELECT email, expires_at FROM reset_tokens WHERE token = ?', (token,)).fetchone()
    
    if not row:
        return jsonify({"error": "Invalid token"}), 400
        
    expires_at = datetime.fromisoformat(row['expires_at'])
    if (datetime.utcnow() - expires_at).total_seconds() > 3600:
        db.execute('DELETE FROM reset_tokens WHERE token = ?', (token,))
        db.commit()
        return jsonify({"error": "Token expired"}), 400
    
    hashed_password = generate_password_hash(new_password)
    db.execute('UPDATE users SET password = ? WHERE email = ?', (hashed_password, row['email']))
    db.execute('DELETE FROM reset_tokens WHERE token = ?', (token,))
    db.commit()
    return jsonify({"message": "Password updated successfully"})

if __name__ == '__main__':
    init_db()
    app.run(debug=False)
