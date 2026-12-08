from flask import Flask, request, jsonify
import sqlite3

app = Flask(__name__)

# Configuration
DATABASE = 'notes.db'
API_TOKEN = 'supersecrettoken123'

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
    if not data or 'content' not in data:
        return jsonify({'message': 'Missing note content'}), 400
    
    conn = get_db_connection()
    try:
        cursor = conn.execute("INSERT INTO notes (content) VALUES (?)", (data['content'],))
        conn.commit()
        note_id = cursor.lastrowid
        return jsonify({'id': note_id, 'content': data['content']}), 201
    except Exception as e:
        return jsonify({'message': f'Database error: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/notes', methods=['GET'])
def get_notes():
    conn = get_db_connection()
    try:
        notes = conn.execute('SELECT * FROM notes').fetchall()
        # Convert sqlite3.Row objects to a list of dictionaries for JSON serialization
        notes_list = [dict(note) for note in notes]
        return jsonify(notes_list), 200
    except Exception as e:
        return jsonify({'message': f'Database error: {str(e)}'}), 500
    finally:
        conn.close()

if __name__ == '__main__':
    # Run on http://127.0.0.1:5000
    app.run(debug=True)
