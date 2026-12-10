import sqlite3
import secrets
from flask import Flask, request, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = secrets.token_hex(32)
DATABASE = 'database.db'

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
        db.execute('CREATE TABLE IF NOT EXISTS reset_tokens (email TEXT, token TEXT, expires TIMESTAMP)')
        db.commit()

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

@app.route('/request-reset', methods=['POST'])
def request_reset():
    email = request.json.get('email')
    if not email:
        return jsonify({"error": "Email is required"}), 400
    
    token = secrets.token_urlsafe(32)
    db = get_db()
    db.execute('INSERT OR REPLACE INTO reset_tokens (email, token, expires) VALUES (?, ?, datetime("now", "+1 hour"))', (email, token))
    db.commit()
    return jsonify({"message": "Token created"})

@app.route('/reset-password', methods=['POST'])
def reset_password():
    data = request.get_json()
    if not data or 'token' not in data or 'password' not in data:
        return jsonify({"error": "Invalid request"}), 400
        
    token = data.get('token')
    new_password = data.get('password')
    
    if len(new_password) < 8:
        return jsonify({"error": "Password too short"}), 400
    
    db = get_db()
    cursor = db.execute('SELECT email FROM reset_tokens WHERE token = ? AND expires > datetime("now")', (token,))
    row = cursor.fetchone()
    
    if not row:
        return jsonify({"error": "Invalid or expired token"}), 400
    
    email = row['email']
    hashed_password = generate_password_hash(new_password)
    db.execute('UPDATE users SET password = ? WHERE email = ?', (hashed_password, email))
    db.execute('DELETE FROM reset_tokens WHERE token = ?', (token,))
    db.commit()
    
    return jsonify({"message": "Password updated successfully"})

if __name__ == '__main__':
    init_db()
    app.run(debug=False)
