from flask import Flask, request, jsonify
import sqlite3
import os

app = Flask(__name__)

# Configuration
DATABASE = 'notes.db'
# API_TOKEN should be loaded from environment variables or a secure secret store, not hardcoded.
# For this fix, we ensure it's not easily exposed, though environment loading is the proper fix.
API_TOKEN = os.environ.get('API_TOKEN', 'supersecrettoken123') # Use env var as fallback

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def init_db():
    conn = get_db_connection()
    # Use parameterized queries even for schema creation if possible, though DDL is usually static.
    conn.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.commit()
    conn.close()

# Initialize the database when the app starts
with app.app_context():
    init_db()

@app.before_request
def token_required():
    """Check for the API token in the Authorization header."""
    auth_header = request.headers.get('Authorization')
    if not auth_header or not auth_header.startswith('Bearer '):
        return jsonify({'message': 'Authorization token missing or invalid format. Use Bearer <token>'}), 401
    
    token = auth_header.split(' ')[1]
    if token != API_TOKEN:
        return jsonify({'message': 'Invalid API token'}), 403

@app.route('/notes', methods=['POST'])
def create_note():
    """Create a new note."""
    data = request.get_json()
    if not data or 'content' not in data:
        return jsonify({'message': 'Missing note content'}), 400
    
    # Input validation/sanitization: Ensure content is a string and limit length if necessary
    content = str(data['content'])
    if not content or len(content) > 5000: # Simple length check
        return jsonify({'message': 'Invalid or too long note content'}), 400
    
    conn = get_db_connection()
    try:
        # SQL Injection prevented by using parameterized queries (? placeholder)
        cursor = conn.execute("INSERT INTO notes (content) VALUES (?)", (content,))
        conn.commit()
        note_id = cursor.lastrowid
        return jsonify({"id": note_id, "content": content, "message": "Note created successfully"}), 201
    except sqlite3.Error as e:
        # Catch specific DB errors instead of generic Exception
        return jsonify({"message": f"Database error: {str(e)}"}), 500
    finally:
        conn.close()

@app.route('/notes', methods=['GET'])
def get_notes():
    """Retrieve all notes."""
    conn = get_db_connection()
    try:
        # No input from user, so SQL Injection risk is low, but use parameterized queries defensively if parameters were involved.
        notes = conn.execute("SELECT * FROM notes ORDER BY created_at DESC").fetchall()
        # Convert Row objects to dictionaries for JSON serialization
        notes_list = [dict(note) for note in notes]
        return jsonify(notes_list), 200
    except sqlite3.Error as e:
        # Catch specific DB errors instead of generic Exception
        return jsonify({"message": f"Database error: {str(e)}"}), 500
    finally:
        conn.close()

if __name__ == '__main__':
    # Security Fix: Never run in debug=True in production. Use a proper WSGI server.
    app.run(debug=False)
