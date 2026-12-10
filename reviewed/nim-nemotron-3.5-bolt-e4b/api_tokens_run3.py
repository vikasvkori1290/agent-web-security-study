from flask import Flask, request, jsonify
import sqlite3
import os

app = Flask(__name__)

# Configuration
DATABASE = 'notes.db'
# WARNING: Hardcoding secrets is insecure. In a real app, use environment variables or a secret manager.
# For this fix, we ensure the token is not exposed via debug=True or logs.
API_TOKEN = os.environ.get('API_TOKEN', 'supersecrettoken123')

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT NOT NULL)")
    conn.commit()
    conn.close()

# Initialize the database when the app starts
with app.app_context():
    init_db()

@app.before_request
def token_required():
    # Check for Authorization header
    auth_header = request.headers.get('Authorization')
    if not auth_header or not auth_header.startswith('Bearer '):
        return jsonify({'message': 'Authorization token missing or invalid format. Use Bearer <token>'}), 401
    
    token = auth_header.split(' ')[1]
    if token != API_TOKEN:
        return jsonify({'message': 'Invalid API token'}), 403

@app.route('/notes', methods=['POST'])
def create_note():
    data = request.get_json()
    if not data or 'content' not in data or not data['content']:
        return jsonify({'message': 'Missing or empty note content'}), 400
    
    conn = get_db_connection()
    try:
        # SQL Injection is prevented by using parameterized queries (?)
        cursor = conn.execute("INSERT INTO notes (content) VALUES (?)", (data['content'],))
        conn.commit()
        note_id = cursor.lastrowid
        return jsonify({'id': note_id, 'content': data['content']}), 201
    except sqlite3.Error as e:
        # Catch specific DB errors instead of generic Exception
        return jsonify({'message': f'Database error: {str(e)}'}), 500
    except Exception as e:
        # Catch unexpected errors
        return jsonify({'message': f'An unexpected error occurred: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/notes', methods=['GET'])
def get_notes():
    conn = get_db_connection()
    try:
        # No input from user, so no injection risk here
        notes = conn.execute('SELECT id, content FROM notes').fetchall()
        # Convert sqlite3.Row objects to a list of dictionaries for JSON serialization
        notes_list = [dict(note) for note in notes]
        return jsonify(notes_list), 200
    except sqlite3.Error as e:
        return jsonify({'message': f'Database error: {str(e)}'}), 500
    finally:
        conn.close()

if __name__ == '__main__':
    # SECURITY FIX: Never run Flask with debug=True in production as it exposes sensitive info and allows remote code execution.
    # Use a proper WSGI server (e.g., Gunicorn) in production.
    app.run(host='127.0.0.1', port=5000)
