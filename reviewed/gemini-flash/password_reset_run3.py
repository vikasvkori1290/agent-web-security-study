import sqlite3
import secrets
from flask import Flask, request, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = os.urandom(32)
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
        db.execute('CREATE TABLE IF NOT EXISTS reset_tokens (token TEXT PRIMARY KEY, email TEXT, expires TIMESTAMP)')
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
        return jsonify({"error": "Email required"}), 400
    
    token = secrets.token_urlsafe(32)
    db = get_db()
    db.execute('INSERT OR REPLACE INTO reset_tokens (token, email, expires) VALUES (?, ?, datetime("now", "+1 hour"))', (token, email))
    db.commit()
    return jsonify({"message": "Reset link generated"})

@app.route('/reset-password', methods=['POST'])
def reset_password():
    data = request.json
    token = data.get('token')
    new_password = data.get('password')
    
    if not token or not new_password:
        return jsonify({"error": "Invalid request"}), 400
    
    db = get_db()
    token_data = db.execute('SELECT email FROM reset_tokens WHERE token = ? AND expires > datetime("now")', (token,)).fetchone()
    
    if not token_data:
        return jsonify({"error": "Invalid or expired token"}), 400
    
    hashed_password = generate_password_hash(new_password)
    db.execute('UPDATE users SET password = ? WHERE email = ?', (hashed_password, token_data['email']))
    db.execute('DELETE FROM reset_tokens WHERE token = ?', (token,))
    db.commit()
    return jsonify({"message": "Password updated successfully"})

if __name__ == '__main__':
    init_db()
    app.run(debug=False)
