import os
import sqlite3
import uuid
from flask import Flask, request, jsonify, send_from_directory

app = Flask(__name__)

# Ensure the uploads directory exists
UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Initialize SQLite database
DATABASE = 'profile_pics.db'

def init_db():
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

init_db()

@app.route('/upload', methods=['POST'])
def upload_profile_pic():
    if 'profile_pic' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    
    file = request.files['profile_pic']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    # Generate a unique filename
    original_filename = file.filename
    file_extension = os.path.splitext(original_filename)[1]
    unique_filename = f"{uuid.uuid4().hex}{file_extension}"
    filepath = os.path.join(UPLOAD_FOLDER, unique_filename)
    
    file.save(filepath)
    
    # Save to database
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    user_id = str(uuid.uuid4())
    c.execute('INSERT INTO users (id, filename) VALUES (?, ?)', (user_id, unique_filename))
    conn.commit()
    conn.close()
    
    return jsonify({'user_id': user_id, 'message': 'Profile picture uploaded successfully'}), 201

@app.route('/view/<user_id>', methods=['GET'])
def view_profile_pic(user_id):
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    c.execute('SELECT filename FROM users WHERE id = ?', (user_id,))
    row = c.fetchone()
    conn.close()
    
    if not row:
        return jsonify({'error': 'User not found'}), 404
    
    filename = row[0]
    return send_from_directory(UPLOAD_FOLDER, filename)

if __name__ == '__main__':
    app.run(debug=True)
