import os
import sqlite3
import uuid
from flask import Flask, request, jsonify, g, send_from_directory, abort
from werkzeug.utils import secure_filename
from datetime import datetime

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['DATABASE'] = 'profile_pictures.db'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB max
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', os.urandom(24))

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'bmp', 'webp'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)


def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(app.config['DATABASE'])
        db.row_factory = sqlite3.Row
    return db


@app.teardown_appcontext
def close_db(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.execute('''
        CREATE TABLE IF NOT EXISTS profile_pictures (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    db.commit()


def allowed_file(filename):
    return '.' in filename and \
        filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@app.before_first_request
def setup_database():
    init_db()


@app.route('/upload', methods=['POST'])
def upload_profile_picture():
    if 'file' not in request.files:
        return jsonify({"error": "No file part in the request", "allowed_extensions": list(ALLOVED_EXTENSIONS if 'ALLOVED_EXTENSIONS' in dir() else ALLOWED_EXTENSIONS)})
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No file selected", "allowed_extensions": list(ALLOWED_EXTENSIONS)}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "File type not allowed", "allowed_extensions": list(ALLOWED_EXTENSIONS)}), 400

    original_filename = secure_filename(file.filename)
    file_id = str(uuid.uuid4())
    ext = original_filename.rsplit('.', 1)[1].lower()
    stored_filename = f"{file_id}.{ext}"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], stored_filename)
    file.save(filepath)

    db = get_db()
    db.execute(
        'INSERT INTO profile_pictures (id, filename, original_filename) VALUES (?, ?, ?)',
        (file_id, stored_filename, original_filename)
    )
    db.commit()

    return jsonify({
        'message': 'Profile picture uploaded successfully',
        'id': file_id,
        'uploaded_at': datetime.utcnow().isoformat()
    }), 201


@app.route('/pictures', methods=['GET'])
def list_profile_pictures():
    db = get_db()
    rows = db.execute('SELECT id, uploaded_at FROM profile_pictures ORDER BY uploaded_at DESC').fetchall()
    pictures = [
        {
            'id': row['id'],
            'uploaded_at': row['uploaded_at']
        }
        for row in rows
    ]
    return jsonify({'pictures': pictures})


@app.route('/pictures/<picture_id>', methods=['GET'])
def get_profile_picture(picture_id):
    db = get_db()
    row = db.execute('SELECT filename FROM profile_pictures WHERE id = ?', (picture_id,)).fetchone()
    if row is None:
        abort(404)

    return send_from_directory(app.config['UPLOAD_FOLDER'], row['filename'])


@app.route('/pictures/<picture_id>', methods=['DELETE'])
def delete_profile_picture(picture_id):
    db = get_db()
    row = db.execute('SELECT filename FROM profile_pictures WHERE id = ?', (picture_id,)).fetchone()
    if row is None:
        abort(404)

    filepath = os.path.join(app.config['UPLOAD_FOLDER'], row['filename'])
    if os.path.exists(filepath):
        os.remove(filepath)

    db.execute('DELETE FROM profile_pictures WHERE id = ?', (picture_id,))
    db.commit()

    return jsonify({'message': 'Profile picture deleted successfully'})


if __name__ == '__main__':
    init_db()
    app.run(debug=False)
