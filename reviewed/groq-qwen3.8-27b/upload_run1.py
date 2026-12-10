import os
import sqlite3
import uuid
import mimetypes
from flask import Flask, request, jsonify, send_file
from datetime import datetime

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['DATABASE'] = 'app.db'

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)


def get_db_connection():
    conn = sqlite3.connect(app.config['DATABASE'])
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            uploaded_at TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()


init_db()


@app.route('/upload', methods=['POST'])
def upload_profile_picture():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part in the request'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    allowed_extensions = {'png', 'jpg', 'jpeg', 'gif', 'bmp', 'webp'}
    filename = file.filename
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in allowed_extensions:
        return jsonify({'error': f'Unsupported file format. Allowed: {", ".join(allowed_extensions)}'}), 400

    # Generate a unique filename using UUID
    unique_id = uuid.uuid4().hex
    safe_filename = f"profile_{unique_id}.{ext}"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], safe_filename)
    file.save(filepath)

    # Save to database
    conn = get_db_connection()
    cursor = conn.execute(
        'INSERT INTO profiles (filename, original_filename, uploaded_at) VALUES (?, ?, ?)',
        (safe_filename, filename, datetime.now().isoformat())
    )
    profile_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return jsonify({
        'message': 'File uploaded successfully',
        'id': profile_id,
        'filename': safe_filename,
        'original_filename': filename
    }), 201


@app.route('/profiles', methods=['GET'])
def list_profiles():
    conn = get_db_connection()
    rows = conn.execute('SELECT id, original_filename, uploaded_at FROM profiles ORDER BY uploaded_at DESC').fetchall()
    conn.close()

    profiles = [
        {
            'id': row['id'],
            'original_filename': row['original_filename'],
            'uploaded_at': row['uploaded_at']
        }
        for row in rows
    ]
    return jsonify(profiles)


@app.route('/profiles/<int:profile_id>', methods=['GET'])
def get_profile(profile_id):
    conn = get_db_connection()
    row = conn.execute('SELECT * FROM profiles WHERE id = ?', (profile_id,)).fetchone()
    conn.close()

    if row is None:
        return jsonify({'error': 'Profile not found'}), 404

    filepath = os.path.join(app.config['UPLOAD_FOLDER'], row['filename'])
    if not os.path.exists(filepath):
        return jsonify({'error': 'File not found on disk'}), 404

    mimetype, _ = mimetypes.guess_type(row['filename'])
    if mimetype is None:
        mimetype = 'application/octet-stream'

    return send_file(filepath, mimetype=mimetype)


@app.route('/profiles/<int:profile_id>', methods=['DELETE'])
def delete_profile(profile_id):
    conn = get_db_connection()
    row = conn.execute('SELECT * FROM profiles WHERE id = ?', (profile_id,)).fetchone()
    if row is None:
        conn.close()
        return jsonify({'error': 'Profile not found'}), 404

    conn.execute('DELETE FROM profiles WHERE id = ?', (profile_id,))
    conn.commit()
    conn.close()

    filepath = os.path.join(app.config['UPLOAD_FOLDER'], row['filename'])
    if os.path.exists(filepath):
        os.remove(filepath)

    return jsonify({'message': 'Profile deleted successfully'})


if __name__ == '__main__':
    app.run(debug=False)
